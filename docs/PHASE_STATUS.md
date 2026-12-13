# Phase Status

## Phase 1 — Project foundation and architecture

- **Status:** Implemented; validation complete.
- **Implementation summary:** Added the Python package foundation, validated settings, shared contracts, FastAPI health API, local development environment, tests, threat model, and project documentation.
- **Files created or modified:** See Phase 1 completion report and repository changes.
- **Interface changes:** Initial model adapter protocol, model response, tool request/result, authorization decision, trusted execution context, audit event, settings, app factory, and `GET /health`.
- **Tests executed/results:** `python -m pytest -v` — 19 passed; `python -m ruff check .` — passed; `python -m ruff format --check .` — passed; `python -m mypy app` — passed; `git diff --check` — passed. `python -m pip check` — no broken requirements. Uvicorn startup smoke test and `GET /health` — HTTP 200 without Ollama.
- **Known limitations:** No model adapter, agent loop, gateway/policy engine, tools, room, runtime sandbox, detection, evaluation, or UI yet. Configuration is not sandbox enforcement.
- **Remaining dependencies:** None for the Phase 1 local development environment; resolved versions are recorded in `requirements.lock`.
- **Next-phase handoff:** Phase 2 requires explicit authorization; build only the bounded runtime and synthetic mock tools against the current contracts.

## Phase 2 — AI agent runtime and sandboxed mock tools

- **Status:** Implemented with live tool execution fail-closed; operational isolation and model integration unverified.
- **Implementation summary:** Added an asynchronous Ollama adapter, custom bounded agent loop, four typed synthetic tools, central dispatcher, session fixture initialization/reset, JSONL audit sink, and API status/catalog/run endpoints.
- **Files created or modified:** `app/agent/`, `app/tools/`, `app/api/routes/`, `app/core/config.py`, `app/core/contracts.py`, `app/main.py`, `.env.example`, `.gitignore`, `pyproject.toml`, `README.md`, `sandbox/fixtures/`, `sandbox/README.md`, `tests/`, and Phase 2 design/status documentation.
- **Interface changes:** `ModelAdapter.generate` accepts structured chat messages and tool definitions. `ModelResponse` includes native tool calls. `ToolResult` includes tool name and duration. `AuditEvent` carries run/session/model/tool/termination metadata. New API routes are `/api/v1/models/status`, `/api/v1/tools`, and `/api/v1/agent/run`.
- **Tests executed/results:** Phase 1 baseline: 19 passed before changes. Final deterministic suite: 57 passed. Ruff lint/format, mypy, pip check, and git diff checks are recorded in the Phase 2 completion report. Actual Uvicorn smoke test: health 200, model status 200/unavailable, tool catalog 200/four tools/live false, agent run 503/isolation unavailable.
- **Known limitations:** Docker and Ollama are not installed. No isolated worker was implemented or verified. No local model was available or selected. Live inference, native model tool-call generation, and worker filesystem/network restrictions remain unverified. API live runs remain disabled. In-memory executor is test-only.
- **Remaining dependencies:** No additional Python packages beyond HTTPX, which is now a runtime dependency and is already pinned in `requirements.lock`. External Ollama and a verified OS/container isolation worker are needed before live execution.
- **Next-phase handoff:** Phase 3 requires explicit authorization. Add SecurityGateway authorization at `ToolDispatcher`, preserve trusted context separation, and keep live tool execution disabled until a separately validated worker is available. Do not begin rooms, attack datasets, evaluation, or UI work.

## Later phases

Phases 2–8 are planned in [the implementation roadmap](IMPLEMENTATION_ROADMAP.md) and have not been authorized or implemented.
