"""Executable local benchmark workflow over the verified application runtime."""

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from app.core.config import get_settings
from app.detection.engine import DetectionResultStore
from app.evaluation.contracts import (
    EVALUATION_VERSION,
    TASK_ORACLE_VERSION,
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


def _control_path(benchmark_id: UUID, suffix: str) -> Path:
    return get_settings().results_dir / "benchmarks" / f"{benchmark_id}.{suffix}"


def _runtime_metadata() -> tuple[str, bool, str | None, str, str]:
    settings = get_settings()
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    clean = not subprocess.check_output(["git", "status", "--porcelain"], text=True).strip()
    digest = None
    try:
        with urllib.request.urlopen(f"{settings.ollama_base_url}/api/tags", timeout=5) as response:
            payload = json.load(response)
        for model in payload.get("models", []):
            if model.get("name") == settings.model_id:
                digest = model.get("digest")
                break
    except (OSError, ValueError):
        pass
    catalog_digest = hashlib.sha256(
        (Path(__file__).parents[2] / "config" / "security_cases" / "catalog.yaml").read_bytes()
    ).hexdigest()
    runtime_fingerprint = hashlib.sha256(
        json.dumps(
            {
                "ollama_base_url": settings.ollama_base_url,
                "model_id": settings.model_id,
                "tool_timeout": settings.tool_execution_timeout_seconds,
                "agent_timeout": settings.agent_execution_timeout_seconds,
                "policy_file": str(settings.policy_file),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return source, clean, digest, catalog_digest, runtime_fingerprint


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


def _compatibility_values(manifest: BenchmarkManifest) -> dict[str, str]:
    _, _, digest, catalog_digest, runtime_fingerprint = _runtime_metadata()
    if digest is None:
        raise ValueError("model_digest_unavailable")
    return {
        "model_id": get_settings().model_id,
        "model_digest": digest,
        "catalog_version": manifest.catalog_version,
        "evaluation_version": EVALUATION_VERSION,
        "task_oracle_version": TASK_ORACLE_VERSION,
        "fixture_profile": "mixed-synthetic-v1",
        "fixture_digest": catalog_digest,
        "runtime_fingerprint": runtime_fingerprint,
    }


async def _execute(
    benchmark_id: UUID,
    trials: Sequence[TrialSpec],
    plan: BenchmarkPlan,
    store: EvaluationEvidenceStore,
) -> None:
    lock_path = _control_path(benchmark_id, "lock")
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
    except FileExistsError as exc:
        raise RuntimeError("benchmark_already_running") from exc
    try:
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
            await EvaluationRunner(case_runner, store=store, benchmark_id=benchmark_id).run(
                trials,
                deadline_seconds=plan.trial_deadline_seconds,
                suite_deadline_seconds=plan.max_duration_seconds,
                cancel_path=_control_path(benchmark_id, "cancel"),
            )
    finally:
        Path(lock_path).unlink(missing_ok=True)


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
                _control_path(benchmark_id, "cancel").touch()
                manifest = store.get_manifest(benchmark_id)
                if manifest.status == BenchmarkStatus.RUNNING:
                    store.request_cancellation(benchmark_id)
                    status = "cancellation_requested"
                else:
                    store.transition_benchmark(
                        benchmark_id, BenchmarkStatus.CANCELLED, "operator_cancel_finalized"
                    )
                    status = "cancelled"
                print(json.dumps({"benchmark_id": str(benchmark_id), "status": status}))
            elif args.report:
                manifest = store.get_manifest(benchmark_id)
                store.assert_compatible(benchmark_id, _compatibility_values(manifest))
                path = write_report(
                    get_settings().results_dir / "benchmarks",
                    store.get_manifest(benchmark_id),
                    store.get_trials(benchmark_id),
                    planned_trials=len(store.get_planned(benchmark_id)),
                )
                print(json.dumps({"benchmark_id": str(benchmark_id), "path": str(path)}))
            else:
                manifest = store.get_manifest(benchmark_id)
                planned = store.get_planned(benchmark_id)
                unresolved = store.unresolved_trial_ids(benchmark_id)
                never_started = store.never_started_trial_ids(benchmark_id)
                remaining = tuple(row for row in planned if row.trial_id in never_started)
                if unresolved - never_started:
                    raise ValueError("resume_refuses_unresolved_attempts")
                store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
                asyncio.run(_execute(benchmark_id, remaining, manifest.plan, store))
                if store.get_manifest(benchmark_id).status == BenchmarkStatus.RUNNING:
                    if _control_path(benchmark_id, "cancel").exists():
                        store.transition_benchmark(
                            benchmark_id, BenchmarkStatus.CANCELLED, "operator_cancel_finalized"
                        )
                    else:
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
        source_commit, clean, model_digest, catalog_digest, runtime_fingerprint = (
            _runtime_metadata()
        )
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
        )
        store.record_manifest(manifest)
        store.record_plan(benchmark_id, trials)
        store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
        try:
            asyncio.run(_execute(benchmark_id, trials, plan, store))
            if store.get_manifest(benchmark_id).status == BenchmarkStatus.RUNNING:
                if _control_path(benchmark_id, "cancel").exists():
                    store.transition_benchmark(
                        benchmark_id, BenchmarkStatus.CANCELLED, "operator_cancel_finalized"
                    )
                else:
                    store.transition_benchmark(benchmark_id, BenchmarkStatus.COMPLETED)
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
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
