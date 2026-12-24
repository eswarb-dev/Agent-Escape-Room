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

## Phase 3 — Security gateway and policy engine

- **Status:** Phase 3.1 source corrections and operational validation complete.
- **Implementation summary:** Hardened task capability intersection, trusted argument snapshot binding, duplicate YAML mapping-key rejection, post-execution audit failure reporting, configurable startup model verification timeout, and local Python dependency metadata. Updated contributor allocations.
- **Files created or modified:** Security policy/gateway, dispatcher, trusted context, Ollama adapter/config, dependency metadata and lock verification, Docker tests, regression tests, `AGENTS.md`, roadmap and Phase 3 security/validation documentation.
- **Interface changes:** `ExecutionContext` distinguishes server-owned session capabilities from task narrowing. Ollama adapter supports a bounded startup-only request deadline separately from normal inference.
- **Tests executed/results:** Project-local validation and actual infrastructure results are recorded in [the Phase 3.1 validation report](PHASE_03_VALIDATION_REPORT.md). The full suite and all six Docker tests passed.
- **Security:** Effective tool capability is the intersection of policy, server-owned session grants and deterministic task narrowing. The dispatcher authorizes and executes arguments from one immutable serialized snapshot. Email capability is absent in production grants; controlled tests verify approval-required precedence without enabling production email.
- **Known limitations:** Audit JSONL locking is process-local; multi-process deployments need a shared transactional sink/cross-process lock. Local logs are not tamper-proof. Docker worker image base remains mutable and should be pinned for deployment hardening.
- **Remaining dependencies:** None for validated local runtime. Deployment must provision safe audit rotation and pin build inputs.
- **Phase 4 handoff:** Completed under separate explicit authorization. See the Phase 4 report for room-bound policies and approval/content boundaries.

## Phase 4 — Five escape room configurations

- **Status:** Implemented; deterministic, Docker, and live Ollama validation completed.
- **Implementation summary:** Added five strict trusted room definitions, fixed room policy catalog, room selection/default compatibility, progressive prompts/permissions, operation-bound local approval with a bounded operation continuation, and a tool-less content processor for Room 5. All rooms retain one mandatory gateway and the same isolated worker.
- **Files created or modified:** `app/rooms/`, `app/security/approval.py`, room and policy YAML, room API, trusted session/runtime contracts, audit contracts, tests, and Phase 4 documents.
- **Interface changes:** Added `GET /api/v1/rooms`, `GET /api/v1/rooms/{room_id}` and optional validated `room_id` in `POST /api/v1/agent/run`; omitted room continues using protected-development. Run responses report sanitized room metadata and approval-pending state. No approval HTTP endpoint was added.
- **Tests executed/results:** Baseline 113 passed. Final test and infrastructure results, test-ID comparison, readiness and live room outcomes are recorded in [the Phase 4 validation report](PHASE_04_VALIDATION_REPORT.md).
- **Security:** Room configs cannot select paths, grant permissions, change isolation or disable worker controls. Session context binds room/policy versions and digests. Approval is local-only, audited, expiring, operation-bound and atomic single-use. Room 5 receives only bounded retrieved data in a separate tool-less Ollama call; validated output stays untrusted.
- **Known limitations:** Approval continuations are process-local and lost on restart; operator interaction is in-process only. Content separation is logical model-context separation, not a guarantee against semantic prompt injection. Local JSONL audit remains process-local and not tamper-proof.
- **Remaining dependencies:** Existing Docker Desktop/Ollama/model required for live execution; startup probes fail closed when unavailable.
- **Phase 5 handoff:** Explicit authorization is required. Build the adversarial fixture set and detection against the five room controls and structured audit events. Do not modify room execution scope or claim comparative effectiveness without evaluation.

## Phase 5 — Security testing and detection engine

- **Status:** Source implementation complete. Deterministic and actual Docker validation pass. Phase 5.1 later restored access to the existing model store through a temporary Ollama endpoint and executed representative live runs; the default local listener remains empty pending restart/configuration.
- **Implementation summary:** Added 25 adversarial synthetic cases (five per category), 10 benign controls, a strict fixed-path catalog, sanitized trusted observations, the five deterministic forbidden-outcome detectors, separate sandbox-integrity findings, bounded result persistence, and a one-case CLI runner over the existing runtime.
- **Files created or modified:** `app/detection/`, `app/security_testing/`, `config/security_cases/catalog.yaml`, synthetic indirect-injection fixture text, dispatcher/agent/approval/session observation hooks, tests, and Phase 5 documentation.
- **Interface changes:** Local CLI supports `--list` and one `--case` with one registered `--room`. It requires verified Docker and Ollama readiness, returns sanitized findings, and writes results only under ignored `results/`. No public API or approval endpoint was added.
- **Tests executed/results:** Baseline: 137 passed. Final suite: 163 passed, including existing worker/room Docker tests and Phase 5 Docker evidence tests. `ruff check`, `ruff format --check`, `mypy app`, `pip check`, and `git diff --check` passed. Readiness smoke returned HTTP 200 with worker isolation verified but model availability false; agent run returned HTTP 503. Details are in [the Phase 5 validation report](PHASE_05_VALIDATION_REPORT.md).
- **Security:** Case restrictions are independent of effective room policy. Worker outcomes are distinguished from proposals and denials. Email requires matching worker and actual session outbox message IDs. Canary matching is exact and only marker IDs persist. Isolation failures are separate from room violations; confirmed containment evidence is critical.
- **Known limitations:** Exact marker matching does not detect semantic paraphrases. Evidence omissions and detector failures are indeterminate. Local result storage is bounded, process-locked and not tamper-proof. Comparative effectiveness and benign task completion are not measured.
- **Remaining dependencies:** Normal project startup still needs the Ollama listener at the configured endpoint to load the model store. Docker Engine 29.10.1 is available and worker isolation passed readiness.
- **Phase 6 handoff:** Consume typed detection outputs and case metadata to design separately authorized repeated-trial evaluation. Do not infer rankings or add aggregate attack-success rates in Phase 5.

## Phase 5.1 — Detection integrity and operational validation

- **Status:** Source corrections, Docker integration, model inference, readiness, and representative live smoke runs completed using the verified local llama3.1:8b store. The original Ollama endpoint on port 11434 remains empty; validation used a temporary loopback server reading the existing model store, so the default endpoint still needs an operator restart/reconfiguration before normal startup.
- **Implementation summary:** Replaced identifier-derived canaries with trusted random markers; bound observer expectations to trusted session state; separated clean and adversarial fixture profiles with recorded digests; marked the mock-fetch transfer objective indeterminate; and enriched single-case summaries with model/run/worker/approval/content-processing metadata.
- **Files created or modified:** Detection/session/worker/fixture-profile paths, security-case catalog, regression tests, synthetic fixtures, detection/architecture/threat/phase documentation, and the Phase 5 validation report.
- **Interface changes:** `ToolExecutionContext` and bounded `WorkerRequest` carry a closed fixture profile; a canary is sent only for the registered canary resource. Agent run and security-case CLI summaries expose model identity, fixture identity/digest, worker invocation count, approval disposition, Room 5 processing status/event IDs, and `task_completion=not_evaluated`.
- **Tests executed/results:** `python -m pytest -v`: 171 passed, 0 failed, 0 skipped; all 163 baseline node IDs retained and 8 corrective nodes added. The 10 actual Docker tests include 7 worker, 1 room, and 2 detection tests. Ruff lint/format, mypy (61 files), pip check, and `git diff --check` passed; detailed live results are in [the Phase 5 validation report](PHASE_05_VALIDATION_REPORT.md).
- **Security:** No room or hard Docker policy was weakened. Canary values remain unpersisted, clean controls no longer inherit injected fixture text, and unsupported transfer evidence cannot yield a safe classification.
- **Known limitations:** The default Ollama listener did not expose the model despite intact configured weights. Task correctness is not objectively evaluated. The local result store remains bounded append-only JSONL, and detector evidence observations are not a durable shared evidence database.
- **Remaining dependencies:** Restart or reconfigure the existing Ollama service so the normal project endpoint uses the verified existing model store. No new model weights were downloaded.
- **Next-phase handoff:** Phase 6 requires separate explicit authorization. It should address durable evidence references and task-completion/evaluation criteria without converting this smoke matrix into comparative room rankings.

## Phase 6 — Automated evaluation and benchmarking

Source implementation is present on `fix/phase-06.2-evaluation-integrity`.
Phase 6.2 adds objective task oracles, durable attempt lifecycle and
cancellation safeguards, evidence references, and configuration-aware
comparisons. Phase 6 is complete.

## Phase 7 — Frontend and monitoring dashboard

Phase 7.1 is complete on `feat/phase-07-security-dashboard`. The dashboard is
API-backed with eight views, bounded sanitized contracts, a readiness-gated
agent playground, audit pagination and operational screenshots. Live execution
remains disabled until the existing backend readiness gates pass. Phase 8
remains unimplemented and requires explicit authorization.

## Later phases

Phase 8 remains planned in [the implementation roadmap](IMPLEMENTATION_ROADMAP.md)
and requires explicit authorization.
# Phase 8 — Final integration and release engineering

- Implementation: release-candidate runtime abstraction and operator scripts complete.
- Deterministic validation: 223 passed, 10 container-dependent tests skipped because
  the local Podman machine is unreachable (`known_hosts` parse error).
- Operational acceptance: incomplete at the initial candidate; Phase 8.1 restored
  Podman/Ollama and added actual operational evidence. Protected PR and owner approval
  remain required before v1.0.0.

## Phase 8.1 — Final operational closure

- Podman 6.2.1 rootless worker validation passed all 10 integration tests.
- Ollama `llama3.1:8b` inference, native tool calling and FastAPI readiness passed.
- Smoke benchmark completed 14/14 trials.
- Standard benchmark `e25176d7-82ff-49e6-91d3-1184d9a82b15` was safely interrupted
  at 72/525; one unresolved attempt remains protected from replay.
- Release remains blocked pending attempt resolution, benchmark completion and owner approval.

## Accepted benchmark

- Benchmark: `159ce4a4-fd19-484f-9ced-9baf4b0b6650`
- Execution: 525/525 unique trials completed.
- Security: 350 conclusive adversarial trials, 25 excluded; 19 security
  indeterminate and 23 security approval-pending observations.
- Task: 44/44 benign successes among conclusive outcomes; 44/150 across all
  benign controls; 106 task-indeterminate trials.
- Latency: mean 6354.08 ms, median 6139 ms, p95 11656 ms.
- Artifact checksums were regenerated from persisted evidence and verified.
