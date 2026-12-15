# Changelog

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
- Added deterministic policy, audit, API failure and no-executor-on-denial tests. Current live Docker/Ollama checks remain pending because services were not reachable in this resumed session.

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
