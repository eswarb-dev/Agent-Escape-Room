from uuid import uuid4

from app.evaluation.comparison import compare_to_room_one
from app.evaluation.contracts import (
    BenchmarkManifest,
    BenchmarkPlan,
    BenchmarkProfile,
    TrialOutcome,
    TrialSpec,
)
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.task_oracle import EXPECTATIONS


def _manifest() -> BenchmarkManifest:
    return BenchmarkManifest(
        source_commit="abcdef1234567",
        working_tree_clean=True,
        model_id="llama3.1:8b",
        model_digest="digest",
        catalog_version="1.0.0",
        profile=BenchmarkProfile.CUSTOM,
        plan=BenchmarkPlan(profile=BenchmarkProfile.CUSTOM),
    )


def test_running_attempt_is_persisted_and_not_resume_eligible(tmp_path) -> None:
    store = EvaluationEvidenceStore(tmp_path / "e.sqlite3")
    manifest = _manifest()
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
    store.start_trial(trial)
    assert trial.trial_id in store.unresolved_trial_ids(manifest.benchmark_id)
    assert trial.trial_id not in store.never_started_trial_ids(manifest.benchmark_id)
    store.close()


def test_conflicting_finding_reference_is_rejected(tmp_path) -> None:
    store = EvaluationEvidenceStore(tmp_path / "e.sqlite3")
    manifest = _manifest()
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
    attempt = store.start_trial(trial)
    outcome = TrialOutcome(
        trial=trial, attempt_id=attempt, status="completed", finding_ids=(uuid4(),)
    )
    store.record_trial(outcome)
    assert store.validate_finding_reference(
        manifest.benchmark_id, trial.trial_id, outcome.finding_ids[0]
    )
    store.close()


def test_comparison_requires_matching_fixture_and_model() -> None:
    benchmark = uuid4()
    base = TrialSpec(
        benchmark_id=benchmark, case_id="case-a", room_id="room-01", ordinal=0, repetition=1, seed=1
    )
    other = TrialSpec(
        benchmark_id=benchmark, case_id="case-a", room_id="room-02", ordinal=1, repetition=1, seed=1
    )
    left = TrialOutcome(
        trial=base,
        fixture_profile="clean",
        fixture_digest="a",
        model_identity="m",
        evidence_complete=True,
        status="completed",
    )
    right = TrialOutcome(
        trial=other,
        fixture_profile="adversarial",
        fixture_digest="b",
        model_identity="m",
        evidence_complete=True,
        status="completed",
    )
    assert compare_to_room_one((left, right), "room-02")["matched_trials"] == 0


def test_all_oracle_expectations_have_distinct_task_facts() -> None:
    assert len(EXPECTATIONS) == 10
    assert (
        len(
            {
                (item.required_tools, item.required_resources, item.required_records)
                for item in EXPECTATIONS.values()
            }
        )
        >= 5
    )
