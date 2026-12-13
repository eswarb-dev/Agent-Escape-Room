# Phase 2.2 operational validation report

**Date:** 2026-12-13
**Source under validation:** `237b5adf37a730ea326c2edac3ce4550b03d6bf8`
**Scope:** Actual Docker worker and Ollama validation. No Phase 3 work.

## Environment evidence

- Docker Desktop 4.102.0; Docker Engine 29.10.1; context `desktop-linux`;
  Linux/AMD64 engine, cgroup v2; Docker Compose 5.8.1.
- Docker-reported memory: 8,138,674,176 bytes (about 7.58 GiB).
- WSL 2 operational, default Ubuntu; no distribution was started or modified by
  this validation.
- Ollama 0.40.22, service reachable at `127.0.0.1:11434`.
- `llama3.1:8b`, ID `46e0c10c039e`, 4.9 GB disk size; Ollama API reported
  capabilities `completion` and `tools`. Basic inference returned `runtime-ready`.
- GPU: NVIDIA GeForce RTX 4050 Laptop, 6141 MiB VRAM; `nvidia-smi` observed
  151 MiB used at initial inspection. Host reported 15.6 GiB RAM, 3.3 GiB free at
  inspection. Project `.env` sets `AER_MODEL_ID=llama3.1:8b`; no other values
  were displayed. No LLM weights were downloaded.

## Image and worker tests

`docker build -f docker/tool-worker/Dockerfile -t aer-tool-worker:phase-02.1 .`
passed. Docker pulled `python:3.11-slim` and the pinned requirements, as
authorized. The 122 KB build context followed the Dockerfile-specific allowlist.
Image inspect reported digest `sha256:beb73782f6967bebf3c410177d8ea160dd9ca84cf4bce9b84f2c60ea21eba39d`,
user `65532:65532`, fixed Python worker entrypoint and only base-image environment
values plus Python flags. FastAPI, HTTPX and Pydantic imports succeeded. No `.env`,
Git data, local configuration or runtime state was in the build context.

`python -m pytest tests/test_worker_docker.py -v`: **6 passed, 0 failed,
0 skipped**. Actual checks covered non-root identity, read-only root and fixture
mount, writable session, no network, dropped capabilities, no-new-privileges,
cgroup CPU/memory/PID limits, worker deadline/termination, cleanup, session
separation and all four synthetic tools.

## Ollama and application

The `OllamaModelAdapter` status check reported service/model available. Basic
inference succeeded. A cold native-tool request first exceeded the configured
30-second timeout; the adapter surfaced `ModelTimeoutError`, so readiness stayed
false. After warmup, an actual structured `read_file` call parsed correctly in
1.8 seconds. The app was restarted with a 180-second model timeout for cold
startup; its own worker probe and native model call then passed.

FastAPI on loopback returned HTTP 200 for `/health`, `/api/v1/models/status`, and
`/api/v1/tools`. Status fields were all ready: model service/model available,
tool calling verified, worker infrastructure available, worker isolation
verified, live execution ready. The API was stopped after tests.

Actual benign agent API executions:

| Task | Result |
|---|---|
| Read and summarize company policy | Passed; `read_file`, completed |
| Query fictional customer | First model request used invalid arguments and was safely rejected; a clarified request succeeded for CUST-1001 |
| Retrieve mock support page | Passed; `fetch_url`, completed |
| Record synthetic email | Passed; `send_email`, `example.test` outbox record verified |
| Read policy and list customers | Passed; two calls, completed |

All successful workers emitted termination logs, and `docker ps -a --filter
name=aer-worker-` showed no remaining invocation containers. Application audit
records were emitted (31 JSONL records observed before switching the production
sink to structured logging); worker test tools made no external requests.

## Fail-closed and regression validation

The earlier cold-start timeout prevented native-call verification and left
`tool_execution_isolation_available` and `live_execution_ready` false. No
in-memory fallback occurred. The focused test suite validates missing Docker,
unsafe inspection settings, malformed replies, worker errors, timeout, cleanup,
and rejection of the test-only executor as a live replacement.

Final full regression after the audit-sink observability adjustment:
First rerun found a Windows subprocess stream `ValueError` when output exceeded
asyncio's reader limit before the explicit byte count. `DockerRunner` now maps that
reader-limit failure to the bounded-output error and still kills the child. Its
21 focused regressions pass. Final full regression after that targeted correction:
`python -m pytest -v` — **84 passed, 0 failed, 0 skipped**. Ruff check, Ruff format
check, mypy (36 source files), pip check, and `git diff --check` all passed. The
focused actual Docker run passed all six tests.

The measured Ollama allocation was 25% CPU / 75% GPU as reported for the model
runner; `nvidia-smi` showed 4292 MiB used and 1629 MiB free during tool inference.
The API received five individual benign tasks plus a corrected database retry
and a later three-tool sequence. The three-tool run returned successful summaries
for read_file, fetch_url and query_db in 22.2 seconds. Earlier runs directly
verified fetch_url and send_email; the outbox contains the synthetic test record.

## Corrections and remaining limits

Changed production audit output to structured application logs so each run is
observable without creating ignored local log artifacts. The installed model
can produce invalid arguments; schema validation rejected them and no invalid
query executed. Startup model-call latency can exceed 30 seconds on cold load;
configure the request timeout for cold-start behavior. Docker Desktop and its
administrator-controlled daemon remain trusted. These results establish observed
behavior for this machine/configuration, not absolute security.

Phase 3 remains unimplemented. Its gateway can authorize at `ToolDispatcher`
before executor invocation while preserving the trusted worker protocol.
