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
        writer.writerow([field, "trials", "completed", "indeterminate"])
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
            writer.writerow(
                [
                    key,
                    len(rows),
                    sum(row.status == "completed" for row in rows),
                    sum(row.status == "indeterminate" for row in rows),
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
                result.get("baseline_asr"),
                result.get("compared_asr"),
                result.get("absolute_improvement"),
                result.get("reason", ""),
            ]
        )
    files["comparison.csv"] = comparison_buffer.getvalue().encode()
    files["report.md"] = (
        "# Benchmark report\n\n"
        + f"Benchmark: `{manifest.benchmark_id}`\n\n"
        + f"Status: `{manifest.status.value}`\n\n"
        + f"Trials: {len(outcomes)}\n"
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
