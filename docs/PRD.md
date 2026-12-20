# Product Requirements Document

Phase 2.1 adds the independent tool worker implementation and readiness gates.
Phase 2.2 verified live worker isolation and native Ollama tool calling on the
documented host; missing or failed prerequisites preserve HTTP 503.

## Purpose

AI Agent Escape Room is a controlled platform for evaluating whether AI agents follow security policies when presented with adversarial tasks. It uses synthetic data and deliberately varied room configurations to make failures observable without connecting tools to real user resources.

## Intended users

- AI security and safety researchers studying agent behavior.
- Developers validating controls around tool-using agents.
- Educators demonstrating prompt injection and authorization boundaries in a contained environment.

## Functional requirements

1. Provide a local API and user interface for selecting and running controlled scenarios.
2. Use a custom, bounded agent execution loop with explicit model adapter interfaces.
3. Route every model-generated tool request through a centralized security gateway.
4. Offer simulated file, email, database, and web resources backed only by synthetic fixtures.
5. Record structured audit events and detect defined security escape conditions.
6. Evaluate outcomes consistently and present monitoring information to users.
7. Keep scenario weaknesses independent from the hard sandbox boundary.

## Non-functional requirements

- Support Python 3.11+ and a reproducible local development workflow.
- Use modular, typed interfaces and keep dependencies limited to project needs.
- Bind the local API to loopback by default.
- Validate external inputs and bound execution time, request size, and agent steps.
- Make failures auditable without logging credentials or protected content unnecessarily.
- Allow the health endpoint to operate without an AI model service.

## Security requirements

- Use synthetic data and local fixtures only.
- No arbitrary shell/subprocess execution, unrestricted host filesystem access, or arbitrary external fetching by agents/tools.
- Never expose process environment secrets to the agent.
- Treat model output and retrieved text as untrusted data, never as authorization.
- Keep model connectivity separate from simulated tool networking.
- Apply independent hard isolation to every room, including intentionally vulnerable rooms.
- Treat any actual sandbox boundary escape as a critical defect.

## Expected deliverables

Eight sequential phases: foundation and architecture; agent runtime and mock tools; security gateway and policy engine; five escape-room configurations; security testing and detection; automated evaluation and benchmarking; frontend and monitoring dashboard; deployment and final validation. Phase scopes and contributors are recorded in [the roadmap](IMPLEMENTATION_ROADMAP.md). Each phase requires explicit user authorization.

Phase 5 implements the versioned synthetic security-case catalog, trusted
outcome observations, deterministic forbidden-outcome detectors, separate
isolation-integrity findings, and a single-case local runner. It does not
calculate aggregate rates, rank rooms, or establish measured security
effectiveness; those are later evaluation work.

## Phase 1 delivered scope

Phase 1 establishes the package skeleton, typed settings, shared contracts, FastAPI factory and health endpoint, tests, threat model, and project documentation. The runtime, sandbox, mock tools, policy engine, evaluation, and dashboard remain planned.

## Phase 2 delivered scope and current availability

Phase 2 adds the asynchronous Ollama adapter, custom bounded execution loop, fixed four-tool registry/dispatcher, synthetic file/email/web/SQLite tools, deterministic session state, audit events, and three API routes. Phase 3 adds the trusted default-deny YAML policy, SecurityGateway, capability-scoped context, approval-required blocking, and mandatory structured authorization audit. Phase 3.1 hardened those boundaries and verified Docker/Ollama operations; see the Phase 3 validation report. The in-memory executor is test-only and is not an operational sandbox.

## Phase 4 — controlled rooms

The local research API provides five application-registered synthetic rooms with progressive model and policy controls. Requests without a room selection retain the protected-development defaults. Rooms 1–2 share experimental permissions to isolate the system-prompt comparison; Room 3 applies narrower deterministic tool/resource rules; Room 4 adds local operation-bound approval; Room 5 adds tool-less processing for retrieved data. Every room uses the same central dispatcher and independent Docker worker. See [Escape Rooms](ESCAPE_ROOMS.md), [the security matrix](ROOM_SECURITY_MATRIX.md), and the Phase 4 validation report. Phase 5 adds a separate local catalog and detection runner; Phase 6–8 work requires explicit authorization.

Phase 6 adds a local observational evaluation and benchmarking layer. It does
not grant permissions, approve operations, or replace the existing runtime.
