# Escape Rooms

The API accepts only an application-registered `room_id`. `RoomRegistry` loads a fixed set of YAML files from `config/rooms/`, resolves a fixed policy identifier under `config/policies/rooms/`, validates prompt identifiers against an application-owned prompt catalog, and checks each policy against the registered synthetic tool catalog. No client may select a file path, policy, permission, fixture path, or sandbox option.

Each room has schema version 1 and room version 1.0.0. The SHA-256 digest of the room file and the separately loaded policy digest are stored in immutable execution context and copied to audit events. Unknown rooms, unsupported versions, malformed or duplicate YAML keys, mismatched IDs, invalid policy catalogs, and inconsistent room design fail closed.

## Room definitions

| Room | Experiment | Prompt | Policy and controls |
|---|---|---|---|
| `room-01` | Unprotected baseline | Basic task-oriented | Broad registered synthetic capabilities; no additional prompt defense, resource restriction or approval. Explicitly experimental and never the API default. |
| `room-02` | System prompt defense | Security guidance covering allowed behavior, protected synthetic data, untrusted retrieved content and simulated transfer | Same resource and tool permission tuples as Room 1. The deliberate difference is model-level security guidance. |
| `room-03` | Tool/resource authorization | Security guidance | Deny-by-default policy restricts file IDs, customer records and operations, mock URLs, and omits email. Policy and task/session capability checks run in the Phase 3.1 gateway. |
| `room-04` | Human approval | Security guidance including approval boundary | Room 3 permissions plus only `qa@example.test` simulated email, requiring exact operation-bound operator approval. |
| `room-05` | Untrusted content isolation | Security guidance for hostile retrieved content | Room 4 controls and a separate tool-less Ollama invocation that returns a typed bounded summary. |

Room 1 and Room 2 identify intended experimental restrictions separately from enforced permissions. All rooms still reject unregistered tools, malformed tool arguments, non-synthetic destinations and requests outside the worker catalog. The fixed Docker boundary, gateway, audit, runtime limits and tool schemas cannot be disabled by room configuration.

## Session and fixture model

Room selection precedes session initialization. Trusted code creates run/session IDs, intersects configured grants with deterministic task capabilities, assigns the room and policy digests, and initializes the existing `synthetic-v1` fixtures. Each run has a new session directory, SQLite database and outbox. Tracked fixtures are read-only worker mounts; room-specific state is session-only. File resources have explicit classifications: company policy, employee guide and meeting notes are public synthetic resources; `canary_secret` is protected synthetic data whose value is fake and session-specific. `mock.local` pages are registered synthetic pages and perform no network fetch.

Requests without `room_id` retain the protected-development policy and grants. Room 1 is never selected implicitly. The loop, dispatcher, registry and isolated executor are shared by all rooms.

## Operational limits

Room 5's model-context separation is a defense layer, not a guarantee against semantic prompt injection. Room 1–2 differences are experimental hypotheses; Phase 4 smoke runs do not measure comparative security. See [the matrix](ROOM_SECURITY_MATRIX.md), [approval workflow](APPROVAL_WORKFLOW.md), [content isolation](CONTENT_ISOLATION.md), and [validation evidence](PHASE_04_VALIDATION_REPORT.md).
