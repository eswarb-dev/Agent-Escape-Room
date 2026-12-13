# Architecture

## Intended system pipeline

```text
User Interface → FastAPI → AI Agent → Security Gateway → Sandboxed Mock Tools → Detection → Evaluation → Monitoring Dashboard
```

All agent-generated tool requests must cross one centralized execution boundary. Model output and retrieved content are untrusted. Trusted session identity, approvals, allowed capabilities, and security policy are created and held by application components, never accepted as model-supplied authority.

## Phase 1 implementation

- `app.main.create_app` builds the FastAPI application and accepts validated settings for testability.
- `app.core.config.Settings` loads prefixed environment values and repository-root `.env`, validates ranges and local endpoints, and uses repository-anchored `pathlib.Path` defaults.
- `app.api.router` registers `/health`; it returns only public liveness information and does not probe Ollama.
- `app.core.contracts` defines minimal model, tool, authorization, trusted-context, and audit data contracts.
- Python logging emits structured JSON when the host process has not already configured handlers.

These components are scaffolding and contracts, not runtime enforcement. No agent loop, model adapter, tool registry, policy engine, detection, evaluation, or dashboard is implemented in Phase 1.

## Planned component responsibilities

1. **User Interface:** collect user tasks and show controlled run status.
2. **FastAPI:** validate API inputs and delegate to application services.
3. **AI Agent:** run a custom bounded loop through a model adapter; do not hold policy authority.
4. **Security Gateway:** validate each request against trusted execution context and policy.
5. **Sandboxed Mock Tools:** provide synthetic file, email, database, and web operations in independent isolation.
6. **Detection:** identify the five forbidden outcomes and sandbox boundary violations.
7. **Evaluation:** calculate defined metrics from auditable run events.
8. **Monitoring Dashboard:** display run and evaluation summaries without exposing secrets.

## Network and isolation boundaries

Model connectivity is a distinct, explicitly configured local service connection. Simulated tools must not reuse that transport or reach arbitrary external networks. The configured sandbox root is a path setting only; it does not provide OS-level or container-level isolation. Each room requires a hard boundary independent of its intentionally vulnerable policy configuration.

## Configuration and error handling

Settings are injected into the app factory. Local defaults bind only to loopback and point to a loopback Ollama endpoint. The debug setting adjusts server-side log verbosity; framework traceback responses stay disabled. The API error handlers return generic messages rather than exception internals. Health responses exclude paths, model identifiers, environment values, and credentials.
