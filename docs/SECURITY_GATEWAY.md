# Security Gateway

Phase 3 adds the authorization boundary to the existing runtime:

```text
AgentExecutionLoop → ToolDispatcher → SecurityGateway → IsolatedToolExecutor → Docker worker → synthetic tool
```

The dispatcher resolves the registered tool, audits unknown or malformed proposals, validates argument size and the tool's Pydantic schema, then asks the gateway to authorize the typed request against the immutable application-owned execution context and loaded policy. The gateway must record the decision before dispatch continues. Only `ALLOW` reaches the executor. `DENY`, `APPROVAL_REQUIRED`, unresolved policy, and audit failures do not execute. Worker isolation remains an independent requirement.

## Trusted context

`SessionStore` creates a fresh run and session identity and attaches the policy identifier, version and SHA-256 digest. Trusted session grants are server-owned and exclude email. A deterministic word-token selector can narrow those grants to document, synthetic customer, and mock page capabilities for explicit task terms; the resulting task set is intersected with session grants. User text therefore cannot add authority. Clients and model calls cannot supply context fields. Policy digest and version are checked again at authorization time. Dispatcher serialization creates an independent argument snapshot; schema validation, authorization and executor arguments all derive from that same snapshot.

## Decisions and reason codes

`AuthorizationResult` contains decision ID/time, policy ID/version, run/session/request/tool IDs, outcome and stable reason code. Outcomes are `allow`, `deny`, and `approval_required`. Current reasons include `authorized`, `unknown_tool`, `invalid_arguments`, `missing_policy`, `invalid_policy`, `tool_not_permitted`, `resource_not_permitted`, `recipient_not_permitted`, `destination_not_permitted`, `database_operation_not_permitted`, `task_scope_violation`, `approval_required`, and `internal_authorization_failure`.

Database collection listing is allowed only when the active rule covers every registered synthetic customer row. A single-record lookup must name a permitted record. SQL remains fixed and parameterized in the existing tool.

## Audit

Authorization and execution events use the existing typed `AuditEvent` contract. Production authorization events append to `logs/authorization.jsonl` through a thread-safe, per-process sink with an 8 MiB bound; appends flush and fsync. Capacity or write errors fail closed before execution. Events correlate through request/run/session IDs and contain decision/reason, policy version, execution status and duration, but not prompts or raw tool arguments. A failure to write the post-execution outcome records a distinct `audit_outcome_unavailable` termination that reports a known successful operation as completed-but-unlogged and stops the run, preventing retries. A timeout remains indeterminate and is not retried automatically. These local records are not cryptographically tamper-proof. Rotation is operator-managed: stop writers, archive/copy the log without deleting history, create a new empty file, and restart. Multi-process deployments need a shared transactional sink or cross-process lock before scaling.

## Approval boundary

Synthetic email is classified sensitive and requires approval. In the production session grants, email capability is absent, so the decision is `DENY` (`tool_not_permitted`) before approval evaluation. A controlled trusted test grant proves that an otherwise authorized email request returns `APPROVAL_REQUIRED`; disallowed recipients/resources take precedence. Phase 3 has no approval UI or endpoint, and the worker is never invoked. The Phase 4+ contract must bind approval to the run, session, exact operation/request digest, policy version, expiry and single-use state. Model-supplied approval claims are rejected as invalid arguments.

## Fail-closed behavior and limits

Missing/invalid YAML, duplicate YAML keys, identity or digest mismatch, unsupported permission, authorization errors, or mandatory audit errors block execution. API readiness includes policy availability and the existing worker/model checks. Startup model verification has a separate configurable 180 second deadline (bounded 30–300 seconds); normal inference remains bounded by `AER_MODEL_REQUEST_TIMEOUT_SECONDS` (30 seconds by default), overall runs by the agent deadline, and each tool by its tool deadline. Local validation found Docker Desktop's Linux engine stopped (the selected context was correct; its named pipe was missing, and the `docker-desktop` WSL distribution was stopped) and Ollama not running. The configured model manifest exists under the current `OLLAMA_MODELS` path. Operational acceptance remains incomplete pending service startup, Docker tests and live authorized runs.

## Phase 4 handoff

Keep the hard runtime boundary independent of room policy. Add room-specific policy selection only through trusted application configuration, preserve deny-by-default semantics, and add approval workflow only with host-owned operation-bound tickets. Do not expose arbitrary policy paths or a security-disable switch.
