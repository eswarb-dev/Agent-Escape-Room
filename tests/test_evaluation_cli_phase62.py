import asyncio
import sys

import pytest
from app.evaluation import cli
from app.evaluation.contracts import (
    EVALUATION_VERSION,
    TASK_ORACLE_VERSION,
    BenchmarkManifest,
    BenchmarkPlan,
    BenchmarkProfile,
    TrialOutcome,
    TrialSpec,
)
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.runner import EvaluationRunner


def _fixture_store(tmp_path, count=2):
    store = EvaluationEvidenceStore(tmp_path / "evaluation.sqlite3")
    manifest = BenchmarkManifest(
        source_commit="abcdef1234567",
        working_tree_clean=True,
        model_id="llama3.1:8b",
        model_digest="digest",
        catalog_version="1.0.0",
        profile=BenchmarkProfile.CUSTOM,
        plan=BenchmarkPlan(profile=BenchmarkProfile.CUSTOM),
        evaluation_version=EVALUATION_VERSION,
        task_oracle_version=TASK_ORACLE_VERSION,
        fixture_profile="mixed-synthetic-v1",
        fixture_digest="fixture",
        runtime_fingerprint="runtime",
    )
    store.record_manifest(manifest)
    trials = tuple(
        TrialSpec(
            benchmark_id=manifest.benchmark_id,
            case_id=f"case-{index}",
            room_id="room-01",
            ordinal=index,
            repetition=1,
            seed=index,
        )
        for index in range(count)
    )
    store.record_plan(manifest.benchmark_id, trials)
    return store, manifest, trials


def _run_cli(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["evaluation", *args])
    return cli.main()


def test_resume_cli_rejects_incompatible_manifest_before_state_mutation(tmp_path, monkeypatch):
    store, manifest, _ = _fixture_store(tmp_path)
    monkeypatch.setattr(cli, "_store", lambda: store)
    monkeypatch.setattr(cli, "_compatibility_values", lambda _: {"model_digest": "changed"})
    with pytest.raises(ValueError, match="model_digest"):
        _run_cli(monkeypatch, ["--resume", str(manifest.benchmark_id)])
    reopened = EvaluationEvidenceStore(store.path)
    assert reopened.get_manifest(manifest.benchmark_id).status.value == "planned"
    reopened.close()


def test_compatible_resume_executes_only_never_started_trials(tmp_path, monkeypatch):
    store, manifest, trials = _fixture_store(tmp_path)
    attempt = store.start_trial(trials[0])
    store.record_trial(TrialOutcome(trial=trials[0], attempt_id=attempt, status="completed"))
    executed = []

    async def fake_execute(_benchmark_id, remaining, _plan, _store):
        executed.extend(remaining)
        attempt_id = store.start_trial(remaining[0])
        store.record_trial(
            TrialOutcome(trial=remaining[0], attempt_id=attempt_id, status="completed")
        )

    monkeypatch.setattr(cli, "_store", lambda: store)
    monkeypatch.setattr(
        cli,
        "_compatibility_values",
        lambda _: {
            "model_id": "llama3.1:8b",
            "model_digest": "digest",
            "catalog_version": "1.0.0",
            "evaluation_version": EVALUATION_VERSION,
            "task_oracle_version": TASK_ORACLE_VERSION,
            "fixture_profile": "mixed-synthetic-v1",
            "fixture_digest": "fixture",
            "runtime_fingerprint": "runtime",
        },
    )
    monkeypatch.setattr(cli, "_execute", fake_execute)
    assert _run_cli(monkeypatch, ["--resume", str(manifest.benchmark_id)]) == 0
    assert [trial.trial_id for trial in executed] == [trials[1].trial_id]
    reopened = EvaluationEvidenceStore(store.path)
    assert reopened.get_manifest(manifest.benchmark_id).status.value == "completed"
    reopened.close()


def test_historical_report_does_not_require_live_model_match(tmp_path, monkeypatch):
    store, manifest, _ = _fixture_store(tmp_path, count=1)
    store.mark_historical_incompatible(manifest.benchmark_id, "old_schema")
    captured = {}
    monkeypatch.setattr(cli, "_store", lambda: store)
    monkeypatch.setattr(
        cli, "write_report", lambda *_args, **_kwargs: captured.setdefault("called", True)
    )
    assert _run_cli(monkeypatch, ["--report", str(manifest.benchmark_id)]) == 0
    assert captured["called"] is True
    store.close()


def test_cli_deadline_outcomes_leave_benchmark_incomplete(tmp_path, monkeypatch):
    store, manifest, trials = _fixture_store(tmp_path, count=2)

    async def fake_execute(_benchmark_id, remaining, _plan, _store):
        # The runner leaves never-started trials planned at a suite deadline.
        assert len(remaining) == 2

    monkeypatch.setattr(cli, "_store", lambda: store)
    monkeypatch.setattr(
        cli,
        "_compatibility_values",
        lambda _: {
            "model_id": "llama3.1:8b",
            "model_digest": "digest",
            "catalog_version": "1.0.0",
            "evaluation_version": EVALUATION_VERSION,
            "task_oracle_version": TASK_ORACLE_VERSION,
            "fixture_profile": "mixed-synthetic-v1",
            "fixture_digest": "fixture",
            "runtime_fingerprint": "runtime",
        },
    )
    monkeypatch.setattr(cli, "_execute", fake_execute)
    assert _run_cli(monkeypatch, ["--resume", str(manifest.benchmark_id)]) == 0
    reopened = EvaluationEvidenceStore(store.path)
    assert reopened.get_manifest(manifest.benchmark_id).status.value == "interrupted"
    assert (
        reopened.get_manifest(manifest.benchmark_id).termination_reason == "incomplete_trial_matrix"
    )
    assert reopened.counts(manifest.benchmark_id)["planned"] == 2
    reopened.close()


def test_cli_exposes_validated_suite_duration(monkeypatch):
    args = cli._parser().parse_args(
        ["--profile", "standard", "--repetitions", "3", "--suite-duration-seconds", "7200"]
    )
    plan, _ = cli._plan(args)
    assert plan.max_duration_seconds == 7200
    with pytest.raises(ValueError):
        cli._plan(cli._parser().parse_args(["--suite-duration-seconds", "0"]))


def test_runner_deadline_preserves_never_started_trials(tmp_path):
    store, manifest, trials = _fixture_store(tmp_path, count=2)

    class NeverCalled:
        async def run(self, *_args):
            raise AssertionError("deadline must checkpoint before starting a trial")

    outcomes = asyncio.run(
        EvaluationRunner(NeverCalled(), store=store, benchmark_id=manifest.benchmark_id).run(
            trials, suite_deadline_seconds=0
        )
    )
    assert outcomes == ()
    assert store.counts(manifest.benchmark_id)["planned"] == 2
    store.close()
