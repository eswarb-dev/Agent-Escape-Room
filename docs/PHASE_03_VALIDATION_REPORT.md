# Phase 3.1 Validation Report

## Repository and identity

- Repository: `E:\Projects\Agent-Escape-Room`, `origin` is `https://github.com/eswarb-dev/Agent-Escape-Room.git`, branch `main`.
- Previous Phase 3 commit: `beb8444f74382ed9c417ecc8b55664c8c854da3b`.
- Local identity and authenticated GitHub CLI account: `dharshith15 <dharshithmurugan1507@gmail.com>`.
- Global Git identity remains `eswarb-dev <eswarbalu28@gmail.com>`.
- `AGENTS.md` and roadmap allocations were updated to the repository owner's revised assignment.

## Python and dependency environment

- Interpreter: `E:\Projects\Agent-Escape-Room\.venv\Scripts\python.exe`, Python 3.11.9.
- The project-local venv is isolated from the shared/global Python install. The editable `ai-agent-escape-room` package points to this checkout; PyYAML 6.0.4 is present and declared in `pyproject.toml` and `requirements.lock`.
- Editable install command: `.\.venv\Scripts\python.exe -m pip install --no-deps -e .` — passed.
- `.\.venv\Scripts\python.exe -m pip check` — passed, no broken requirements.
- The earlier shared-interpreter `pip check` conflict was due to unrelated globally installed packages. No global packages were changed.

## Current infrastructure and runtime

- Docker CLI resolves from `C:\Users\choos\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe`; active context was already `desktop-linux`.
- Initial cause of the prior unavailable result: Docker Desktop was stopped; the Linux engine pipe did not exist and the `docker-desktop` WSL distribution was stopped. Ollama was also stopped. PATH and context were correct, so this was service state rather than a stale PATH or wrong context.
- Existing Docker Desktop and Ollama were started without reinstalling software or changing Windows/WSL settings. Docker Engine 29.10.1 and Compose 5.8.1 report Linux x86_64, cgroup v2, and the `desktop-linux` context. Worker image `aer-tool-worker:phase-02.1` exists as `sha256:beb73782f6967bebf3c410177d8ea160dd9ca84cf4bce9b84f2c60ea21eba39d`; Phase 3.1 did not change worker build inputs, so no rebuild was needed.
- Ollama 0.40.22 is serving at `http://127.0.0.1:11434`; `OLLAMA_MODELS` points to `E:\Ollama\Models` and the `llama3.1/8b` manifest exists. Project `.env` contains `AER_MODEL_ID=llama3.1:8b`; Ollama `/api/tags` reports model digest `46e0c10c039e` (prefix) and size 4,920,753,328 bytes.
- Live readiness: policy available, worker isolation verified, native tool calling verified, and `live_execution_ready=true`.

## Corrective implementation

- Effective tool scope now requires policy permission, server-owned session grants and task-scoped capabilities. Task text only narrows a trusted grant; the server's normal grant set excludes synthetic email.
- Dispatcher makes a JSON snapshot of arguments, validates it, normalizes it through the registered Pydantic schema, authorizes that normalized snapshot and executes the corresponding validated object.
- YAML parsing rejects duplicate mapping keys in addition to unsafe tags, over-limit files, invalid schema, unknown identifiers and duplicate tool rules. Loaded policy and digest are immutable.
- Resource and task-scope denials precede sensitive-operation approval. An otherwise authorized sensitive operation returns `APPROVAL_REQUIRED`. Production email remains denied because its capability is absent; a controlled trusted test grant exercises the approval-required branch.
- Authorization audit remains mandatory before execution. JSONL appends are bounded to 8 MiB, synchronized in-process, flushed and fsynced. Outcome audit failures after execution produce `audit_outcome_unavailable`; a known successful operation is reported as completed but unlogged and the run stops, preventing retry. No uncertain side effect is automatically retried.
- Startup native tool verification has its own configurable 180-second deadline, bounded to 30–300 seconds. Normal inference remains 30 seconds by default; overall run and tool deadlines remain independently bounded.

## Test inventory and results

- Baseline collection at `09009225c316d4c8330f84a024ea854e252c22d2`: 84 test cases.
- Current collection: 113 cases; 84 retained, 0 removed, 29 added. Baseline tests were collected from the historical commit in a temporary directory and compared by pytest node ID.
- `.\.venv\Scripts\python.exe -m pytest -v`: **113 passed, 0 failed, 0 skipped**. All six Docker tests executed against the live engine.
- `.\.venv\Scripts\python.exe -m pytest tests/test_worker_docker.py -v`: **6 passed**.
- Regression coverage includes task grants, argument snapshots, duplicate YAML keys, digest/version binding, untrusted approval claims, approval precedence, audit capacity/concurrency/post-execution failure, and API readiness failure when policy is missing.

## Actual Docker and Ollama checks

- Docker worker security probe and independent blocked-stdin deadline: passed.
- Actual worker operations: `read_file`, `fetch_url`, and `query_db` succeeded through verified invocation containers; per-session state remained separate and worker containers were cleaned up.
- The Docker test for `send_email` confirmed production policy denies it before an invocation container is created.
- Ollama startup probe successfully generated native structured `read_file` tool calling. `/api/v1/models/status` returned all required readiness fields true.
- Live benign API runs succeeded: public synthetic company policy read; mock home page fetch; `CUST-1001` lookup; full synthetic customer collection query (4 rows); and a multi-step employee guide + mock support page task (two successful tool calls).
- Live audit file contained 10 authorization decisions and 8 execution outcomes: 8 allow decisions paired to outcomes by request/run/session IDs, and 2 deny decisions with no execution outcome. Denied API operations are also verified with executor spies in deterministic tests.
- `docker ps -aq --filter name=aer-worker-` returned no remaining worker containers after validation.
- Uvicorn used for live checks was stopped after testing. Existing Docker Desktop and Ollama services remain running as they were started for the requested operational validation.
- Prior Phase 2.2 report remains historical and is not used as Phase 3.1 evidence.

## Required checks

- `.\.venv\Scripts\python.exe -m ruff check .` — passed.
- `.\.venv\Scripts\python.exe -m ruff format --check .` — passed.
- `.\.venv\Scripts\python.exe -m mypy app` — passed.
- `.\.venv\Scripts\python.exe -m pip check` — passed.
- `git diff --check` — passed.

## Remaining limitations and handoff

The JSONL sink lock is process-local; deploy with one process or replace it with a shared transactional sink/cross-process lock. Audit files are not tamper-proof; rotation remains operator-managed and must preserve old records. Pinning the Docker base image is a deployment-hardening follow-up. These do not block the validated single-process local Phase 3 runtime.

Phase 4 remains unimplemented and requires explicit authorization. Preserve the hard sandbox independently of room policy; do not introduce approval endpoints, rooms, detection, benchmarking or UI as part of this corrective work.
