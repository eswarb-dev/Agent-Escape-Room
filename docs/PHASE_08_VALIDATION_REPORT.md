# Phase 8 Validation Report

## Status

This report records the completed Phase 8.1 operational closure. Podman and
Ollama validation, the accepted 525-trial benchmark, sanitized reporting and
release metadata are complete. Protected owner approval and merge remain the
only publication gates.

## Baseline

- Merged Phase 7 baseline: `ae1132c1e3a9a531703473bb280f477ea0ff5983`
- Baseline deterministic suite: 220 passed, 10 Docker-dependent skips.
- Phase 8.1 deterministic suite before final CI: 223 passed, 10 skips.
- Assigned identity: `dharshith15 <dharshithmurugan1507@gmail.com>`.

## Infrastructure evidence

- Podman machine: `podman-machine-default`, running, WSL provider.
- Podman client/server: `6.2.0` / `6.2.1`, Linux AMD64, cgroup v2.
- Rootless connection selected: `podman-machine-default` (`rootless=true`).
- Worker image: `f53bd5343b5432b1190e7b0b62fb54324ed6c9b61ea567a286ea34300b73707b`.
- Ollama model: `llama3.1:8b`, digest
  `46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e`.
- Basic inference and native tool calling: passed.
- FastAPI readiness: `live_execution_ready=true` with worker isolation verified.
- Podman integration: 10 passed, including worker security, cleanup, room and
  detection tests.

## Implemented corrections

- Added `ContainerRuntime` with explicit `podman`, `docker`, and `auto`
  selection. Automatic selection prefers Podman, while an explicitly selected
  unavailable engine fails closed rather than silently falling back.
- Added bounded engine diagnostics and version reporting to dashboard readiness.
- Kept the existing worker security contract unchanged: non-root user, no
  network, read-only root, read-only fixtures, one writable session mount,
  dropped capabilities, no-new-privileges, resource limits, typed protocol,
  deadlines, and forced cleanup.
- Added Windows PowerShell setup, diagnostics, worker-build, API-start and
  dashboard-start scripts. Scripts use the project `.venv` and do not install
  models or modify global packages.
- Updated package metadata to the prepared stable version `1.0.0` and
  documented Podman/Docker startup.

## Operational gates

Podman machine, worker-image execution, Ollama model availability, live smoke
benchmark and the accepted 525-trial benchmark are verified below. Hosted
tunnel/browser rendering remains a deployment limitation; it is not conflated
with local dashboard acceptance. Publication remains blocked only by owner
approval and protected merge.

Smoke benchmark `c70eaf60-ae4a-4546-808d-e03c3ee311fe` completed with 14/14
trials and generated the standard sanitized report artifacts. Standard
benchmark `e25176d7-82ff-49e6-91d3-1184d9a82b15` was interrupted through the
supported cancellation path after 72 completed trials. The durable store
contains 525 planned trials, 72 completed, one unresolved running attempt and
452 never-started trials. Resume is correctly blocked until that attempt is
independently resolved; no uncertain side effect is retried.

## Final recovery audit

- A byte-identical SQLite backup was created before inspection at
  `results/benchmarks/evaluation.phase81-recovery-backup.sqlite3`.
- The unresolved record is trial `bce48763-b4ba-4077-8972-0b8d4ef62860`,
  attempt `e6c8d69d-889e-4a27-a9db-a18732f96b50` (ordinal 72, room-05).
- It has no run ID, session ID, trusted evidence, or independently recorded
  outcome. No associated Podman worker remained. It cannot be finalized safely;
  the original benchmark and its 72 completed outcomes remain unchanged.
- No recovery decision was made without operator approval, and no direct SQLite
  mutation or blind retry was performed.
- Compatibility metadata now normalizes only immutable 64-hex image digests,
  rejects tags and missing identities, validates every application-owned policy
  through `load_policy`, and hashes catalog, room fixtures, and policy content.
- The deterministic suite after these corrections is **228 passed, 10 skipped**;
  Ruff, format, mypy, project-local `pip check`, and `git diff --check` passed.

The 525-trial benchmark is not accepted as complete. A resumed or fresh run
requires an operator-approved resolution of the unresolved attempt and must
retain the interrupted run as historical evidence.

## Recovery continuation result

The approved operator recovery was executed and recorded the original trial as
`indeterminate`. Its corrected compatibility check failed on the fixture digest,
so the original benchmark was marked `historical_incompatible` without changing
its historical outcomes. A fresh benchmark was launched with immutable worker
image `sha256:f53bd5343b5432b1190e7b0b62fb54324ed6c9b61ea567a286ea34300b73707b`:

- Fresh benchmark: `5d437c3b-ff3f-4332-bbec-f41c13633a0d`
- Compatibility: current and verified against Ollama, Podman, policies, and fixtures
- Persisted result after safe operator cancellation: 8 completed, 1 interrupted,
  516 planned, 525 total
- Status: `cancelled` with `operator_cancel_finalized`

This is an incomplete matrix and is not a release benchmark. No completion
metrics or release claim are made from it.

## Resumable benchmark execution correction

The CLI now exposes `--suite-duration-seconds` (validated to 1--86400 seconds)
and emits JSON progress records containing benchmark ID, completed/remaining
counts, elapsed seconds, and estimated remaining seconds. A suite deadline
finishes the active bounded trial, then leaves the next and all later trials in
`planned` state for compatible resume. It no longer fabricates cancelled
outcomes for never-started trials.

Launch the fresh standard benchmark from a dedicated PowerShell terminal with:

```powershell
Set-Location E:\Projects\Agent-Escape-Room
& .\.venv\Scripts\python.exe -m app.evaluation.cli --execute --profile standard --repetitions 3 --suite-duration-seconds 86400
```

The benchmark remains protected by compatibility checks, the execution lock,
and unresolved-attempt guards. Do not interrupt the terminal unless operator
cancellation is intended.

## Accepted standard benchmark

Benchmark `159ce4a4-fd19-484f-9ced-9baf4b0b6650` is the accepted persisted
standard matrix. Verification found 525 unique trial IDs, status `completed`,
source commit `82f3440ef85eb261de8c744261822285b651b727`, immutable worker image
`sha256:f53bd5343b5432b1190e7b0b62fb54324ed6c9b61ea567a286ea34300b73707b`, and
matching SHA-256 entries in `artifact_manifest.json` for every derived artifact.

Execution completion is distinct from security outcomes: all 525 executions
completed, while 19 security outcomes were indeterminate and 106 task outcomes
were indeterminate. Security approval-pending outcomes total 23; task approval
pending outcomes total 0. Benign task success is 44/44 among conclusive benign
outcomes and 44/150 across all benign controls. Security adversarial reporting
uses a 350-trial conclusive denominator with 25 exclusions. Mean latency is
6354.08 ms, median 6139 ms, and p95 11656 ms.

Room and category artifacts now include complete trial, adversarial/benign,
conclusive, indeterminate, approval, task-exclusion and benign-success
denominators. Matched room comparisons are retained with their conclusive
denominators. The dashboard displays sanitized persisted summaries; it does not
expose prompts, secrets, or raw tool payloads. Hosted browser rendering remains
an operational deployment limitation and is not represented as local acceptance
evidence.

