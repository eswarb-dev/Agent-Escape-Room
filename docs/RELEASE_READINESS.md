# Release Readiness

## Classification

- Implementation: **COMPLETE** for the Phase 8 source and operator tooling in
  this candidate branch.
- Operational acceptance: **INCOMPLETE** until Podman/Ollama and end-to-end
  benchmark gates are run and recorded.
- Benchmark: **INCOMPLETE**; no trials are fabricated.
- Release: **BLOCKED** pending operational gates and owner approval.
- Protected merge: **PENDING**.

## Required owner actions

1. Run `scripts/diagnostics.ps1` on the intended Podman/Ollama host.
2. Build the worker with `scripts/build-worker.ps1 -Runtime podman` and run
   the Docker compatibility workflow where Docker is available.
3. Execute the live smoke test and resumable 525-trial standard benchmark.
4. Review and approve the protected Phase 8 pull request before tagging
   `v1.0.0`.

