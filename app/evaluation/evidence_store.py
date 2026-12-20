"""Bounded transactional SQLite store for sanitized benchmark evidence."""

import sqlite3
from pathlib import Path
from uuid import UUID

from app.evaluation.contracts import BenchmarkManifest, TrialOutcome


class EvaluationEvidenceStore:
    MAX_RECORD_BYTES = 256 * 1024

    def __init__(self, path: Path, *, max_bytes: int = 64 * 1024 * 1024):
        self.path = path
        self.max_bytes = max_bytes
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path)
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript("""
        CREATE TABLE IF NOT EXISTS benchmarks (
            benchmark_id TEXT PRIMARY KEY, manifest TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS trials (
            trial_id TEXT PRIMARY KEY,
            benchmark_id TEXT NOT NULL REFERENCES benchmarks(benchmark_id),
            outcome TEXT NOT NULL,
            UNIQUE(benchmark_id, trial_id)
        );
        CREATE INDEX IF NOT EXISTS trials_benchmark_idx ON trials(benchmark_id);
        """)
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def record_manifest(self, manifest: BenchmarkManifest) -> None:
        payload = manifest.model_dump_json()
        if len(payload.encode()) > self.MAX_RECORD_BYTES or (
            self.path.exists() and self.path.stat().st_size > self.max_bytes
        ):
            raise OSError("evaluation_storage_capacity_exceeded")
        with self._db:
            existing = self._db.execute(
                "SELECT manifest FROM benchmarks WHERE benchmark_id=?",
                (str(manifest.benchmark_id),),
            ).fetchone()
            if existing and existing[0] != payload:
                raise ValueError("conflicting_benchmark_manifest")
            self._db.execute(
                "INSERT OR IGNORE INTO benchmarks VALUES (?, ?, ?)",
                (str(manifest.benchmark_id), payload, manifest.created_at.isoformat()),
            )

    def record_trial(self, outcome: TrialOutcome) -> None:
        payload = outcome.model_dump_json()
        if len(payload.encode()) > self.MAX_RECORD_BYTES:
            raise ValueError("trial_record_too_large")
        with self._db:
            row = self._db.execute(
                "SELECT outcome FROM trials WHERE trial_id=?",
                (str(outcome.trial.trial_id),),
            ).fetchone()
            if row and row[0] != payload:
                raise ValueError("conflicting_trial_outcome")
            self._db.execute(
                "INSERT OR IGNORE INTO trials VALUES (?, ?, ?)",
                (str(outcome.trial.trial_id), str(outcome.trial.benchmark_id), payload),
            )

    def get_trials(self, benchmark_id: UUID) -> tuple[TrialOutcome, ...]:
        rows = self._db.execute(
            "SELECT outcome FROM trials WHERE benchmark_id=? ORDER BY rowid",
            (str(benchmark_id),),
        ).fetchall()
        return tuple(TrialOutcome.model_validate_json(row[0]) for row in rows)
