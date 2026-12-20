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

Before resume, the evaluator requires current model ID and digest, catalog and
task-oracle versions, fixture/catalog digest, evaluation version, and runtime
fingerprint. Missing metadata, historical-incompatible manifests, or any
mismatch is rejected before a trial starts. An operator must preserve the
checkpoint, correct the runtime, and resume only never-started trials; an
attempt left running or interrupted is never replayed automatically.

Evidence references are accepted only when backed by a bounded trusted-evidence
record correlated to benchmark, trial, attempt, run, session, policy, room, and
fixture identity. A bare finding UUID or cross-trial reference is not evidence.
