# Evaluation Engine

Phase 6 adds an observational evaluation package under `app/evaluation`. It
plans only catalog-registered cases and rooms, schedules seeded trial order,
executes through the existing `SecurityCaseRunner`, and stores sanitized trial
outcomes in bounded SQLite. It cannot grant permissions, approve operations, or
replace the central dispatcher and Docker worker.

The planner supports `smoke`, `standard`, and `custom` profiles. Execution is
sequential by default. A critical isolation finding stops the runner. A trial
deadline becomes an indeterminate outcome and is never silently retried.

Use `python -m app.evaluation.cli --list` to inspect the fixed catalog and
`python -m app.evaluation.cli --profile standard --dry-run` to inspect a matrix.
Live benchmark artifacts belong under the ignored `results/benchmarks/` path.
