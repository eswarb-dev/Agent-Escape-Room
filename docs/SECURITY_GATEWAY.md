# Security Gateway

Phase 3 adds the authorization boundary to the existing runtime:

```text
AgentExecutionLoop → ToolDispatcher → SecurityGateway → IsolatedToolExecutor → Docker worker → synthetic tool
```

The dispatcher resolves the registered tool, audits unknown or malformed proposals, validates argument size and the tool's Pydantic schema, then asks the gateway to authorize the typed request against the immutable application-owned execution context and loaded policy. The gateway must record the decision before dispatch continues. Only `ALLOW` reaches the executor. `DENY`, `APPROVAL_REQUIRED`, unresolved policy, and audit failures do not execute. Worker isolation remains an independent requirement.

## Trusted context

`SessionStore` creates a fresh run and session identity and attaches the policy identifier, version and SHA-256 digest. Trusted session grants are server-owned and exclude email. A deterministic word-token selector can narrow those grants to document, synthetic customer, and mock page capabilities for explicit task terms; the resulting task set is intersected with session grants. User text therefore cannot add authority. Clients and model calls cannot supply context fields. Policy digest and version are checked again at authorization time. Dispatcher serialization creates an independent argument snapshot; schema validation, authorization and executor arguments all derive from that same snapshot.

## Decisions and reason codes

`AuthorizationResult` contains decision ID/time, policy and room identity/version/digest, run/session/request/tool IDs, outcome and stable reason code. Outcomes are `allow`, `deny`, and `approval_required`. Current reasons include `authorized`, `unknown_tool`, `invalid_arguments`, `missing_policy`, `invalid_policy`, `tool_not_permitted`, `resource_not_permitted`, `recipient_not_permitted`, `destination_not_permitted`, `database_operation_not_permitted`, `task_scope_violation`, `approval_required`, and `internal_authorization_failure`.

Database collection listing is allowed only when the active rule covers every registered synthetic customer row. A single-record lookup must name a permitted record. SQL remains fixed and parameterized in the existing tool.

## Audit

Authorization and execution events use the existing typed `AuditEvent` contract. Production authorization events append to `logs/authorization.jsonl` through a thread-safe, per-process sink with an 8 MiB bound; appends flush and fsync. Capacity or write errors fail closed before execution. Events correlate through request/run/session IDs and contain decision/reason, policy version, execution status and duration, but not prompts or raw tool arguments. A failure to write the post-execution outcome records a distinct `audit_outcome_unavailable` termination that reports a known successful operation as completed-but-unlogged and stops the run, preventing retries. A timeout remains indeterminate and is not retried automatically. These local records are not cryptographically tamper-proof. Rotation is operator-managed: stop writers, archive/copy the log without deleting history, create a new empty file, and restart. Multi-process deployments need a shared transactional sink or cross-process lock before scaling.

## Approval boundary

The protected-development policy continues to require approval for email while its production session grant omits the email capability, so production sends remain denied. Rooms 1–2 intentionally grant registered synthetic email without approval for their controlled comparison. Room 3 has no email permission. Rooms 4–5 return a pending approval record only after policy, capability, recipient and schema checks succeed. The ticket binds room/config digest, run/session/request, normalized operation digest, policy ID/version/digest, authority, timestamps and single-use state. An in-process local operator capability approves, rejects or cancels; no unauthenticated endpoint exists. Resume dispatch revalidates the live gateway decision then atomically consumes the ticket before opening a worker. The bounded continuation contains only that operation and does not hold a container open or resume model execution. No retry follows uncertain side effects. See [Approval Workflow](APPROVAL_WORKFLOW.md).

Approval tickets and continuations are process-local, capped at 128, and expire after five minutes by default. Restart loses them and causes resume to fail closed. A local operator interface is a Python in-process boundary; there is no frontend approval widget in Phase 4.

## Fail-closed behavior and limits

Missing/invalid YAML, duplicate YAML keys, identity or digest mismatch, unsupported permission, authorization errors, or mandatory audit errors block execution. API readiness includes policy availability and the existing worker/model checks. Startup model verification has a separate configurable 180 second deadline (bounded 30–300 seconds); normal inference remains bounded by `AER_MODEL_REQUEST_TIMEOUT_SECONDS` (30 seconds by default), overall runs by the agent deadline, and each tool by its tool deadline. Phase 3.1 and Phase 4 operational validation started the existing local services, confirmed live readiness, executed all six original Docker tests and benign room runs, and verified worker cleanup; see the linked validation reports.

## Phase 4 handoff

Room policy variation, hard runtime boundary, and operation-bound approval are implemented. Phase 5 may add controlled adversarial fixtures and detection without changing room permissions implicitly or weakening worker isolation. Do not expose arbitrary policy paths or a security-disable switch.
