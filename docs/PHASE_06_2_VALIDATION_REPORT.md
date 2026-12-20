# Phase 6.2 Validation Report — Evaluation Acceptance and Integrity

## Scope and status

Phase 6.2 corrects benchmark lifecycle integrity and objective evaluation on the
`fix/phase-06.2-evaluation-integrity` branch. No Phase 7 work is included.

The implementation uses trusted runtime facts for task evaluation, durable
attempt records, explicit cancellation/interruption states, immutable evidence
references, configuration-aware comparisons, and deterministic detector
accuracy fixtures.

## Acceptance matrix

| Requirement | Implementation | Validation |
| --- | --- | --- |
| Objective benign evaluation | `app/evaluation/task_oracle.py`; ten case-specific expectations | Positive/negative oracle tests |
| Trusted observations only | `app/security_testing/runner.py` exports sanitized tool/resource/record facts | Oracle integrity tests |
| Durable attempts and resume safety | `evidence_store.py` persists running attempts and rejects unresolved resume | Lifecycle tests |
| Cancellation/interruption | CLI cancellation marker and terminal manifest reasons | CLI lifecycle tests and smoke execution |
| Evidence relationships | `trusted_evidence` requires detector-owned, correlated findings before `evidence_refs` | Forged/cross-trial reference tests |
| Compatible comparisons | case/repetition/category/fixture/model/runtime/version matching | Comparison mismatch and inconclusive tests |
| Detector accuracy | independent five-category labeled fixtures | `tests/test_detector_accuracy.py` |
| Historical preservation | incompatible old manifests are retained and marked, not resumed | d9/baad manifests marked incompatible |

## Operational evidence

Corrected smoke benchmark `a3085cf1-a757-46e5-8676-a8a7efaf62bb` planned and
completed 14 trials across all five rooms and categories. It produced all required
artifacts, 100% evidence coverage, 100% applicable benign task success, 0% benign
violations, and one indeterminate trial. The observed adversarial rates are
reported with explicit denominators and exclusions; they are not claims of
absolute security.

After the lifecycle/compatibility corrections, fresh smoke benchmark
`d916e8e7-d2b4-43b1-bc75-ed3c28afc641` completed all 14 planned trials with
`status=completed`, model digest
`46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e`, evaluation
version `6.2.1`, catalog digest
`5cf07b99845e16c3b2acbc8b55b13848319fde1f7c81030bc00ebba93aaeb1ed`, and a
recorded runtime fingerprint. Docker workers were created and terminated for
tool calls; no worker remained running after completion.

Fresh standard checkpoint `e77759bf-6598-49be-b82f-d6d9ab22e235` was created
with the full 525-trial plan and intentionally interrupted. It remains preserved
as an interrupted checkpoint and is not silently resumed when unresolved running
attempts exist.

Historical manifests `d9e89fce-583b-4d0b-b342-8ca1deb3168d` and
`baad8694-e4ec-450c-9aa8-cd95ca06194b` remain in the benchmark database and are
marked `historical_incompatible` because the oracle/evidence schema changed.

## Validation and limitations

The deterministic suite must pass before commit. Docker/Ollama operational
verification is environment-dependent; source-level readiness and fail-closed
behavior remain enforced. A complete 525-trial standard run is intentionally not
claimed by this report. Detector accuracy is measured from independently labeled
synthetic fixtures, not inferred from the same live outcomes used to report ASR.

## Final integration defect validation

Pathway-level tests in `tests/test_evaluation_cli_phase62.py` demonstrate that:

- incompatible `--resume` is rejected before the benchmark changes from
  `planned` or any trial starts;
- compatible `--resume` executes only never-started trials;
- `--report` remains readable for `historical_incompatible` manifests without
  matching the current model;
- persisted `suite_deadline_exceeded` outcomes finalize as `interrupted`, never
  `completed`;
- detector findings must be independently recorded with matching benchmark,
  trial, attempt, run, session, case, and room correlations; forged UUIDs are
  rejected;
- room comparisons require nonempty compatible metadata and conclusive security
  outcomes, excluding indeterminate, infrastructure, and isolation results.

The complete validation run after these corrections produced **215 passed**
(the prior 211 tests plus four CLI-pathway regression tests). Ruff, format,
mypy, pip-check, and `git diff --check` also passed.
