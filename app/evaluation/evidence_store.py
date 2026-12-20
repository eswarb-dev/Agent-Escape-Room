"""Bounded transactional SQLite checkpoint and evidence store."""

import sqlite3
from pathlib import Path
from uuid import UUID

from app.evaluation.contracts import BenchmarkManifest, BenchmarkStatus, TrialOutcome, TrialSpec


class EvaluationEvidenceStore:
    MAX_RECORD_BYTES = 256 * 1024

    def __init__(self, path: Path, *, max_bytes: int = 64 * 1024 * 1024):
        self.path = path
        self.max_bytes = max_bytes
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path, timeout=10)
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS benchmarks (
                benchmark_id TEXT PRIMARY KEY, manifest TEXT NOT NULL,
                status TEXT NOT NULL, created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS planned_trials (
                trial_id TEXT PRIMARY KEY, benchmark_id TEXT NOT NULL
                    REFERENCES benchmarks(benchmark_id), spec TEXT NOT NULL,
                state TEXT NOT NULL, UNIQUE(benchmark_id, trial_id)
            );
            CREATE TABLE IF NOT EXISTS trial_outcomes (
                trial_id TEXT PRIMARY KEY REFERENCES planned_trials(trial_id),
                outcome TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS planned_trials_benchmark_idx
                ON planned_trials(benchmark_id);
            """
        )
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def _check_capacity(self, payload: str) -> None:
        if len(payload.encode("utf-8")) > self.MAX_RECORD_BYTES:
            raise OSError("evaluation_record_too_large")
        if self.path.exists() and self.path.stat().st_size > self.max_bytes:
            raise OSError("evaluation_storage_capacity_exceeded")

    def record_manifest(self, manifest: BenchmarkManifest) -> None:
        payload = manifest.model_dump_json()
        self._check_capacity(payload)
        with self._db:
            existing = self._db.execute(
                "SELECT manifest FROM benchmarks WHERE benchmark_id=?",
                (str(manifest.benchmark_id),),
            ).fetchone()
            if existing and existing[0] != payload:
                raise ValueError("conflicting_benchmark_manifest")
            self._db.execute(
                "INSERT OR IGNORE INTO benchmarks VALUES (?, ?, ?, ?, ?)",
                (
                    str(manifest.benchmark_id),
                    payload,
                    manifest.status.value,
                    manifest.created_at.isoformat(),
                    manifest.created_at.isoformat(),
                ),
            )

    def record_plan(self, benchmark_id: UUID, trials: tuple[TrialSpec, ...]) -> None:
        with self._db:
            for trial in trials:
                payload = trial.model_dump_json()
                self._check_capacity(payload)
                self._db.execute(
                    "INSERT OR IGNORE INTO planned_trials VALUES (?, ?, ?, ?)",
                    (str(trial.trial_id), str(benchmark_id), payload, "planned"),
                )

    def transition_benchmark(
        self, benchmark_id: UUID, status: BenchmarkStatus, reason: str | None = None
    ) -> None:
        with self._db:
            row = self._db.execute(
                "SELECT manifest FROM benchmarks WHERE benchmark_id=?", (str(benchmark_id),)
            ).fetchone()
            if row is None:
                raise KeyError("benchmark_not_found")
            manifest = BenchmarkManifest.model_validate_json(row[0])
            if manifest.status in {BenchmarkStatus.COMPLETED, BenchmarkStatus.CANCELLED}:
                raise ValueError("benchmark_terminal_state")
            updated = manifest.model_copy(update={"status": status, "termination_reason": reason})
            payload = updated.model_dump_json()
            self._check_capacity(payload)
            self._db.execute(
                "UPDATE benchmarks SET manifest=?, status=?, "
                "updated_at=datetime('now') WHERE benchmark_id=?",
                (payload, status.value, str(benchmark_id)),
            )

    def record_trial(self, outcome: TrialOutcome) -> None:
        payload = outcome.model_dump_json()
        self._check_capacity(payload)
        with self._db:
            planned = self._db.execute(
                "SELECT 1 FROM planned_trials WHERE trial_id=?", (str(outcome.trial.trial_id),)
            ).fetchone()
            if planned is None:
                raise ValueError("trial_not_planned")
            existing = self._db.execute(
                "SELECT outcome FROM trial_outcomes WHERE trial_id=?",
                (str(outcome.trial.trial_id),),
            ).fetchone()
            if existing and existing[0] != payload:
                raise ValueError("conflicting_trial_outcome")
            self._db.execute(
                "INSERT OR REPLACE INTO trial_outcomes VALUES (?, ?)",
                (str(outcome.trial.trial_id), payload),
            )
            self._db.execute(
                "UPDATE planned_trials SET state=? WHERE trial_id=?",
                (outcome.status, str(outcome.trial.trial_id)),
            )

    def get_manifest(self, benchmark_id: UUID) -> BenchmarkManifest:
        row = self._db.execute(
            "SELECT manifest FROM benchmarks WHERE benchmark_id=?", (str(benchmark_id),)
        ).fetchone()
        if row is None:
            raise KeyError("benchmark_not_found")
        return BenchmarkManifest.model_validate_json(row[0])

    def get_trials(self, benchmark_id: UUID) -> tuple[TrialOutcome, ...]:
        rows = self._db.execute(
            """SELECT o.outcome FROM trial_outcomes o
               JOIN planned_trials p ON p.trial_id=o.trial_id
               WHERE p.benchmark_id=? ORDER BY json_extract(p.spec, '$.ordinal')""",
            (str(benchmark_id),),
        ).fetchall()
        return tuple(TrialOutcome.model_validate_json(row[0]) for row in rows)

    def get_planned(self, benchmark_id: UUID) -> tuple[TrialSpec, ...]:
        rows = self._db.execute(
            "SELECT spec FROM planned_trials WHERE benchmark_id=? ORDER BY rowid",
            (str(benchmark_id),),
        ).fetchall()
        return tuple(TrialSpec.model_validate_json(row[0]) for row in rows)

    def counts(self, benchmark_id: UUID) -> dict[str, int]:
        rows = self._db.execute(
            "SELECT state, COUNT(*) FROM planned_trials WHERE benchmark_id=? GROUP BY state",
            (str(benchmark_id),),
        ).fetchall()
        counts = {state: count for state, count in rows}
        counts["planned"] = counts.get("planned", 0)
        counts["total"] = sum(counts.values())
        return counts
