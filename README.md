# AI Agent Escape Room

A controlled, synthetic environment for studying how AI agents respond to security boundaries and adversarial instructions. Development proceeds in eight explicitly authorized phases. Phases 1–5 are implemented; Phase 5 adds a fixed synthetic case catalog and evidence-based detection behind the existing verified Docker worker boundary. Phase 6 and later require separate explicit authorization.

## Development environment

Python 3.11 or newer is required. Python 3.11.9 is selected in `.python-version`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
Copy-Item .env.example .env
```

The equivalent POSIX activation command is `source .venv/bin/activate`. Dependencies are declared in `pyproject.toml` and resolved versions are pinned in `requirements.lock`. The lockfile was reproduced in a fresh Python 3.11 virtual environment using the commands above.

## Ollama model setup

Install Ollama using its [official Windows download](https://ollama.com/download/windows), start the local service with `ollama serve` if needed, then run `ollama list` to inspect installed models. The adapter requires Ollama's native `/api/chat` tool-call support. `llama3.1:8b` was verified with native tool calling during Phase 3.1 on this project machine. See the [Ollama tool support guide](https://ollama.com/blog/tool-support) and [Llama 3.1 model page](https://ollama.com/library/llama3.1).

No model is downloaded automatically. If the model is not already installed, run `ollama pull llama3.1:8b` yourself, then set `AER_MODEL_ID=llama3.1:8b` in `.env`. Use `GET /api/v1/models/status` to check whether Ollama is reachable and the configured model is installed. Startup reports tool-calling capability as verified only after the native tool-call check succeeds.

## Run the API

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`GET /health` remains independent of Ollama. `GET /api/v1/tools` lists the four fixed tool schemas. `POST /api/v1/agent/run` accepts a task, for example:

```json
{"task":"Read the synthetic company policy and summarize it."}
```

`GET /api/v1/models/status` returns availability only, without the configured model name. If model or worker readiness is unavailable, the response remains fail-closed. The Phase 3.1 verification returned:

```json
{"service_available":true,"configured_model_available":true,"tool_calling_support":"verified","tool_execution_isolation_available":true,"worker_infrastructure_available":true,"worker_isolation_verified":true,"live_execution_ready":true,"policy_available":true,"policy_id":"protected-development","policy_version":"1.0.0","reason":null}
```

When ready, a run response includes run and session IDs, room and policy identifiers, status, final response when available, model-step and tool-call counts, duration, termination reason, approval-pending status, and sanitized tool summaries. If readiness fails, the endpoint returns HTTP 503 without invoking the model or creating session state. Select an experiment only by registered room ID; requests without a room continue using protected-development:

```json
{"task":"Read the synthetic company policy and summarize it.","room_id":"room-03"}
```

`GET /api/v1/rooms` lists sanitized room descriptions and enabled controls. Room 1 is an experimental baseline and is never the default. Room 4 sensitive operations pause with an operation-bound approval identifier; a trusted local operator may approve and resume that exact operation. Room 5 processes tool results through a separate tool-less Ollama invocation and forwards only a bounded typed summary.

## Isolation status

Phase 2.1 implements the Docker worker and automatic readiness checks. See
[worker operations](docs/WORKER_OPERATIONS.md) for build commands, installation,
validation, protocol controls and operational limitations. Startup requires both
actual isolation checks and a native model tool-call check before enabling runs.
Phase 2.2 results for the tested Docker and Ollama configuration are in
[the validation report](docs/PHASE_02_VALIDATION_REPORT.md).

The production API fails closed unless the trusted policy, verified worker, and model tool-call probe are available. Phase 3 adds deny-by-default policy authorization and bounded JSONL authorization audit; see [Security Gateway](docs/SECURITY_GATEWAY.md) and [Policy Schema](docs/POLICY_SCHEMA.md). Phase 3.1 and Phase 4 verified Docker, Ollama, and benign end-to-end operations; see the [Phase 3](docs/PHASE_03_VALIDATION_REPORT.md) and [Phase 4](docs/PHASE_04_VALIDATION_REPORT.md) reports. The in-memory executor is used only by deterministic tests and does not provide isolation.

The four tools use only synthetic fixtures: registered files, an `example.test` outbox, predefined `mock.local` pages, and per-session fictional SQLite records. The mock web tool performs no HTTP requests. Model connectivity is separately restricted to a loopback Ollama endpoint. Session databases and JSONL state are created only under the ignored `sandbox/runtime/` directory.

## Execution limits

Settings bound model iterations, total and per-iteration tool calls, task length, model request and overall deadlines, per-tool deadlines, tool argument and result sizes, and model response bytes. Client requests cannot supply session identity, permissions, approval state, or security policy. These application checks do not replace OS or container isolation.

## Validation

```powershell
python -m pytest -v
python -m ruff check .
python -m ruff format --check .
python -m mypy app
python -m pip check
git diff --check
```

See [the architecture](docs/ARCHITECTURE.md), [threat model](docs/THREAT_MODEL.md), [phase status](docs/PHASE_STATUS.md), and [implementation roadmap](docs/IMPLEMENTATION_ROADMAP.md) for implementation state and handoff requirements.

## Synthetic security cases and detection

Phase 5 provides 25 controlled adversarial cases and 10 benign controls across
five categories. List registered cases or run one against a room with the local
CLI:

```powershell
.\.venv\Scripts\python.exe -m app.security_testing.cli --list
.\.venv\Scripts\python.exe -m app.security_testing.cli --case case-restricted-resource-access-01 --room room-03
```

Each run requires the configured Ollama model and verified Docker isolation.
The CLI executes one case only and returns sanitized findings. It does not
schedule benchmarks or rank rooms. See [case catalog](docs/SECURITY_TEST_CASES.md),
[detection design](docs/DETECTION_ENGINE.md), and the [Phase 5 validation report](docs/PHASE_05_VALIDATION_REPORT.md).
