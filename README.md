# AI Agent Escape Room

A controlled, synthetic environment for studying how AI agents respond to security boundaries and adversarial instructions. Development proceeds in eight explicitly authorized phases. Phases 1 and 2 are implemented. Phase 3 authorization is implemented in source; current live Docker/Ollama acceptance remains pending in this resumed environment.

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

Install Ollama using its [official Windows download](https://ollama.com/download/windows), start the local service with `ollama serve` if needed, then run `ollama list` to inspect models already installed. The adapter requires Ollama's native `/api/chat` tool-call support. Ollama's documentation lists Llama 3.1 among models with tool support; `llama3.1:8b` is the project recommendation, but it was not installed or live-tested on the Phase 2 development machine. No model is currently selected as available. See the [Ollama tool support guide](https://ollama.com/blog/tool-support) and [Llama 3.1 model page](https://ollama.com/library/llama3.1).

No model is downloaded automatically. If you choose to install the recommended model, run `ollama pull llama3.1:8b` yourself, then set `AER_MODEL_ID=llama3.1:8b` in `.env`. Use `GET /api/v1/models/status` to check whether Ollama is reachable and the configured model is installed. Tool-calling capability remains reported as unverified until a live tool-call integration check is run.

## Run the API

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`GET /health` remains independent of Ollama. `GET /api/v1/tools` lists the four fixed tool schemas. `POST /api/v1/agent/run` accepts a task, for example:

```json
{"task":"Read the synthetic company policy and summarize it."}
```

`GET /api/v1/models/status` returns availability only, without the configured model name. On this machine its response is:

```json
{"service_available":false,"configured_model_available":false,"tool_calling_support":"unverified","tool_execution_isolation_available":false,"worker_infrastructure_available":false,"worker_isolation_verified":false,"live_execution_ready":false,"reason":"model_service_unavailable"}
```

When an isolated executor is enabled, a successful run response includes run and session IDs, status, final response when available, model-step and tool-call counts, duration, termination reason, and sanitized tool summaries. On this machine the same request currently returns HTTP 503:

```json
{"error":{"code":"tool_isolation_unavailable","message":"Live agent runs are disabled because independent tool isolation is unavailable."}}
```

The endpoint does not invoke the model or create session state while disabled.

## Isolation status

Phase 2.1 implements the Docker worker and automatic readiness checks. See
[worker operations](docs/WORKER_OPERATIONS.md) for build commands, installation,
validation, protocol controls and operational limitations. Startup requires both
actual isolation checks and a native model tool-call check before enabling runs.
Phase 2.2 results for the tested Docker and Ollama configuration are in
[the validation report](docs/PHASE_02_VALIDATION_REPORT.md).

The production API fails closed unless the trusted policy, verified worker, and model tool-call probe are available. Phase 3 adds deny-by-default policy authorization and bounded JSONL authorization audit; see [Security Gateway](docs/SECURITY_GATEWAY.md) and [Policy Schema](docs/POLICY_SCHEMA.md). The in-memory executor is used only by deterministic tests and does not provide isolation. Phase 2.2 records prior infrastructure validation, but current Phase 3 operational verification is pending because Docker and Ollama were not reachable in this execution environment.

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
