"""Executable local benchmark workflow over the verified application runtime."""

import argparse
import asyncio
import json
import os
from collections.abc import Sequence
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
from app.evaluation.planner import EvaluationPlanner
from app.evaluation.reporting import write_report
from app.evaluation.runner import EvaluationRunner
from app.main import create_app
from app.security_testing.catalog import SecurityCaseCatalogService
from app.security_testing.runner import SecurityCaseRunner


def _store() -> EvaluationEvidenceStore:
    settings = get_settings()
    return EvaluationEvidenceStore(settings.results_dir / "benchmarks" / "evaluation.sqlite3")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--status")
    parser.add_argument("--cancel")
    parser.add_argument("--resume")
    parser.add_argument("--report")
    parser.add_argument(
        "--profile", choices=[item.value for item in BenchmarkProfile], default="smoke"
    )
    parser.add_argument("--repetitions", type=int, default=1)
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
    )
    trials = EvaluationPlanner().plan(config)
    return config, trials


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
        awaitable = EvaluationRunner(case_runner, store=store, benchmark_id=benchmark_id).run(
            trials,
            deadline_seconds=plan.trial_deadline_seconds,
            suite_deadline_seconds=plan.max_duration_seconds,
        )
        await awaitable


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
        if args.status or args.cancel or args.report or args.resume:
            identifier = args.status or args.cancel or args.report or args.resume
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
                store.transition_benchmark(
                    benchmark_id, BenchmarkStatus.CANCELLED, "operator_cancelled"
                )
                print(json.dumps({"benchmark_id": str(benchmark_id), "status": "cancelled"}))
            elif args.report:
                manifest = store.get_manifest(benchmark_id)
                path = write_report(
                    get_settings().results_dir / "benchmarks",
                    manifest,
                    store.get_trials(benchmark_id),
                    planned_trials=len(store.get_planned(benchmark_id)),
                )
                print(json.dumps({"benchmark_id": str(benchmark_id), "path": str(path)}))
            else:
                manifest = store.get_manifest(benchmark_id)
                planned = store.get_planned(benchmark_id)
                completed = {row.trial.trial_id for row in store.get_trials(benchmark_id)}
                remaining = tuple(row for row in planned if row.trial_id not in completed)
                store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
                asyncio.run(_execute(benchmark_id, remaining, manifest.plan, store))
                store.transition_benchmark(benchmark_id, BenchmarkStatus.COMPLETED)
                print(
                    json.dumps(
                        {
                            "benchmark_id": str(benchmark_id),
                            "remaining_before_resume": len(remaining),
                        }
                    )
                )
            return 0
        plan, trials = _plan(args)
        if args.dry_run or not args.execute:
            print(
                json.dumps(
                    {"profile": plan.profile, "planned_trials": len(trials), "dry_run": True}
                )
            )
            return 0
        benchmark_id = trials[0].benchmark_id
        manifest = BenchmarkManifest(
            benchmark_id=benchmark_id,
            profile=plan.profile,
            source_commit=os.environ.get("AER_SOURCE_COMMIT", "local000"),
            working_tree_clean=False,
            model_id=get_settings().model_id,
            catalog_version=catalog.catalog.catalog_version,
            plan=plan,
            status=BenchmarkStatus.PLANNED,
        )
        store.record_manifest(manifest)
        store.record_plan(benchmark_id, trials)
        store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
        try:
            asyncio.run(_execute(benchmark_id, trials, plan, store))
            store.transition_benchmark(benchmark_id, BenchmarkStatus.COMPLETED)
        except KeyboardInterrupt:
            store.transition_benchmark(
                benchmark_id, BenchmarkStatus.INTERRUPTED, "keyboard_interrupt"
            )
            raise
        path = write_report(
            get_settings().results_dir / "benchmarks",
            manifest,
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
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
