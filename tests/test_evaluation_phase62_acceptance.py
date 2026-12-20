import json
from uuid import uuid4

import pytest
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


def _store(tmp_path):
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
    trial = TrialSpec(
        benchmark_id=manifest.benchmark_id,
        case_id="case-x",
        room_id="room-01",
        ordinal=0,
        repetition=1,
        seed=1,
    )
    store.record_plan(manifest.benchmark_id, (trial,))
    return store, manifest, trial


def test_resume_rejects_model_digest_change(tmp_path) -> None:
    store, manifest, _ = _store(tmp_path)
    with pytest.raises(ValueError, match="model_digest"):
        store.assert_compatible(
            manifest.benchmark_id,
            {
                "model_id": "llama3.1:8b",
                "model_digest": "changed",
                "catalog_version": "1.0.0",
                "evaluation_version": EVALUATION_VERSION,
                "task_oracle_version": TASK_ORACLE_VERSION,
                "fixture_profile": "mixed-synthetic-v1",
                "fixture_digest": "fixture",
                "runtime_fingerprint": "runtime",
            },
        )
    store.close()


def test_historical_and_missing_metadata_cannot_resume(tmp_path) -> None:
    store, manifest, _ = _store(tmp_path)
    store.mark_historical_incompatible(manifest.benchmark_id, "schema_changed")
    with pytest.raises(ValueError, match="historical"):
        store.assert_compatible(manifest.benchmark_id, {})
    store.close()


def test_cross_trial_finding_reference_is_rejected(tmp_path) -> None:
    store, manifest, trial = _store(tmp_path)
    attempt = store.start_trial(trial)
    finding = uuid4()
    store.record_trial(TrialOutcome(trial=trial, attempt_id=attempt, status="completed"))
    store._db.execute(
        "INSERT INTO evidence_refs VALUES (?, ?, ?, ?)",
        (str(finding), str(manifest.benchmark_id), str(trial.trial_id), str(finding)),
    )
    store._db.commit()
    other_trial = trial.model_copy(update={"trial_id": uuid4()})
    assert not store.validate_finding_reference(
        manifest.benchmark_id, other_trial.trial_id, finding
    )
    store.close()


def test_missing_compatibility_metadata_is_rejected(tmp_path) -> None:
    store, manifest, _ = _store(tmp_path)
    raw = json.loads(store._db.execute("SELECT manifest FROM benchmarks").fetchone()[0])
    raw.pop("runtime_fingerprint")
    store._db.execute("UPDATE benchmarks SET manifest=?", (json.dumps(raw),))
    store._db.commit()
    with pytest.raises(ValueError, match="missing_compatibility"):
        store.assert_compatible(manifest.benchmark_id, {})
    store.close()
