# Changelog

## Unreleased — Phase 1 foundation

- Added repository-local Python package structure, validated Pydantic settings, shared security-oriented contracts, and FastAPI liveness endpoint.
- Added development tooling configuration, tests, and project/security documentation.
- At the end of Phase 1, no agent runtime, model integration, simulated tools, policy enforcement, room configuration, sandbox, evaluation, or dashboard had been implemented.

## Phase 2 — Agent runtime and mock tools

- Added an HTTPX Ollama chat adapter with native function-call parsing, explicit deadlines, and capped response bodies.
- Added a bounded async agent loop, trusted server-created session context, four fixed Pydantic tool schemas, a central dispatcher, synthetic fixture tools, session reset, JSONL audit events, and model/tools/run API endpoints.
- Live tool runs are disabled because no independent Docker/OS worker is installed or verified. No Ollama model or live inference was available during validation.
