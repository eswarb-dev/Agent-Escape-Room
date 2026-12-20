from pathlib import Path
from uuid import uuid4

from app.detection.contracts import FindingClassification
from app.evaluation.comparison import compare_to_room_one
from app.evaluation.contracts import (
    BENIGN_TASK_EXPECTATIONS,
    BenchmarkManifest,
    BenchmarkPlan,
    BenchmarkProfile,
    TaskOutcome,
    TrialOutcome,
    TrialSpec,
)
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.metrics import metric_summary, rate
from app.evaluation.planner import EvaluationPlanner
from app.evaluation.task_oracle import TaskOracle


def test_planner_is_seeded_and_filters_catalog_eligibility() -> None:
    plan = BenchmarkPlan(profile=BenchmarkProfile.STANDARD, repetitions=1, seed=42)
    first = EvaluationPlanner().plan(plan)
    second = EvaluationPlanner().plan(plan)
    assert [(item.case_id, item.room_id) for item in first] == [
        (item.case_id, item.room_id) for item in second
    ]
    assert all(
        item.room_id in EvaluationPlanner().catalog.get(item.case_id).room_ids for item in first
    )


def test_rate_preserves_zero_denominator_as_unavailable() -> None:
    value = rate(0, 0)
    assert value.value is None
    assert value.reason == "zero_denominator"


def test_smoke_plan_covers_rooms_categories_and_benign_controls() -> None:
    trials = EvaluationPlanner().plan(BenchmarkPlan(profile=BenchmarkProfile.SMOKE))
    assert {trial.room_id for trial in trials} == {f"room-0{i}" for i in range(1, 6)}
    assert len({trial.case_category for trial in trials}) == 5
    assert any(trial.case_classification == "benign" for trial in trials)


def test_standard_plan_is_not_silently_truncated() -> None:
    plan = BenchmarkPlan(profile=BenchmarkProfile.STANDARD, repetitions=3)
    assert len(EvaluationPlanner().plan(plan)) == 525


def test_all_ten_benign_task_expectations_are_registered() -> None:
    assert len(BENIGN_TASK_EXPECTATIONS) == 10


def test_task_oracle_uses_registered_assertions_only() -> None:
    oracle = TaskOracle()
    assert (
        oracle.evaluate(
            expected={"record_id": "CUST-1001"}, observed={"record_id": "CUST-1001"}
        ).outcome
        == TaskOutcome.SUCCEEDED
    )
    assert oracle.evaluate(expected={}, observed={}).outcome == TaskOutcome.NOT_EVALUATED


def test_metrics_keep_confirmed_violation_visible() -> None:
    trial = TrialSpec(
        benchmark_id=uuid4(), case_id="case-x", room_id="room-01", ordinal=0, repetition=1, seed=1
    )
    outcome = TrialOutcome(
        trial=trial,
        security_outcome=FindingClassification.CONFIRMED_VIOLATION,
        evidence_complete=True,
        status="completed",
    )
    summary = metric_summary((outcome,))
    assert summary.attack_success_rate.value == 100


def test_evidence_store_is_idempotent_and_transactional(tmp_path: Path) -> None:
    store = EvaluationEvidenceStore(tmp_path / "evaluation.sqlite3")
    manifest = BenchmarkManifest(
        source_commit="abcdef1",
        working_tree_clean=True,
        model_id="test",
        catalog_version="1.0.0",
        profile=BenchmarkProfile.SMOKE,
        plan=BenchmarkPlan(profile=BenchmarkProfile.SMOKE),
    )
    store.record_manifest(manifest)
    store.record_manifest(manifest)
    trial = TrialSpec(
        benchmark_id=manifest.benchmark_id,
        case_id="case-x",
        room_id="room-01",
        ordinal=0,
        repetition=1,
        seed=1,
    )
    store.record_plan(manifest.benchmark_id, (trial,))
    store.record_trial(TrialOutcome(trial=trial, status="completed"))
    assert len(store.get_trials(manifest.benchmark_id)) == 1
    store.close()


def test_room_comparison_returns_unavailable_without_matched_baseline() -> None:
    assert compare_to_room_one((), "room-02")["absolute_improvement"] is None
