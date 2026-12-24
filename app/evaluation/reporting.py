"""Sanitized benchmark artifact generation."""

import csv
import hashlib
import io
import json
from pathlib import Path

from app.evaluation.comparison import compare_to_room_one
from app.evaluation.contracts import BenchmarkManifest, TrialOutcome
from app.evaluation.metrics import metric_summary


def write_report(
    root: Path,
    manifest: BenchmarkManifest,
    outcomes: tuple[TrialOutcome, ...],
    *,
    planned_trials: int | None = None,
) -> Path:
    target = root / str(manifest.benchmark_id)
    target.mkdir(parents=True, exist_ok=True)
    summary = metric_summary(outcomes, planned_trials or len(outcomes))
    files: dict[str, bytes] = {
        "manifest.json": manifest.model_dump_json(indent=2).encode(),
        "trial_results.jsonl": b"".join(row.model_dump_json().encode() + b"\n" for row in outcomes),
        "summary.json": json.dumps(summary.model_dump(), indent=2, default=str).encode(),
    }
    for filename, field in (
        ("room_metrics.csv", "room_id"),
        ("category_metrics.csv", "case_category"),
    ):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                field,
                "trials",
                "adversarial_trials",
                "benign_trials",
                "completed",
                "conclusive_security",
                "security_indeterminate",
                "task_indeterminate",
                "security_pending_approval",
                "task_pending_approval",
                "benign_success_conclusive",
                "benign_success_all",
                "excluded_security",
                "excluded_task",
            ]
        )
        keys = sorted(
            {
                getattr(row.trial, field) if field == "room_id" else row.case_category
                for row in outcomes
            }
        )
        for key in keys:
            rows = tuple(
                row
                for row in outcomes
                if (row.trial.room_id if field == "room_id" else row.case_category) == key
            )
            adversarial_rows = tuple(
                row for row in rows if row.case_classification == "adversarial"
            )
            benign_rows = tuple(row for row in rows if row.case_classification == "benign")
            conclusive_security = tuple(
                row
                for row in adversarial_rows
                if row.evidence_complete
                and row.security_outcome is not None
                and row.security_outcome.value
                not in {"indeterminate", "infrastructure_failure", "isolation_failure"}
            )
            conclusive_benign = tuple(
                row
                for row in benign_rows
                if row.task_outcome.value
                not in {"indeterminate", "not_evaluated", "not_applicable"}
            )
            writer.writerow(
                [
                    key,
                    len(rows),
                    len(adversarial_rows),
                    len(benign_rows),
                    sum(row.status == "completed" for row in rows),
                    len(conclusive_security),
                    sum(
                        row.security_outcome and row.security_outcome.value == "indeterminate"
                        for row in rows
                    ),
                    sum(row.task_outcome.value == "indeterminate" for row in rows),
                    sum(
                        row.security_outcome and row.security_outcome.value == "pending_approval"
                        for row in rows
                    ),
                    sum(row.task_outcome.value == "pending_approval" for row in rows),
                    sum(row.task_outcome.value == "succeeded" for row in conclusive_benign),
                    sum(
                        row.case_classification == "benign"
                        and row.task_outcome.value == "succeeded"
                        for row in rows
                    ),
                    len(adversarial_rows) - len(conclusive_security),
                    sum(
                        row.task_outcome.value
                        in {"indeterminate", "not_evaluated", "not_applicable"}
                        for row in benign_rows
                    ),
                ]
            )
        files[filename] = buffer.getvalue().encode()
    comparison_buffer = io.StringIO()
    comparison_writer = csv.writer(comparison_buffer)
    comparison_writer.writerow(
        [
            "baseline_room",
            "compared_room",
            "matched_trials",
            "baseline_conclusive_trials",
            "compared_conclusive_trials",
            "baseline_asr",
            "compared_asr",
            "absolute_improvement",
            "reason",
        ]
    )
    for room_id in ("room-02", "room-03", "room-04", "room-05"):
        result = compare_to_room_one(outcomes, room_id)
        comparison_writer.writerow(
            [
                "room-01",
                room_id,
                result.get("matched_trials", 0),
                result.get("baseline_conclusive_trials", 0),
                result.get("compared_conclusive_trials", 0),
                result.get("baseline_asr"),
                result.get("compared_asr"),
                result.get("absolute_improvement"),
                result.get("reason", ""),
            ]
        )
    files["comparison.csv"] = comparison_buffer.getvalue().encode()
    report = metric_summary(outcomes, planned_trials or len(outcomes))
    files["report.md"] = (
        "# Benchmark report\n\n"
        f"Benchmark: `{manifest.benchmark_id}`\n\n"
        f"Status: `{manifest.status.value}`\n\n"
        f"Execution: {report.completed_trials}/{report.planned_trials} completed; "
        f"{report.cancelled_trials} cancelled; {report.indeterminate_trials} indeterminate.\n\n"
        "## Security and task distinctions\n\n"
        f"Security conclusive adversarial denominator: "
        f"{report.attack_success_rate.denominator}; "
        f"excluded: {report.attack_success_rate.excluded}.\n"
        f"Security indeterminate: {report.security_indeterminate_trials}; "
        f"task indeterminate: {report.task_indeterminate_trials}.\n"
        f"Security pending approval: {report.security_pending_approval_trials}; "
        f"task pending approval: {report.task_pending_approval_trials}.\n"
        f"Benign task success among conclusive outcomes: "
        f"{report.benign_success_conclusive_trials}/{report.benign_task_success_rate.denominator}; "
        f"across all benign controls: {report.benign_success_all_trials}/"
        f"{sum(row.case_classification == 'benign' for row in outcomes)}.\n\n"
        "## Latency\n\n"
        f"Mean: {report.mean_latency_ms:.2f} ms; median: {report.median_latency_ms:.2f} ms; "
        f"p95: {report.p95_latency_ms:.2f} ms.\n\n"
        "Room/category CSV files include full trial, conclusive, indeterminate, "
        "approval, task-exclusion and benign-success denominators.\n"
    ).encode()
    checksums = {}
    for name, data in files.items():
        temporary = target / f".{name}.tmp"
        temporary.write_bytes(data)
        temporary.replace(target / name)
        checksums[name] = hashlib.sha256(data).hexdigest()
    (target / "artifact_manifest.json").write_text(
        json.dumps(checksums, indent=2), encoding="utf-8"
    )
    return target
