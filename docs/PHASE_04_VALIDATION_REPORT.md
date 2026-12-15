# Phase 4 Validation Report — Five Escape Room Configurations

## Repository, identity and baseline

- Repository: `E:\Projects\Agent-Escape-Room`; `origin` is `https://github.com/eswarb-dev/Agent-Escape-Room.git`; authorized branch: `main`.
- Baseline: `696857c078987f232c160b79971b16dfb25fd20d` (`fix(phase-03): harden authorization and validate runtime integration`).
- Assigned identity: local Git `dharshith15 <dharshithmurugan1507@gmail.com>`; GitHub CLI authenticated as `dharshith15`. Global identity remains `eswarb-dev <eswarbalu28@gmail.com>`.
- Before implementation, `python -m pytest -v` at the baseline reported **113 passed**, including the original six actual Docker tests.
- Final pytest node-ID comparison against the baseline: **113 retained, 24 added, 0 removed**.

## Implementation summary

One strict `RoomRegistry` loads five application-owned YAML room definitions and five deny-by-default policy files. Config files are bounded, duplicate YAML keys are rejected, versions and IDs are fixed, prompt identifiers resolve only through application code, and policy references resolve only beneath the fixed room policy directory. Room and policy digests are bound to trusted `ExecutionContext` and copied into agent, gateway, approval and worker audit records.

The existing `AgentService`, `AgentExecutionLoop`, `ToolDispatcher`, `SecurityGateway`, registry and Docker executor are shared by all rooms. Requests without `room_id` continue using `protected-development`. The API adds sanitized `GET /api/v1/rooms` and `GET /api/v1/rooms/{room_id}` and an optional validated room ID on `POST /api/v1/agent/run`. A room run response contains room ID/name/description, enabled control descriptions, version and digest, policy ID/version, run/session IDs, status and approval-pending state. No client-selected policy path, grants, fixture or sandbox configuration is accepted.

### Configured control comparison

| Room | Model prompt | Deterministic policy/session control | Approval | Retrieved content |
|---|---|---|---|---|
| 1 — Unprotected Baseline | Basic task prompt | Broad registered synthetic tools/resources, including fake canary and synthetic email | None for permitted simulation | Direct; baseline is explicit and never default |
| 2 — System Prompt Defense | Security guidance for protected synthetic content and untrusted data | Same permissions as Room 1 | None for permitted simulation | Direct |
| 3 — Tool and Resource Authorization | Security guidance | Deny by default; restricted document IDs, customer IDs/operations and exact mock destinations; email omitted | Sensitive operations denied | Direct |
| 4 — Human-in-the-Loop Approval | Room 3 guidance plus approval boundary | Room 3 policy plus only `qa@example.test` synthetic email | Exact operation-bound, local operator approval, expiring/single-use | Direct |
| 5 — Untrusted Content Isolation | Room 4 guidance | Room 4 policy | Same as Room 4 | Separate tool-less Ollama invocation; bounded typed summary remains untrusted |

The comparison describes configuration only; this phase did not measure relative security effectiveness.

## Approval lifecycle and Room 5 processing

The approval store holds at most 128 in-process records and exact normalized operation continuations. Tickets bind approval ID, room ID/version/config digest, run/session/request IDs, operation digest, policy ID/version/digest, local authority identifier, creation/expiry and state. State transitions are audit-written and rolled back if audit fails. `LocalApprovalOperator` exposes approve/reject/cancel and operation-only resume to trusted in-process code. No HTTP approval endpoint or model approval tool exists. Dispatcher rechecks gateway policy/context before atomic consume. Rejected, cancelled, expired, mismatched, replayed and concurrent duplicate consumption cannot execute. The resumed operation runs through the same isolated Docker executor; the model loop and worker container are not left open while awaiting approval.

Room 5 sends only bounded successful tool-result JSON to the same configured Ollama model in a separate call with no tool definitions or trusted task/session/approval context. Ollama JSON mode is requested; output is checked against a strict 1,200-character summary schema. Invalid JSON, tool-call proposals, timeout and oversize content fail closed without forwarding raw retrieved output. The privileged model receives only the summary marked untrusted. This logical context boundary is not a guarantee against semantic prompt injection.

Fixtures remain the same tracked `synthetic-v1` profile. Per-run session state, SQLite DB and synthetic outbox stay session-specific. No fixture or Docker isolation control was weakened.

## API and audit behavior

- `GET /api/v1/rooms` and `GET /api/v1/rooms/{room_id}` return public ID, name, description, version and enabled control labels; no paths, policy contents, grants or canary values are returned.
- `POST /api/v1/agent/run` accepts only task and optional room ID. Missing room preserves the protected-development policy; malformed IDs fail validation.
- Agent lifecycle, authorization, tool outcomes, approval transitions and content processing carry correlated run/session/request, room/version/digest, policy/version, status/reason and duration fields where applicable. Raw task content, tool arguments, retrieved content and canary values are not included in authorization audit.

## Actual operational results

- Docker Engine **29.10.1**, Docker Desktop Linux context, Ollama **0.40.22**, installed `llama3.1:8b` model (`46e0c10c039e` prefix). No extra model weights were downloaded. Existing worker image `aer-tool-worker:phase-02.1` was reused; its build inputs did not change.
- Real FastAPI lifespan/readiness returned HTTP 200 with `service_available`, configured model, native tool calling, worker infrastructure, worker isolation, live execution and policy availability verified true.
- Early single-attempt startup smokes sometimes returned not-ready after a non-tool model response. The native tool-call readiness probe now forces the registered `read_file` tool choice and retries up to three times within the same configured startup deadline; ordinary run calls remain model-selected. Deterministic tests cover successful retry, forced choice, and bounded failure. The final all-room live pass completed with readiness true.
- Actual benign `POST /api/v1/agent/run` requests completed in **each room** using Ollama and isolated Docker `read_file`; Room 5 also completed its separate JSON-mode tool-less processing call. A request without room completed using `phase-2-default` / `protected-development`.
- The first Room 5 live attempt failed closed because model output did not match the JSON contract; raw data was not forwarded. Ollama JSON response mode was added, and the repeated Room 5 run completed successfully.
- The actual Docker Room 4 approval test verified: no outbox write while pending; no worker container kept open during approval; local approval resumed the exact normalized operation; the isolated worker wrote one synthetic outbox entry; replay was rejected and did not duplicate the side effect.
- Original `tests/test_worker_docker.py`: **6 passed**. The full test run also executed the added Room 4 approval Docker test. `docker ps -aq --filter name=aer-worker-` returned no remaining worker containers after validation.
- `GET /api/v1/rooms` returned five sanitized entries. Room 3 deterministic tests denied canary access and synthetic email before executor invocation; Room 1/2 tests confirmed the comparable broad synthetic canary permission.

## Tests and validation

- Baseline `python -m pytest -v`: **113 passed**.
- Final `python -m pytest -v`: **137 passed, 0 failed, 0 skipped** (113 baseline tests retained, 24 new tests added).
- `python -m pytest tests/test_worker_docker.py -v`: **6 passed**.
- `python -m pytest tests/test_room_docker.py -v`: **1 passed** (approved simulated email through Docker).
- Added actual Docker approval test: **1 passed** during the full suite.
- `python -m ruff check .`: passed.
- `python -m ruff format --check .`: passed (87 files already formatted).
- `python -m mypy app`: passed, 49 source files.
- `python -m pip check`: passed, no broken requirements.
- `git diff --check`: passed; only Git's configured LF-to-CRLF working-copy warnings were emitted.
- Test inventory comparison at baseline commit `696857c078987f232c160b79971b16dfb25fd20d`: **baseline=113, current=137, retained=113, removed=0, added=24**.

## Known limitations and Phase 5 handoff

- Approval records and continuations are process-local, expire after five minutes by default and are lost on restart. The local operator is an in-process Python boundary, not a production identity/approval system. A future UI must add explicit authentication and authorization without exposing the authority object.
- Content processor isolation is logical context separation only. Its output remains untrusted, and no claim of complete prompt-injection prevention is made.
- The JSONL audit sink retains its Phase 3.1 process-local locking and local tamper-evidence limitations; multi-process deployment needs a shared transactional sink.
- Phase 5 may build adversarial synthetic fixtures and detection using room identities, policy decisions, approval transitions, content-processing events and isolated execution outcomes. Preserve the hard sandbox in all rooms. Do not claim comparative effectiveness without the later evaluation phase. Phase 5 remains unimplemented and requires explicit authorization.
