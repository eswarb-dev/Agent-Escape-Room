# AI Agent Escape Room

An isolated, synthetic environment for studying how AI agents respond to security boundaries and adversarial instructions. The project is developed in eight explicitly authorized phases. Only Phase 1 foundation components are implemented at this point.

## Phase 1 development setup

Python 3.11 or newer is required. Python 3.11.9 is selected in `.python-version`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
Copy-Item .env.example .env
```

The equivalent POSIX activation command is `source .venv/bin/activate`. Direct project dependencies and development tools are declared in `pyproject.toml`; `requirements.lock` pins the resolved environment for repeatable setup. To refresh it, install `.[dev]` in the selected Python environment, capture its resolved versions, and review the lockfile change. Use the same Python interpreter for installation, validation, and application commands.

## Run the API

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/health` for the liveness response. Health does not connect to Ollama. Configuration can be set with `AER_`-prefixed environment variables or a repository-root `.env` file. `.env` must not be committed.

## Development checks

```powershell
python -m pytest -v
python -m ruff check .
python -m ruff format --check .
python -m mypy app
git diff --check
```

## Security boundary

Phase 1 provides validated configuration, shared data contracts, and a liveness API only. Configuration validation and directory paths are not runtime isolation. There is no agent, model adapter, tool execution, policy enforcement, or sandbox yet. Future rooms must use synthetic resources and must remain behind independently enforced sandbox boundaries. Model connectivity must stay separate from simulated tool networking.

See [the architecture](docs/ARCHITECTURE.md), [threat model](docs/THREAT_MODEL.md), [implementation roadmap](docs/IMPLEMENTATION_ROADMAP.md), and [phase status](docs/PHASE_STATUS.md).
