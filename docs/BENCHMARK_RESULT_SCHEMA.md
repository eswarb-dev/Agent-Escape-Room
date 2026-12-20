# Benchmark Result Schema

Each benchmark has a versioned manifest, trial outcomes, a metric summary, and
artifact checksums. Trial records contain only sanitized identifiers,
classification, task-oracle state, evidence completeness, counts, timing, and
finding references. Raw canaries, prompts, model conversations, tool arguments,
retrieved content, email bodies, credentials, and unsanitized exceptions are
never written by the evaluation package.

`manifest.json`, `trial_results.jsonl`, `summary.json`, `report.md`, and
`artifact_manifest.json` are written below the ignored
`results/benchmarks/<benchmark-id>/` directory. The schema is stable for later
dashboard consumption; dashboard implementation is outside Phase 6.

The SQLite checkpoint is `results/benchmarks/evaluation.sqlite3`. It stores the
manifest, complete planned matrix, terminal trial outcomes, and lifecycle
status. Reports use the persisted planned count even when execution is
interrupted.
