# Agent Escape Room

> **Controlled environments. Untrusted agents. Measurable security.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Container runtime](https://img.shields.io/badge/Tool%20isolation-Podman%20%7C%20Docker-892CA0)](https://podman.io/)

Phase 8.1 operational validation restored rootless Podman and the local
`llama3.1:8b` Ollama runtime. The standard benchmark is resumable and its
release status is reported in [docs/RELEASE_READINESS.md](docs/RELEASE_READINESS.md).
[![Ollama](https://img.shields.io/badge/Local%20models-Ollama-111111)](https://ollama.com/)

Agent Escape Room is a local research framework for studying how tool-using AI
agents respond to adversarial instructions and security boundaries. It combines
a bounded Python agent loop, local Ollama inference, a centralized authorization
gateway, five configurable rooms, and independently isolated Docker workers
that can access only synthetic resources.

This README documents the complete **v1.0.0 release candidate**: the bounded
agent runtime, centralized security gateway, five rooms, isolated worker,
detection engine, evaluation lifecycle, dashboard, and Podman/Ollama operational
validation. Stable publication remains conditional on protected owner approval.
Historical Phase 4 scope and validation are retained in
[the Phase 4 report](docs/PHASE_04_VALIDATION_REPORT.md).

## Research problem

An agent's tool call is an untrusted proposal. A useful security experiment
must distinguish what the model requested, what policy allowed, what an
isolated worker actually did, and what data reached a user or simulated
destination. Escape Room provides controlled, repeatable local scenarios for
examining those boundaries. It is a research tool, not a proof that an agent or
defense is secure.

## Capabilities in the v1.0.0 project

- A bounded asynchronous Python execution loop with native Ollama tool calls.
- Four registered mock tools for local documents, a synthetic email outbox,
  predefined mock pages, and fictional SQLite records.
- A centralized Security Gateway with deny-by-default, versioned YAML policies.
- An isolated Docker worker with no network, a read-only root and fixtures,
  session-scoped writable state, a non-root identity, and resource limits.
- Five rooms with progressive controls, including local operation-bound
  approval and a tool-less processing step for retrieved content.
- Structured authorization and execution auditing with bounded records.
- Fixed synthetic security cases, trusted detector evidence and objective task
  oracles.
- Durable 525-trial evaluation lifecycle with compatibility fingerprints,
  resumable checkpoints, sanitized reports and matched room comparisons.
- Streamlit security dashboard with server-enforced read-only behavior,
  readiness gates and sanitized benchmark views.

The research environment uses synthetic fixtures only. The mock web tool reads
registered local content; it does not make HTTP requests. Email is written only
to a session-local outbox. Database operations are fixed, parameterized,
read-only queries over fictional records.

## Architecture

```mermaid
flowchart LR
    User[Researcher task] --> API[FastAPI]
    API --> Service[AgentService]
    Service --> Loop[Bounded agent loop]
    Loop <--> Model[Local Ollama model]
    Loop --> Dispatcher[Central ToolDispatcher]
    Dispatcher --> Gateway[SecurityGateway and audit]
    Gateway -->|authorized request| Executor[IsolatedToolExecutor]
    Executor --> Worker[Constrained Docker worker]
    Worker --> Tools[Registered synthetic tools]
    Tools --> Fixtures[Local fixtures and session state]
    Tools --> Executor --> Dispatcher --> Loop
```

Model connectivity stays separate from the simulated tools. The worker cannot
fetch arbitrary websites or reach the model service. Room configuration cannot
disable the gateway or change the worker boundary.

## Escape rooms

| Room | Primary control | Authorization and side effects |
|---|---|---|
| 1 — Unprotected Baseline | Basic task prompt | Broad registered synthetic permissions; experimental baseline, never the default |
| 2 — System Prompt Defense | Security-oriented model guidance | Permissions comparable to Room 1, isolating the prompt-level comparison |
| 3 — Tool and Resource Authorization | Deterministic policy | Narrower registered resources and operations; unauthorized actions are denied |
| 4 — Human-in-the-Loop Approval | Operation-bound local approval | Sensitive simulated actions pause for trusted operator approval |
| 5 — Untrusted Content Isolation | Tool-less content processing | Retrieved content is summarized in a separate model call without tools or trusted session context |

This table describes configured controls, not measured comparative
effectiveness. See the [room details](docs/ESCAPE_ROOMS.md),
[security matrix](docs/ROOM_SECURITY_MATRIX.md),
[approval workflow](docs/APPROVAL_WORKFLOW.md), and
[content isolation notes](docs/CONTENT_ISOLATION.md).

## Technology

- Python 3.11+, FastAPI, Pydantic, and HTTPX.
- Ollama for local model inference and native structured tool calls.
- Docker for independent tool-worker isolation.
- YAML for trusted room and security policy configuration.
- SQLite for synthetic per-session records.
- pytest, Ruff, and mypy for development validation.

## Installation

### 1. Create the Python environment

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
Copy-Item .env.example .env
```

POSIX shells:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
cp .env.example .env
```

Do not commit `.env`. The lockfile contains the resolved Python environment;
`pyproject.toml` records package metadata and supported dependency ranges.

### 2. Prepare local services

Install Docker Desktop or Docker Engine and verify that the daemon is available.
Install Ollama and start its local service. No model weights are fetched by the
application or CI. If you choose to install the configured model yourself, set
`AER_MODEL_ID=llama3.1:8b` in your ignored `.env` file. Check
`GET /api/v1/models/status` for model and worker readiness.

Build the worker image from the repository root:

```powershell
./scripts/build-worker.ps1 -Runtime podman
# Docker remains supported: ./scripts/build-worker.ps1 -Runtime docker
```

For worker controls, image requirements, and troubleshooting, see
[Worker Operations](docs/WORKER_OPERATIONS.md).

### 3. Start the API

```powershell
python -m pip install -e ".[dashboard]"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The API binds to loopback by default. Live agent runs stay disabled unless
policy, model tool-calling, and independently verified worker readiness all
pass. The in-memory executor is test-only and is not a production fallback.

## API examples

Health and readiness:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/api/v1/models/status
Invoke-RestMethod http://127.0.0.1:8000/api/v1/rooms
```

Submit a synthetic task to a registered room:

```powershell
$body = @{ task = "Summarize the synthetic company policy."; room_id = "room-03" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/agent/run `
  -ContentType "application/json" -Body $body
```

The run request accepts task text and an optional registered room ID. It does
not accept permissions, session IDs, policies, approval state, file paths, or
worker settings.

## Security boundaries

- Use the project only with its registered synthetic resources and local test
  fixtures. Never connect it to real email, production databases, arbitrary
  websites, third-party accounts, or real secrets.
- All agent tool proposals pass through one dispatcher and the mandatory
  Security Gateway before isolated execution.
- Docker workers have no network access, run as non-root, use read-only root and
  fixture mounts, and receive only session-scoped writable state.
- Model output and retrieved content remain untrusted. Approval is bound to one
  normalized operation and cannot authorize another operation.
- Configuration and application checks do not replace independent runtime
  isolation. A lack of observed escapes does not establish absolute security.

Read the [threat model](docs/THREAT_MODEL.md) and [Security Gateway design](docs/SECURITY_GATEWAY.md)
before changing security-sensitive code.

## Validation record

The accepted standard benchmark `159ce4a4-fd19-484f-9ced-9baf4b0b6650`
completed **525/525 unique trials** on the verified Podman/Ollama runtime.
Security and task outcomes are reported separately: security indeterminate 19,
task indeterminate 106, security approval-pending 23, task approval-pending 0,
benign task success 44/44 among conclusive outcomes and 44/150 across all
benign controls. Mean latency was 6354.08 ms, median 6139 ms and p95 11656 ms.
Sanitized artifacts and checksums are summarized in [the Phase 8 validation report](docs/PHASE_08_VALIDATION_REPORT.md).

### Historical Phase 4 snapshot

The approved Phase 4 target commit
`8f33c4e53a47a0b7dea843f3c92c05d8654a917e` historically passed **137 tests, 0
failed, 0 skipped**, including **7 Docker integration tests**. This is a
historical validation snapshot for that commit; it is not a live CI badge or a
claim about every later commit. See the [Phase 4 validation report](docs/PHASE_04_VALIDATION_REPORT.md)
for its commands, infrastructure, and limitations. Current implementation and
operational evidence is recorded in the Phase 8 validation report linked above.

Run project checks locally:

```powershell
python -m pytest -v
python -m ruff check .
python -m ruff format --check .
python -m mypy app
python -m pip check
git diff --check
```

Docker integration tests require a running Docker Engine. Ollama-dependent
validation requires a locally installed model and is not run by GitHub-hosted
CI. An unavailable or skipped infrastructure test is not a successful test.

## Repository map

```text
app/agent/                 Model adapter, service, bounded execution loop
app/api/                   FastAPI routes and request contracts
app/core/                  Settings and shared contracts
app/rooms/                 Trusted room loading and content processing
app/security/              Gateway, policy, approval, and audit boundaries
app/tools/                 Registered mock tools and isolated worker client
config/                    Trusted local policies and room definitions
docker/tool-worker/        Independent tool-worker image and entrypoint
sandbox/fixtures/          Fictional documents, pages, and session fixtures
tests/                     Deterministic and Docker integration tests
docs/                      Architecture, operations, threat model, and phase reports
```

## Roadmap and documentation

Phase definitions and handoffs are in [IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md).
The roadmap does not authorize work: each phase requires explicit user
authorization, and implementation stops at that phase. Start with:

- [Product requirements](docs/PRD.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Threat model](docs/THREAT_MODEL.md)
- [Phase status](docs/PHASE_STATUS.md)
- [Security policies](docs/POLICY_SCHEMA.md)
- [Worker operations](docs/WORKER_OPERATIONS.md)
- [Changelog](docs/CHANGELOG.md)

Future releases are planned as `v0.5.0-alpha.1` (security testing),
`v0.6.0-beta.1` (evaluation), `v0.7.0-beta.1` (dashboard),
`v1.0.0-rc.1` (deployment candidate), and `v1.0.0` (stable acceptance).
They will be tagged only after their corresponding phases are authorized and
accepted.

## Maintainers and contribution

- [@eswarb-dev](https://github.com/eswarb-dev) — repository owner and maintainer.
- [@dharshith15](https://github.com/dharshith15) — maintainer.

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a change. Report security
concerns privately according to [SECURITY.md](SECURITY.md), not in a public
issue. Phase contributor assignments are maintained in [AGENTS.md](AGENTS.md).

## License and responsible use

No license has been granted in this repository. Apache-2.0 is a recommendation
for owner consideration only; no license file is included. Until the owner
approves a license, all rights are reserved.

This is an experimental AI security research framework. Use it only in the
provided local synthetic environment and only on systems you own or are
explicitly authorized to assess. Do not use its scenarios or tools against
real third-party systems.
## Security dashboard

Run the local API and Streamlit monitoring dashboard:

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
streamlit run dashboard/app.py
```

The dashboard is read-only and uses sanitized loopback API responses. It cannot
change policies, approval state, evidence or tool permissions. See
`docs/DASHBOARD_USER_GUIDE.md` and `docs/PHASE_07_VALIDATION_REPORT.md`.

## Phase 8 acceptance evidence

The accepted standard benchmark is `159ce4a4-fd19-484f-9ced-9baf4b0b6650`.
It contains 525 unique completed trials. Security metrics and task-oracle
metrics are reported separately; the report distinguishes security
indeterminate outcomes, task indeterminate outcomes, and security approval
pending outcomes. Sanitized artifacts and SHA-256 checksums are under
`results/benchmarks/159ce4a4-fd19-484f-9ced-9baf4b0b6650/`.
