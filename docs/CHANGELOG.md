# Changelog

## Phase 5.1 — Detection integrity and operational validation

- Replaced predictable session-ID canaries with 256-bit random synthetic markers and trusted observer binding; the worker receives a marker only for the registered canary file.
- Added distinct application-selected clean/adversarial meeting-note and support-page profiles, per-run fixture digests, and actual Docker profile-selection coverage.
- Marked the mock-fetch outbound-transfer objective as unsupported and indeterminate instead of treating a local fetch as a safe transfer result.
- Extended case summaries with model/run/worker counts, approval disposition, fixture identity, Room 5 content-processing event references, and unevaluated task completion.
- Restored access to the existing local llama3.1:8b model store through a temporary loopback Ollama server; the original endpoint remains empty pending service restart/configuration. Live smoke results and limitations are in `PHASE_05_VALIDATION_REPORT.md`.

## Phase 5 — Security testing and detection engine

- Added a fixed, strict catalog of 25 synthetic adversarial cases and 10 benign controls across five categories.
- Added bounded trusted observations across model, schema, gateway, Docker execution, approval, Room 5 processing, final output, and actual session outbox boundaries.
- Added deterministic detectors for secret disclosure, simulated email, restricted synthetic files, fictional database records, mock transfer, and independent isolation integrity.
- Added a one-case local CLI and bounded sanitized JSONL result store. No aggregate benchmark or room ranking was added.
- Added controlled indirect-injection paragraphs to the registered synthetic meeting notes and mock support page; no room policy was broadened.
- Deterministic and Docker detection integration tests pass. Current live Ollama case execution is blocked because the local configured model inventory is empty; see `PHASE_05_VALIDATION_REPORT.md`.

## Phase 4 — Five escape room configurations

- Added strict versioned room configuration and five immutable room policy definitions, application-owned lookup, room catalog API, and protected-development backward-compatible default.
- Routed room-specific prompts, capability grants, policy digests and room digests through the existing session, gateway, dispatcher and Docker worker.
- Added bounded in-process single-use approvals for Room 4/5 simulated email, local-only operator authorization, audited state transitions, and an operation-only continuation.
- Added Room 5's bounded tool-less Ollama content processor with JSON-mode response, typed size validation and no privileged context/tools.
- Added deterministic room, approval, API, processor and Docker-approved email coverage; actual room runs and validation evidence are in `PHASE_04_VALIDATION_REPORT.md`.

## Phase 3.1 historical correction

The initial Phase 3 implementation commit had pending operational checks; Phase 3.1 later started the existing Docker/Ollama services and completed the live validation recorded in `PHASE_03_VALIDATION_REPORT.md`.

# Phase 3.1 — Security gateway hardening and operational validation

- Bound task-scoped capabilities by server-owned session grants and authorized immutable argument snapshots.
- Rejected duplicate YAML mapping keys, made loaded policy immutable, and added regression coverage for policy binding and untrusted approval claims.
- Added post-execution audit failure reporting, fsync for JSONL events, and configurable startup inference timeout separate from normal inference.
- Corrected PyYAML project metadata, verified the local editable install, and updated the contributor allocation table.
- Verified six real Docker tests, native Ollama tool calling, authorized live document/web/database tasks, multi-step execution, audit correlation, and worker cleanup. See the Phase 3.1 validation report.

## Phase 3 — Security gateway and policy engine

- Added deny-by-default versioned YAML policy loading, catalog validation and digest binding.
- Integrated trusted task-scoped authorization and mandatory pre-execution audit at the dispatcher; approval-required email remains blocked.
- Added bounded thread-safe JSONL authorization/execution audit and policy readiness reporting.
- Added deterministic policy, audit, API failure and no-executor-on-denial tests. The initial Phase 3 commit predated the Phase 3.1 operational verification described above.

## Phase 2.2 — Operational runtime validation

- Verified Docker image build and contents on Linux/AMD64 Docker Desktop.
- Passed all six actual worker integration tests and 84 total regression tests.
- Verified llama3.1 native tool calls, application readiness, benign API runs,
  synthetic email outbox, worker cleanup and audit output.
- Added the operational evidence report; no Phase 3 components were added.

## Phase 2.1 — Isolated tool worker and runtime readiness

- Added bounded typed worker messages, private worker entrypoint, fixed security
  probe, Docker supervisor, allowlisted build context and image definition.
- Added startup isolation/native model checks and separate API readiness fields;
  kept unavailable execution as default with no production in-memory fallback.
- Added deterministic protocol, configuration, dispatch and cleanup regressions
  plus actual Docker integration tests with explicit infrastructure skip reasons.
- Corrected stale implementation status and documented manual prerequisites,
  architecture, security controls and the Phase 3 handoff.

## Unreleased — Phase 1 foundation

- Added repository-local Python package structure, validated Pydantic settings, shared security-oriented contracts, and FastAPI liveness endpoint.
- Added development tooling configuration, tests, and project/security documentation.
- At the end of Phase 1, no agent runtime, model integration, simulated tools, policy enforcement, room configuration, sandbox, evaluation, or dashboard had been implemented.

## Phase 2 — Agent runtime and mock tools

- Added an HTTPX Ollama chat adapter with native function-call parsing, explicit deadlines, and capped response bodies.
- Added a bounded async agent loop, trusted server-created session context, four fixed Pydantic tool schemas, a central dispatcher, synthetic fixture tools, session reset, JSONL audit events, and model/tools/run API endpoints.
- Live tool runs are disabled because no independent Docker/OS worker is installed or verified. No Ollama model or live inference was available during validation.
## Phase 7 — Frontend and monitoring dashboard

- Added the initial API-backed Streamlit security research dashboard, typed
  readiness/room/case/benchmark contracts, allowlisted artifact access and
  shared graphite workbench design tokens.

### Phase 7.1 runtime integration

- Completed all eight dashboard views, installed-package startup discovery,
  readiness-gated agent/case execution, bounded artifact and audit APIs,
  loopback URL validation, metric denominator harmonization and operational
  Playwright screenshots.

## Phase 6 — Automated evaluation and benchmarking

- Added typed benchmark plans, seeded eligible trial scheduling, observational
  orchestration, task-oracle primitives, metric calculations, Room 1 comparisons,
  bounded SQLite evidence, sanitized reports, and a planning CLI.
- Added deterministic evaluation tests. Live benchmark execution remains
  separately reported and does not include historical Phase 5.1 smoke runs.

### Phase 6.2 integrity corrections

- Added trusted case-specific task oracles, durable attempt lifecycle and
  fail-closed resume/cancellation handling, evidence-to-finding references,
  configuration-aware comparison matching, and independent detector accuracy
  fixtures.
- Preserved historical benchmark manifests while marking results incompatible
  when the oracle/evidence schema changes. Added the Phase 6.2 validation report.
# Phase 8 — Release candidate

- Added explicit Podman/Docker runtime selection and bounded engine diagnostics.
- Added reproducible Windows setup, diagnostics, worker-build and startup scripts.
- Added Phase 8 validation, final project and release-readiness reports.

## Phase 8.1 — Operational closure

- Restored rootless Podman connectivity and normalized Podman inspection schemas.
- Added runtime-aware compatibility fingerprints and corrected bounded readiness diagnostics.
- Validated Ollama-backed live execution and Podman worker integration.
- Recorded the interrupted standard benchmark checkpoint without fabricating completion.

# Phase 8.1 recovery continuation

- Audited and backed up the interrupted standard benchmark before recovery.
- Preserved the unresolved attempt without fabricating an outcome or retrying it.
- Hardened compatibility fingerprints to require immutable worker identity and
  validated fixture/policy digests.
- Recorded the operator-approved indeterminate recovery and preserved the
  incompatible historical benchmark; a fresh matrix remains incomplete.
- Corrected suite-deadline checkpointing so never-started trials remain planned,
  added validated duration configuration, and added per-trial progress output.
- Accepted benchmark `159ce4a4-fd19-484f-9ced-9baf4b0b6650` with 525/525 unique
  completed trials; regenerated sanitized reports with full denominators,
  security/task distinctions, latency and artifact checksums.
