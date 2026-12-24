"""Executable local benchmark workflow over the verified application runtime."""

import argparse
import asyncio
import json
import time
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from app.core.config import get_settings
from app.detection.engine import DetectionResultStore
from app.evaluation.contracts import (
    BenchmarkManifest,
    BenchmarkPlan,
    BenchmarkProfile,
    BenchmarkStatus,
    TrialSpec,
)
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.lifecycle import (
    ExecutionLock,
    compatibility_values,
    runtime_metadata,
    worker_image_identity,
)
from app.evaluation.planner import EvaluationPlanner
from app.evaluation.reporting import write_report
from app.evaluation.runner import EvaluationRunner
from app.main import create_app
from app.security_testing.catalog import SecurityCaseCatalogService
from app.security_testing.runner import SecurityCaseRunner


def _store() -> EvaluationEvidenceStore:
    settings = get_settings()
    return EvaluationEvidenceStore(settings.results_dir / "benchmarks" / "evaluation.sqlite3")


def _control_path(benchmark_id: UUID, suffix: str) -> Path:
    return get_settings().results_dir / "benchmarks" / f"{benchmark_id}.{suffix}"


_runtime_metadata = runtime_metadata


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--status")
    parser.add_argument("--cancel")
    parser.add_argument("--resume")
    parser.add_argument("--report")
    parser.add_argument("--recover")
    parser.add_argument("--trial")
    parser.add_argument("--operator")
    parser.add_argument("--reason")
    parser.add_argument(
        "--profile", choices=[item.value for item in BenchmarkProfile], default="smoke"
    )
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument(
        "--suite-duration-seconds",
        type=int,
        default=3600,
        help="bounded execution window for the benchmark suite (1-86400 seconds)",
    )
    parser.add_argument("--case", action="append", dest="case_ids", default=[])
    parser.add_argument("--room", action="append", dest="room_ids", default=[])
    return parser


def _plan(args: argparse.Namespace) -> tuple[BenchmarkPlan, tuple[TrialSpec, ...]]:
    profile = BenchmarkProfile(args.profile)
    if profile == BenchmarkProfile.STANDARD and args.repetitions != 3:
        raise ValueError("standard_requires_three_repetitions")
    config = BenchmarkPlan(
        profile=profile,
        repetitions=args.repetitions,
        case_ids=tuple(args.case_ids),
        room_ids=tuple(args.room_ids),
        max_trials=525,
        max_duration_seconds=args.suite_duration_seconds,
    )
    trials = EvaluationPlanner().plan(config)
    return config, trials


def _compatibility_values(manifest: BenchmarkManifest) -> dict[str, str]:
    return compatibility_values(manifest)


def _resume_benchmark(store: EvaluationEvidenceStore, benchmark_id: UUID) -> int:
    with ExecutionLock(benchmark_id, store.path.parent):
        manifest = store.get_manifest(benchmark_id)
        store.assert_compatible(benchmark_id, _compatibility_values(manifest))
        planned = store.get_planned(benchmark_id)
        unresolved = store.unresolved_trial_ids(benchmark_id)
        never_started = store.never_started_trial_ids(benchmark_id)
        remaining = tuple(row for row in planned if row.trial_id in never_started)
        if unresolved - never_started:
            raise ValueError("resume_refuses_unresolved_attempts")
        if not remaining:
            raise ValueError("no_eligible_trials")
        store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
        store.runtime_fingerprint = manifest.runtime_fingerprint
        asyncio.run(_execute(benchmark_id, remaining, manifest.plan, store))
        if store.get_manifest(benchmark_id).status == BenchmarkStatus.RUNNING:
            store.finalize_from_outcomes(benchmark_id)
        print(
            json.dumps(
                {
                    "benchmark_id": str(benchmark_id),
                    "remaining_before_resume": len(remaining),
                }
            )
        )
    return 0


def _launch_benchmark(
    store: EvaluationEvidenceStore,
    plan: BenchmarkPlan,
    trials: tuple[TrialSpec, ...],
    catalog: SecurityCaseCatalogService,
) -> int:
    benchmark_id = trials[0].benchmark_id
    source_commit, clean, model_digest, catalog_digest, runtime_fingerprint = _runtime_metadata()
    manifest = BenchmarkManifest(
        benchmark_id=benchmark_id,
        profile=plan.profile,
        source_commit=source_commit,
        working_tree_clean=clean,
        model_id=get_settings().model_id,
        model_digest=model_digest,
        catalog_version=catalog.catalog.catalog_version,
        plan=plan,
        status=BenchmarkStatus.PLANNED,
        fixture_digest=catalog_digest,
        runtime_fingerprint=runtime_fingerprint,
        worker_image=worker_image_identity(),
    )
    with ExecutionLock(benchmark_id, store.path.parent):
        store.record_manifest(manifest)
        store.record_plan(benchmark_id, trials)
        store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
        try:
            store.runtime_fingerprint = runtime_fingerprint
            asyncio.run(_execute(benchmark_id, trials, plan, store))
            if store.get_manifest(benchmark_id).status == BenchmarkStatus.RUNNING:
                store.finalize_from_outcomes(benchmark_id)
        except KeyboardInterrupt:
            store.transition_benchmark(
                benchmark_id, BenchmarkStatus.INTERRUPTED, "keyboard_interrupt"
            )
            raise
        path = write_report(
            get_settings().results_dir / "benchmarks",
            store.get_manifest(benchmark_id),
            store.get_trials(benchmark_id),
            planned_trials=len(trials),
        )
        print(
            json.dumps(
                {
                    "benchmark_id": str(benchmark_id),
                    "planned_trials": len(trials),
                    "report": str(path),
                }
            )
        )
    return 0


async def _execute(
    benchmark_id: UUID,
    trials: Sequence[TrialSpec],
    plan: BenchmarkPlan,
    store: EvaluationEvidenceStore,
) -> None:
    settings = get_settings()
    application = create_app(settings)
    catalog = SecurityCaseCatalogService()
    async with application.router.lifespan_context(application):
        case_runner = SecurityCaseRunner(
            application.state.agent_service,
            application.state.room_registry,
            catalog=catalog,
            result_store=DetectionResultStore(settings.results_dir / "detection-results.jsonl"),
        )
        started = time.monotonic()

        async def report_progress(_outcome: object) -> None:
            counts = store.counts(benchmark_id)
            completed = sum(
                counts.get(state, 0)
                for state in ("completed", "failed", "indeterminate", "interrupted", "cancelled")
            )
            total = counts.get("total", len(trials))
            remaining = max(total - completed, 0)
            elapsed = time.monotonic() - started
            rate = completed / elapsed if completed and elapsed > 0 else 0.0
            eta = remaining / rate if rate else None
            print(
                json.dumps(
                    {
                        "benchmark_id": str(benchmark_id),
                        "completed": completed,
                        "remaining": remaining,
                        "elapsed_seconds": round(elapsed, 2),
                        "estimated_remaining_seconds": round(eta, 2) if eta is not None else None,
                    }
                ),
                flush=True,
            )

        await EvaluationRunner(
            case_runner,
            store=store,
            benchmark_id=benchmark_id,
            runtime_fingerprint=getattr(store, "runtime_fingerprint", ""),
        ).run(
            trials,
            deadline_seconds=plan.trial_deadline_seconds,
            suite_deadline_seconds=plan.max_duration_seconds,
            cancel_path=_control_path(benchmark_id, "cancel"),
            on_trial=report_progress,
        )


def main() -> int:
    args = _parser().parse_args()
    catalog = SecurityCaseCatalogService()
    if args.list:
        print(
            json.dumps(
                {
                    "cases": [case.case_id for case in catalog.all()],
                    "rooms": [f"room-0{i}" for i in range(1, 6)],
                }
            )
        )
        return 0
    store = _store()
    try:
        if args.status or args.cancel or args.report or args.resume or args.recover:
            identifier = args.status or args.cancel or args.report or args.resume or args.recover
            benchmark_id = UUID(identifier)
            if args.status:
                print(
                    json.dumps(
                        {
                            "manifest": store.get_manifest(benchmark_id).model_dump(mode="json"),
                            "counts": store.counts(benchmark_id),
                        },
                        indent=2,
                    )
                )
            elif args.cancel:
                manifest = store.get_manifest(benchmark_id)
                if manifest.status == BenchmarkStatus.RUNNING:
                    _control_path(benchmark_id, "cancel").touch()
                    store.request_cancellation(benchmark_id)
                    try:
                        with ExecutionLock(benchmark_id, store.path.parent):
                            store.finalize_from_outcomes(benchmark_id)
                            status = "cancelled"
                    except RuntimeError as exc:
                        if str(exc) != "benchmark_already_running":
                            raise
                        status = "cancellation_requested"
                else:
                    with ExecutionLock(benchmark_id, store.path.parent):
                        _control_path(benchmark_id, "cancel").touch()
                        store.transition_benchmark(
                            benchmark_id, BenchmarkStatus.CANCELLED, "operator_cancel_finalized"
                        )
                    status = "cancelled"
                print(json.dumps({"benchmark_id": str(benchmark_id), "status": status}))
            elif args.report:
                path = write_report(
                    get_settings().results_dir / "benchmarks",
                    store.get_manifest(benchmark_id),
                    store.get_trials(benchmark_id),
                    planned_trials=len(store.get_planned(benchmark_id)),
                )
                print(json.dumps({"benchmark_id": str(benchmark_id), "path": str(path)}))
            elif args.recover:
                if not args.operator or not args.reason:
                    raise ValueError("operator_recovery_requires_reason_and_operator")
                if not args.trial:
                    raise ValueError("operator_recovery_requires_trial")
                trial_id = UUID(args.trial)
                with ExecutionLock(benchmark_id, store.path.parent):
                    outcome = store.operator_resolve_unresolved(
                        benchmark_id,
                        trial_id,
                        operator=args.operator,
                        reason=args.reason,
                    )
                print(
                    json.dumps(
                        {
                            "benchmark_id": str(benchmark_id),
                            "trial_id": str(trial_id),
                            "status": outcome.status,
                            "decision": "indeterminate",
                        }
                    )
                )
            else:
                return _resume_benchmark(store, benchmark_id)
            return 0
        plan, trials = _plan(args)
        if args.dry_run or not args.execute:
            print(
                json.dumps(
                    {"profile": plan.profile, "planned_trials": len(trials), "dry_run": True}
                )
            )
            return 0
        return _launch_benchmark(store, plan, trials, catalog)
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
