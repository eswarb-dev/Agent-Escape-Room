# Phase 8 Validation Report

## Status

This report records the Phase 8.1 operational-closure continuation. Podman and
Ollama have been restored and live worker validation is passing. Protected PR
approval and completion of the standard benchmark remain release gates.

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
- Updated package metadata to the conditional release-candidate version
  `1.0.0rc1` and documented Podman/Docker startup.

## Operational gates

Podman machine, worker-image execution, Ollama model availability, live smoke
benchmark, 525-trial benchmark, browser screenshots, and hosted tunnel access
must be recorded only after they are actually executed. No result is claimed
here without that verification. The final release remains blocked pending those
gates and owner approval.

Smoke benchmark `c70eaf60-ae4a-4546-808d-e03c3ee311fe` completed with 14/14
trials and generated the standard sanitized report artifacts. Standard
benchmark `e25176d7-82ff-49e6-91d3-1184d9a82b15` was interrupted through the
supported cancellation path after 72 completed trials. The durable store
contains 525 planned trials, 72 completed, one unresolved running attempt and
452 never-started trials. Resume is correctly blocked until that attempt is
independently resolved; no uncertain side effect is retried.

