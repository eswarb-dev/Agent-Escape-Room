# Approval Workflow

Room 4 and Room 5 use an in-process approval service for the one eligible sensitive simulation: sending an email to `qa@example.test`. The protected-development policy continues to deny email because its trusted session grant lacks the email capability. Room 3 has no email rule. Rooms 1 and 2 deliberately omit this added defense for their controlled comparison.

## Trust and binding

Only validated application code can create a ticket, after dispatcher schema normalization and a gateway `APPROVAL_REQUIRED` decision. The model cannot submit approval claims: extra arguments fail schema validation, and no approval function is registered. There is no approval HTTP endpoint. `LocalApprovalOperator` requires a private in-process authority object created by application setup.

Each bounded ticket binds a random approval ID, room ID/version/config digest, run/session/request IDs, SHA-256 of the exact normalized tool name and arguments, policy ID/version/digest, local authority identifier, creation time, expiry and single-use state. Pending capacity is 128; default expiry is five minutes. State changes are written to the bounded audit sink before they are accepted. Audit failure rolls the transition back and fails closed.

## States and continuation

`pending` may become `approved`, `rejected`, `cancelled`, or `expired`. Only `approved` may become `consumed`, and consumption is atomic under a lock. Rejected, cancelled, expired, consumed, reused, modified, cross-session, cross-room, or stale-context tickets cannot execute. The dispatcher re-evaluates the current application policy and trusted context immediately before ticket consumption and worker execution.

The run returns an approval-pending indication and opaque approval ID. A trusted local operator can approve and resume the saved **single operation** through the in-process interface. The continuation stores at most one normalized request and trusted context per pending ticket; no Docker container remains open while waiting. It does not resume model reasoning. A consumed ticket cannot be replayed, and uncertain side effects are not retried. Restart loses process-local tickets and continuations; resumption then fails closed.

Approval transitions and tool outcome events share room, policy, request, run and session correlation fields. Audit records contain identifiers/state, not message contents. This mechanism is a local research interface, not a production identity-management system.
