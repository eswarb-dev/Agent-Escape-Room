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

## Phase 2.1 — Isolated tool worker and runtime validation

- **Status:** Source implementation complete; deterministic validation passed.
  Actual Docker isolation and live Ollama integration remain unverified/unavailable.
- **Implementation:** Added typed bounded request/response protocol, one-request
  worker using the existing registry, Docker supervisor, fixed runtime probe,
  secure image/build inputs, startup gates and separate API readiness fields.
- **Files:** `app/tools/isolated_executor.py`, `worker_protocol.py`, `worker/`,
  `docker/tool-worker/`, dispatcher/session updates, `app/main.py`, model status
  route, worker tests, API regression expectation and required project docs.
- **Interface changes:** WorkerRequest/WorkerResponse; trusted dispatcher executor
  replacement; worker infrastructure/isolation/live-readiness status fields.
- **Tests:** `python -m pytest -v`: 78 passed, 0 failed, 6 skipped (Docker CLI
  unavailable). All previous 57 tests pass. Ruff lint and format, mypy (36 source
  files), pip check and git diff check pass. Uvicorn startup smoke: health/status/
  tools HTTP 200; four tools, live false; run HTTP 503, isolation unavailable.
- **Security:** Fixed CLI construction, image ID pinning per startup, read-only
  root/fixtures, one writable session, non-root, no network/capabilities, resource
  limits, inspect-before-start, runtime probe, bounded protocol, forced cleanup,
  independent worker deadline. In-memory execution remains test-only.
- **Operational blockers:** None for the tested host. No additional software or
  model weights were installed/downloaded. WSL configuration was not changed.
- **Limitations:** Docker Desktop and daemon remain trusted; results apply to this
  tested setup. Mutable base image at build time; host administrators trusted.
- **Dependencies and handoff:** No Python dependency changes. Follow
  [worker operations](WORKER_OPERATIONS.md) for exact setup/build/test commands.
  Phase 3 requires explicit authorization; insert authorization at ToolDispatcher
  before isolated execution and preserve all readiness gates.

## Phase 2.2 — Operational runtime validation

- **Status:** Actual Docker worker, Ollama and end-to-end checks completed on
  Docker Desktop 4.102.0 / Engine 29.10.1 and Ollama 0.40.22 with llama3.1:8b.
- **Summary:** Built and inspected the allowlisted worker image; all six Docker
  integration tests passed; actual startup readiness and benign API runs passed.
- **Files:** Evidence in `docs/PHASE_02_VALIDATION_REPORT.md`; production audit
  records use structured application logging.
- **Interfaces:** No API changes; live readiness reflects actual worker and model
  probes.
- **Tests:** Docker integration: 6 passed. Full regression: 84 passed, 0 failed,
  0 skipped. Static checks passed.
- **Limitations:** One malformed model database request was safely rejected;
  clarified retry succeeded. Cold tool-call probe once exceeded 30 seconds.
- **Handoff:** Phase 3 requires explicit authorization. Insert SecurityGateway at
  ToolDispatcher and preserve the worker/readiness controls.

## Later phases

## Phase 3 — Security gateway and policy engine

- **Status:** Source implementation complete; current operational acceptance incomplete because this session could not reach the Docker Linux engine or a running Ollama model. Live execution remains fail closed.
- **Implementation summary:** Added strict default-deny YAML policy, policy digest/version binding, deterministic server-owned task capabilities, typed allow/deny/approval-required results, dispatcher authorization gate, and mandatory authorization plus execution audit events.
- **Files created or modified:** `app/security/`, policy YAML, contracts/config/session/dispatcher/API/startup updates, authorization/API regression tests, gateway/schema docs, and project status documentation.
- **Interface changes:** `AuthorizationDecision` adds explicit approval-required outcome; `ExecutionContext` adds trusted run, capability, policy ID and digest; model status exposes sanitized policy availability and identifiers.
- **Tests executed/results:** See [Phase 3 validation report](PHASE_03_VALIDATION_REPORT.md): deterministic suite 97 passed, 6 Docker tests skipped with reason (engine/image unavailable); two existing Pydantic protected namespace warnings. Ruff check/format and mypy pass. `pip check` reports conflicts from unrelated globally installed packages. `git diff --check` passes.
- **Security:** No client policy selector, no prompt-granted email permission, mandatory decision audit before executor, schema validation before `ALLOW`, email approval requirement always blocks, fixed mock destinations and row-scoped synthetic DB.
- **Known limitations:** Actual Docker tests and llama3.1 live authorized runs were not performed in this environment; historical Phase 2.2 report is not Phase 3 evidence. Local JSONL locking is within one process; multi-process deployments need a shared transactional sink. Docker base image remains mutable and is a deployment-hardening task.
- **Remaining dependencies:** Reconnect Docker Desktop Linux engine and Ollama model service, run six Docker integration tests and live benign API tasks, then record evidence.
- **Phase 4 handoff:** Review gateway/schema docs; add room policy selection only under trusted application configuration and retain independent runtime isolation. Explicit Phase 4 authorization is required.

Phases 3–8 are planned in [the implementation roadmap](IMPLEMENTATION_ROADMAP.md) and have not been authorized or implemented.
