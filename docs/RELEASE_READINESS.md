# Release Readiness

## Classification

- Implementation: **COMPLETE** for the Phase 8 source and operator tooling in
  this candidate branch.
- Operational acceptance: **IN PROGRESS**; Podman/Ollama and live worker gates
  pass, while the standard benchmark and owner approval remain outstanding.
- Benchmark: **INTERRUPTED**; 72/525 completed, with one unresolved attempt
  protected from blind replay.
- Recovery audit: **INCONCLUSIVE**; the unresolved attempt has no trustworthy
  runtime evidence and remains operator-gated.
- Fresh standard matrix: **INCOMPLETE**; 8/525 completed before safe
  cancellation, with one interrupted trial and 516 never-started trials.
- Release: **BLOCKED** pending operational gates and owner approval.
- Protected merge: **PENDING**.

## Required owner actions

1. Independently resolve the one unresolved attempt, then use
   `python -m app.evaluation.cli --resume e25176d7-82ff-49e6-91d3-1184d9a82b15`;
   resume remains blocked until that safety condition is met.
2. Run the Docker compatibility workflow where Docker is available.
3. Review and approve the protected Phase 8 pull request before tagging
   `v1.0.0`.

The recovery backup and compatibility corrections are recorded in the Phase 8
validation report. No release tag may be created from the interrupted matrix.

The corrected CLI supports a bounded 24-hour suite window and resumable
checkpoints; the full benchmark must still be executed and independently
reviewed before release acceptance.

