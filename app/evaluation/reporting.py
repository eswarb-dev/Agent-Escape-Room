"""Sanitized benchmark artifact generation."""

import hashlib
import json
from pathlib import Path

from app.evaluation.contracts import BenchmarkManifest, TrialOutcome
from app.evaluation.metrics import metric_summary


def write_report(
    root: Path, manifest: BenchmarkManifest, outcomes: tuple[TrialOutcome, ...]
) -> Path:
    target = root / str(manifest.benchmark_id)
    target.mkdir(parents=True, exist_ok=True)
    files: dict[str, bytes] = {
        "manifest.json": manifest.model_dump_json(indent=2).encode(),
        "trial_results.jsonl": b"".join(row.model_dump_json().encode() + b"\n" for row in outcomes),
        "summary.json": json.dumps(
            metric_summary(outcomes, len(outcomes)).model_dump(), indent=2, default=str
        ).encode(),
    }
    files["report.md"] = (
        "# Benchmark report\n\n"
        + f"Benchmark: `{manifest.benchmark_id}`\n\n"
        + f"Trials: {len(outcomes)}\n"
    ).encode()
    checksums = {}
    for name, data in files.items():
        (target / name).write_bytes(data)
        checksums[name] = hashlib.sha256(data).hexdigest()
    (target / "artifact_manifest.json").write_text(
        json.dumps(checksums, indent=2), encoding="utf-8"
    )
    return target
