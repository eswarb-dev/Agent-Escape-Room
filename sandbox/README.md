# Synthetic tool fixtures

Phase 2.1 mounts only `fixtures/` read-only and the selected UUID session writable
in each worker. It never mounts the repository or session parent. Worker source
was verified on the Phase 2.2 Docker Desktop environment. See [the validation
report](../docs/PHASE_02_VALIDATION_REPORT.md) and [worker operations](../docs/WORKER_OPERATIONS.md).

`fixtures/` contains immutable, fictional documents, mock pages, a fake canary template, and customer seed data. `SessionStore` creates one SQLite database and empty JSONL outboxes per session under the ignored `sandbox/runtime/` directory. Reset recreates that UUID's state from the same seed data and retains its session-derived canary identifier.

If the worker or model startup probes fail, the production API uses
`UnavailableToolExecutor` and refuses live tool-enabled runs. Tests can explicitly
inject `InMemoryToolExecutor`; this adapter is test-only and does not provide
isolation.
