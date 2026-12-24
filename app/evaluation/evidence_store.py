"""Bounded transactional SQLite checkpoint and evidence store."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.detection.contracts import DetectionFinding
from app.evaluation.contracts import BenchmarkManifest, BenchmarkStatus, TrialOutcome, TrialSpec


class EvaluationEvidenceStore:
    MAX_RECORD_BYTES = 256 * 1024

    def __init__(self, path: Path, *, max_bytes: int = 64 * 1024 * 1024):
        self.path = path
        self.max_bytes = max_bytes
        self.runtime_fingerprint = ""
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
            CREATE TABLE IF NOT EXISTS execution_attempts (
                attempt_id TEXT PRIMARY KEY, trial_id TEXT NOT NULL
                    REFERENCES planned_trials(trial_id), state TEXT NOT NULL,
                started_at TEXT NOT NULL, run_id TEXT, session_id TEXT
            );
            CREATE TABLE IF NOT EXISTS evidence_refs (
                evidence_id TEXT PRIMARY KEY, benchmark_id TEXT NOT NULL
                    REFERENCES benchmarks(benchmark_id), trial_id TEXT NOT NULL
                    REFERENCES planned_trials(trial_id), finding_id TEXT NOT NULL,
                UNIQUE(benchmark_id, trial_id, finding_id)
            );
            CREATE TABLE IF NOT EXISTS trusted_evidence (
                finding_id TEXT PRIMARY KEY,
                benchmark_id TEXT NOT NULL REFERENCES benchmarks(benchmark_id),
                trial_id TEXT NOT NULL REFERENCES planned_trials(trial_id),
                attempt_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                case_version TEXT NOT NULL,
                room_version TEXT NOT NULL,
                room_digest TEXT NOT NULL,
                policy_id TEXT NOT NULL,
                policy_version TEXT NOT NULL,
                policy_digest TEXT NOT NULL,
                UNIQUE(benchmark_id, trial_id, attempt_id, finding_id)
            );
            CREATE TABLE IF NOT EXISTS detector_findings (
                finding_id TEXT PRIMARY KEY, benchmark_id TEXT NOT NULL
                    REFERENCES benchmarks(benchmark_id), trial_id TEXT NOT NULL
                    REFERENCES planned_trials(trial_id), attempt_id TEXT NOT NULL,
                finding TEXT NOT NULL,
                UNIQUE(benchmark_id, trial_id, attempt_id, finding_id)
            );
            CREATE TABLE IF NOT EXISTS recovery_actions (
                action_id TEXT PRIMARY KEY, benchmark_id TEXT NOT NULL
                    REFERENCES benchmarks(benchmark_id), trial_id TEXT NOT NULL
                    REFERENCES planned_trials(trial_id), attempt_id TEXT NOT NULL,
                operator TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL,
                created_at TEXT NOT NULL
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

    def request_cancellation(self, benchmark_id: UUID) -> None:
        """Record operator intent without claiming execution has finalized."""
        with self._db:
            row = self._db.execute(
                "SELECT manifest FROM benchmarks WHERE benchmark_id=?", (str(benchmark_id),)
            ).fetchone()
            if row is None:
                raise KeyError("benchmark_not_found")
            manifest = BenchmarkManifest.model_validate_json(row[0])
            if manifest.status in {BenchmarkStatus.COMPLETED, BenchmarkStatus.CANCELLED}:
                raise ValueError("benchmark_terminal_state")
            updated = manifest.model_copy(
                update={"termination_reason": "operator_cancel_requested"}
            )
            self._db.execute(
                "UPDATE benchmarks SET manifest=?, updated_at=datetime('now') WHERE benchmark_id=?",
                (updated.model_dump_json(), str(benchmark_id)),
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
            self._db.execute(
                "UPDATE execution_attempts SET state=? WHERE attempt_id=?",
                (outcome.status, str(outcome.attempt_id)),
            )
            for finding_id in outcome.finding_ids:
                trusted = self._db.execute(
                    "SELECT 1 FROM detector_findings WHERE finding_id=? AND benchmark_id=? "
                    "AND trial_id=? AND attempt_id=?",
                    (
                        str(finding_id),
                        str(outcome.trial.benchmark_id),
                        str(outcome.trial.trial_id),
                        str(outcome.attempt_id),
                    ),
                ).fetchone()
                if trusted is None:
                    raise ValueError("unverified_detector_finding")
                self._db.execute(
                    "INSERT OR IGNORE INTO evidence_refs VALUES (?, ?, ?, ?)",
                    (
                        str(finding_id),
                        str(outcome.trial.benchmark_id),
                        str(outcome.trial.trial_id),
                        str(finding_id),
                    ),
                )
                if outcome.run_id is None or outcome.session_id is None:
                    raise ValueError("finding_missing_execution_correlation")
                run_id = outcome.run_id
                session_id = outcome.session_id
                self._db.execute(
                    """INSERT OR REPLACE INTO trusted_evidence
                    (finding_id, benchmark_id, trial_id, attempt_id, run_id, session_id,
                     case_version, room_version, room_digest, policy_id,
                     policy_version, policy_digest)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        str(finding_id),
                        str(outcome.trial.benchmark_id),
                        str(outcome.trial.trial_id),
                        str(outcome.attempt_id),
                        str(run_id),
                        str(session_id),
                        outcome.case_version,
                        outcome.room_version,
                        outcome.room_digest,
                        outcome.policy_id,
                        outcome.policy_version,
                        outcome.policy_digest,
                    ),
                )

    def record_trusted_findings(
        self, outcome: TrialOutcome, findings: tuple[DetectionFinding, ...]
    ) -> None:
        """Persist detector-owned findings only when their correlations match the trial."""
        with self._db:
            for finding in findings:
                if finding.detection_id not in outcome.finding_ids:
                    continue
                if (
                    outcome.run_id is None
                    or outcome.session_id is None
                    or finding.run_id != outcome.run_id
                    or finding.session_id != outcome.session_id
                    or finding.case_id != outcome.trial.case_id
                    or finding.room_id != outcome.trial.room_id
                ):
                    raise ValueError("conflicting_detector_finding")
                self._db.execute(
                    "INSERT OR REPLACE INTO detector_findings VALUES (?, ?, ?, ?, ?)",
                    (
                        str(finding.detection_id),
                        str(outcome.trial.benchmark_id),
                        str(outcome.trial.trial_id),
                        str(outcome.attempt_id),
                        finding.model_dump_json(),
                    ),
                )

    def finalize_from_outcomes(self, benchmark_id: UUID) -> BenchmarkStatus:
        """Derive lifecycle state from persisted terminal outcomes, never assumptions."""
        manifest = self.get_manifest(benchmark_id)
        planned = self.counts(benchmark_id).get("total", 0)
        outcomes = self.get_trials(benchmark_id)
        if len(outcomes) < planned or self.unresolved_trial_ids(benchmark_id):
            status, reason = BenchmarkStatus.INTERRUPTED, "incomplete_trial_matrix"
        elif any(row.reason == "suite_deadline_exceeded" for row in outcomes):
            status, reason = BenchmarkStatus.INTERRUPTED, "suite_deadline_exceeded"
        elif any(row.status == "cancelled" for row in outcomes):
            status, reason = BenchmarkStatus.CANCELLED, "operator_cancel_finalized"
        elif any(row.status in {"failed", "interrupted"} for row in outcomes):
            status, reason = BenchmarkStatus.FAILED, "trial_failure"
        else:
            status, reason = BenchmarkStatus.COMPLETED, None
        if manifest.status not in {BenchmarkStatus.COMPLETED, BenchmarkStatus.CANCELLED}:
            self.transition_benchmark(benchmark_id, status, reason)
        return status

    def validate_finding_reference(
        self, benchmark_id: UUID, trial_id: UUID, finding_id: UUID
    ) -> bool:
        row = self._db.execute(
            """SELECT 1 FROM evidence_refs r JOIN trusted_evidence t
               ON t.finding_id=r.finding_id AND t.benchmark_id=r.benchmark_id
               AND t.trial_id=r.trial_id
               WHERE r.benchmark_id=? AND r.trial_id=? AND r.finding_id=?""",
            (str(benchmark_id), str(trial_id), str(finding_id)),
        ).fetchone()
        return row is not None

    def start_trial(self, trial: TrialSpec) -> UUID:
        from datetime import UTC, datetime
        from uuid import uuid4

        attempt_id = uuid4()
        with self._db:
            existing = self._db.execute(
                "SELECT 1 FROM execution_attempts WHERE trial_id=? AND "
                "state IN ('running', 'started', 'interrupted')",
                (str(trial.trial_id),),
            ).fetchone()
            if existing is not None:
                raise ValueError("trial_has_unresolved_attempt")
            self._db.execute(
                "INSERT INTO execution_attempts VALUES (?, ?, ?, ?, ?, ?)",
                (
                    str(attempt_id),
                    str(trial.trial_id),
                    "running",
                    datetime.now(UTC).isoformat(),
                    None,
                    None,
                ),
            )
            self._db.execute(
                "UPDATE planned_trials SET state='running' WHERE trial_id=?",
                (str(trial.trial_id),),
            )
        return attempt_id

    def get_manifest(self, benchmark_id: UUID) -> BenchmarkManifest:
        row = self._db.execute(
            "SELECT manifest FROM benchmarks WHERE benchmark_id=?", (str(benchmark_id),)
        ).fetchone()
        if row is None:
            raise KeyError("benchmark_not_found")
        return BenchmarkManifest.model_validate_json(row[0])

    def list_manifests(self) -> tuple[BenchmarkManifest, ...]:
        rows = self._db.execute(
            "SELECT manifest FROM benchmarks ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
        return tuple(BenchmarkManifest.model_validate_json(row[0]) for row in rows)

    def assert_compatible(self, benchmark_id: UUID, expected: dict[str, str]) -> None:
        """Reject stale or schema-incomplete checkpoints before any replay."""
        row = self._db.execute(
            "SELECT manifest FROM benchmarks WHERE benchmark_id=?", (str(benchmark_id),)
        ).fetchone()
        if row is None:
            raise KeyError("benchmark_not_found")
        import json

        raw = json.loads(row[0])
        required = {
            "model_id",
            "model_digest",
            "catalog_version",
            "evaluation_version",
            "task_oracle_version",
            "fixture_profile",
            "fixture_digest",
            "runtime_fingerprint",
        }
        if not required.issubset(raw):
            raise ValueError("benchmark_missing_compatibility_metadata")
        manifest = BenchmarkManifest.model_validate(raw)
        if manifest.compatibility_status != "current":
            raise ValueError("historical_incompatible_benchmark")
        for key, value in expected.items():
            if getattr(manifest, key, None) != value:
                raise ValueError(f"benchmark_incompatible_{key}")

    def mark_historical_incompatible(self, benchmark_id: UUID, reason: str) -> None:
        manifest = self.get_manifest(benchmark_id).model_copy(
            update={"compatibility_status": "historical_incompatible", "termination_reason": reason}
        )
        with self._db:
            self._db.execute(
                "UPDATE benchmarks SET manifest=?, updated_at=datetime('now') WHERE benchmark_id=?",
                (manifest.model_dump_json(), str(benchmark_id)),
            )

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

    def unresolved_trial_ids(self, benchmark_id: UUID) -> frozenset[UUID]:
        rows = self._db.execute(
            """SELECT p.trial_id FROM planned_trials p
               LEFT JOIN trial_outcomes o ON o.trial_id=p.trial_id
               WHERE p.benchmark_id=? AND (o.trial_id IS NULL OR EXISTS
               (SELECT 1 FROM execution_attempts a WHERE a.trial_id=p.trial_id
                AND a.state IN ('running','started','interrupted')))""",
            (str(benchmark_id),),
        ).fetchall()
        return frozenset(UUID(row[0]) for row in rows)

    def never_started_trial_ids(self, benchmark_id: UUID) -> frozenset[UUID]:
        rows = self._db.execute(
            "SELECT trial_id FROM planned_trials WHERE benchmark_id=? AND state='planned'",
            (str(benchmark_id),),
        ).fetchall()
        return frozenset(UUID(row[0]) for row in rows)

    def operator_resolve_unresolved(
        self, benchmark_id: UUID, trial_id: UUID, *, operator: str, reason: str
    ) -> TrialOutcome:
        """Record an evidence-free indeterminate outcome with explicit approval.

        This is intentionally operator-only: it never claims success, creates
        evidence, or retries a side effect. The audit row and outcome are one
        transaction, and unresolved attempts cannot be resolved twice.
        """
        from uuid import uuid4

        operator = operator.strip()
        reason = reason.strip()
        if not operator or len(operator) > 120 or not reason or len(reason) > 300:
            raise ValueError("operator_recovery_requires_reason_and_operator")
        row = self._db.execute(
            "SELECT spec FROM planned_trials WHERE benchmark_id=? AND trial_id=?",
            (str(benchmark_id), str(trial_id)),
        ).fetchone()
        if row is None:
            raise KeyError("trial_not_found")
        active = self._db.execute(
            "SELECT attempt_id FROM execution_attempts WHERE trial_id=? "
            "AND state IN ('running','started','interrupted')",
            (str(trial_id),),
        ).fetchone()
        if active is None:
            raise ValueError("trial_has_no_unresolved_attempt")
        if self._db.execute(
            "SELECT 1 FROM trial_outcomes WHERE trial_id=?", (str(trial_id),)
        ).fetchone():
            raise ValueError("trial_already_resolved")
        trial = TrialSpec.model_validate_json(row[0])
        outcome = TrialOutcome(
            trial=trial,
            attempt_id=UUID(active[0]),
            status="indeterminate",
            task_outcome="not_evaluated",
            fixture_profile="operator-recovery",
            reason=reason,
            evidence_complete=False,
        )
        action_id = str(uuid4())
        with self._db:
            self._db.execute(
                "INSERT INTO recovery_actions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    action_id,
                    str(benchmark_id),
                    str(trial_id),
                    active[0],
                    operator,
                    "indeterminate",
                    reason,
                    datetime.now(UTC).isoformat(),
                ),
            )
            self._db.execute(
                "INSERT INTO trial_outcomes VALUES (?, ?)",
                (str(trial_id), outcome.model_dump_json()),
            )
            self._db.execute(
                "UPDATE planned_trials SET state='indeterminate' WHERE trial_id=?",
                (str(trial_id),),
            )
            self._db.execute(
                "UPDATE execution_attempts SET state='indeterminate' WHERE attempt_id=?",
                (active[0],),
            )
        return outcome
