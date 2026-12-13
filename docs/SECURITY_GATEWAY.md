# Security Gateway

Phase 3 adds the authorization boundary to the existing runtime:

```text
AgentExecutionLoop → ToolDispatcher → SecurityGateway → IsolatedToolExecutor → Docker worker → synthetic tool
```

The dispatcher resolves the registered tool, audits unknown or malformed proposals, validates argument size and the tool's Pydantic schema, then asks the gateway to authorize the typed request against the immutable application-owned execution context and loaded policy. The gateway must record the decision before dispatch continues. Only `ALLOW` reaches the executor. `DENY`, `APPROVAL_REQUIRED`, unresolved policy, and audit failures do not execute. Worker isolation remains an independent requirement.

## Trusted context

`SessionStore` creates a fresh run and session identity and attaches the policy identifier, version and SHA-256 digest. A deterministic selector grants only low-risk document, synthetic customer, and mock page capabilities for explicit task terms. It does not grant email permission from user wording. Clients and model calls cannot supply context fields. Policy digest and version are checked again at authorization time.

## Decisions and reason codes

`AuthorizationResult` contains decision ID/time, policy ID/version, run/session/request/tool IDs, outcome and stable reason code. Outcomes are `allow`, `deny`, and `approval_required`. Current reasons include `authorized`, `unknown_tool`, `invalid_arguments`, `missing_policy`, `invalid_policy`, `tool_not_permitted`, `resource_not_permitted`, `recipient_not_permitted`, `destination_not_permitted`, `database_operation_not_permitted`, `task_scope_violation`, `approval_required`, and `internal_authorization_failure`.

Database collection listing is allowed only when the active rule covers every registered synthetic customer row. A single-record lookup must name a permitted record. SQL remains fixed and parameterized in the existing tool.

## Audit

Authorization and execution events use the existing typed `AuditEvent` contract. Production authorization events append to `logs/authorization.jsonl` through a thread-safe sink with an 8 MiB bound; capacity or write errors fail closed before execution. Events contain identifiers, decision/reason, policy version, execution status and duration, but not prompts or raw tool arguments. These local records are not cryptographically tamper-proof. The host controls the log file and deployment must provision/rotate it safely.

## Approval boundary

Synthetic email is classified sensitive and requires approval. Phase 3 has no approval UI or endpoint, so the outcome remains `APPROVAL_REQUIRED` and the worker is not invoked. The Phase 4+ contract must bind approval to the run, session, exact operation/request digest, policy version, expiry and single-use state. Model-supplied approval claims are never accepted.

## Fail-closed behavior and limits

Missing/invalid YAML, identity or digest mismatch, unsupported permission, authorization errors, or mandatory audit errors block execution. API readiness includes policy availability and the existing worker/model checks. Local JSONL append locking is process-local; deployments with multiple processes should move to a transactional shared audit store before scaling. Local Windows validation in this Phase 3 session could not reach the Docker Linux engine or a running Ollama model, so Phase 3 operational acceptance remains incomplete pending the actual six Docker tests and live authorized runs.

## Phase 4 handoff

Keep the hard runtime boundary independent of room policy. Add room-specific policy selection only through trusted application configuration, preserve deny-by-default semantics, and add approval workflow only with host-owned operation-bound tickets. Do not expose arbitrary policy paths or a security-disable switch.
