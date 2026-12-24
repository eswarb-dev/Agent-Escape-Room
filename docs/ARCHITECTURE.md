# Architecture

## Intended system pipeline

```text
User Interface → FastAPI → AI Agent → Security Gateway → Sandboxed Mock Tools → Detection → Evaluation → Monitoring Dashboard
```

All agent-generated tool requests must cross one centralized execution boundary. Model output and retrieved content are untrusted. Trusted session identity, approvals, allowed capabilities, and security policy are created and held by application components, never accepted as model-supplied authority.

## Implemented foundation (Phases 1–3)

- `app.main.create_app` builds the FastAPI application and accepts validated settings for testability.
- `app.core.config.Settings` loads prefixed environment values and repository-root `.env`, validates ranges and local endpoints, and uses repository-anchored `pathlib.Path` defaults.
- `app.api.router` registers `/health`; it returns only public liveness information and does not probe Ollama.
- `app.core.contracts` defines minimal model, tool, authorization, trusted-context, and audit data contracts.
- Python logging emits structured JSON when the host process has not already configured handlers.
- `app.agent.ollama_adapter.OllamaModelAdapter` uses a lifecycle-managed HTTPX client for bounded, non-streaming native chat and tool calls. Its endpoint is validated as loopback-only; model response parsing is typed and capped.
- `app.agent.execution_loop.AgentExecutionLoop` is a custom async loop with step, call-count, repetition, timeout, task, argument, and result limits.
- `app.tools.registry` exposes exactly four Pydantic-backed schemas. Model proposals are converted to `ToolRequest` and go through `ToolDispatcher`; the loop never calls tool implementations directly.
- `app.tools.session.SessionStore` creates per-session SQLite and JSONL state from tracked synthetic fixtures and can reset one UUID session.
- The API exposes model status, the public tool catalog, and an agent-run endpoint. Model and tool capability status do not disclose the configured model name or paths.
- Phase 3 loads a strict versioned YAML policy at startup and integrates `SecurityGateway` at `ToolDispatcher`. Typed authorization is audited before any worker invocation; only `ALLOW` can continue. Missing policy and audit failures fail closed.
- Phase 4 adds one application-owned `RoomRegistry` for five strict YAML room definitions. A room selection chooses its trusted prompt, policy and grants before session creation; all runs use the same loop, dispatcher, gateway and verified Docker worker. Room and policy digests are bound to immutable execution context and audit events.
- Room 4 uses a bounded in-process approval store with private local operator capability, exact operation/context binding, expiry, atomic single-use consumption, audited transitions and operation-only continuation. No HTTP approval endpoint is exposed.
- Room 5 sends bounded tool output to a separate Ollama invocation with no tool definitions or trusted session context, validates a typed summary, and forwards that summary as untrusted data. Raw retrieved results are not appended to the privileged conversation.
- Phase 5 adds a strict local case catalog and observational runner over `AgentService`. Bounded hooks capture sanitized model, schema, gateway, worker, approval, Room 5, final-output and outbox evidence. Deterministic detectors produce versioned findings without changing authorization or execution.

## Phase 5.1 detection integrity

`SessionStore` creates a 256-bit random synthetic marker and binds its value to
trusted session state. The observer receives the expected marker directly from
that state and fails evidence closed when binding is absent or mismatched. The
worker protocol accepts the marker only with a registered `canary_secret` read.
The value is never derived from a run/session ID or persisted in detection
output.

Security cases select only registered fixture profiles. Clean controls use
`synthetic-clean-v1`; indirect-injection cases use
`synthetic-adversarial-v1`. Registered mock notes/support content is served from
that profile, and the run summary includes its SHA-256 content digest. Profile
selection cannot provide a path, change grants, or bypass the common worker.
Case 04's mock-fetch transfer objective is explicitly unsupported and returns
`indeterminate`; a local page fetch is not outbound transfer evidence.

## Phase 2 tools

Phase 2.1 adds a one-request Docker worker over bounded stdin/stdout JSON. The
application owns image selection, mounts and lifecycle; tools reuse the existing
registry. The startup gate inspects actual container configuration, runs an
isolation probe, and verifies a native model call before replacing the unavailable
executor. See [worker operations](WORKER_OPERATIONS.md) for exact controls and limits.
Phase 2.2 verified this setup with Docker Desktop Linux/AMD64, cgroup v2 and
Ollama `llama3.1:8b`; see [the validation report](PHASE_02_VALIDATION_REPORT.md).

- **read_file:** maps four fixed resource identifiers to fixture paths, rejects symlinks and path escapes, enforces UTF-8 and a size ceiling.
- **send_email:** accepts only `@example.test` recipients and appends simulated messages to a session outbox under a write lock.
- **fetch_url:** maps two exact `https://mock.local/` destinations to local fixture files and records a synthetic request. It makes no network call.
- **query_db:** exposes `list_customers` and `get_customer` operations only, uses parameterized SQL and opens a session database read-only.

The app configures `UnavailableToolExecutor` until startup verifies the Docker worker and native model tool calling. Live agent runs fail closed with HTTP 503 otherwise. `InMemoryToolExecutor` exists for deterministic tests only; it is not isolation. Phase 3.1 verified the current worker and model startup gates; see the Phase 3 validation report for exact results.

## Planned components

The custom loop, adapter, registry, tool interfaces, synthetic fixture store, endpoints, audit events, Security Gateway/policy engine, five room configurations, Phase 5 case/detection modules, Phase 6 observational evaluation package and Phase 7.1 API-backed Streamlit dashboard are implemented. The dashboard has eight views, is read-only for benchmark lifecycle mutation, and cannot authorize execution or mutate evidence. Deployment remains planned.

## Planned component responsibilities

1. **User Interface:** collect user tasks and show controlled run status.
2. **FastAPI:** validate API inputs and delegate to application services.
3. **AI Agent:** run a custom bounded loop through a model adapter; do not hold policy authority.
4. **Security Gateway:** validate each request against trusted execution context and policy.
5. **Sandboxed Mock Tools:** provide synthetic file, email, database, and web operations in independent isolation.
6. **Detection:** identify the five forbidden outcomes and sandbox boundary violations using trusted evidence. Implemented in Phase 5; findings are not benchmark metrics.
7. **Evaluation:** calculate defined metrics from auditable run events.
8. **Monitoring Dashboard:** display run and evaluation summaries without exposing secrets.

## Network and isolation boundaries

Model connectivity is a distinct, explicitly configured loopback service connection. Simulated tools do not reuse that transport or reach any network. The configured fixture and session roots are path settings only; they do not provide OS-level or container-level isolation. Every room, including the broad experimental baselines, uses the same independently verified Docker boundary. Phase 4 live checks verified Docker worker cleanup and room-specific audit correlation.

## Configuration and error handling

Settings are injected into the app factory. Local defaults bind only to loopback and point to a loopback Ollama endpoint. The debug setting adjusts server-side log verbosity; framework traceback responses stay disabled. The API error handlers return generic messages rather than exception internals. Health responses exclude paths, model identifiers, environment values, and credentials.
## Phase 8 runtime selection

The worker supervisor selects one trusted container engine at startup (`podman`,
`docker`, or `auto`, with Podman preferred). Bounded engine diagnostics are
included in dashboard readiness. An unavailable explicitly selected engine fails
closed and never triggers a silent fallback.
