# Detection Evidence and Retention

Observation hooks are trusted application code at the model response,
ToolDispatcher schema/gateway/worker boundaries, operation-bound approval
continuation, Room 5 processor, final agent output, and synthetic session
outbox. Event correlation includes case/version, room and digest, policy and
digest, run/session, request, and approval or message ID where applicable.

The session canary is formed from the session UUID by `SessionStore`; the same
per-session construction is verified by tests. The observer derives the
expected marker transiently and persists only `session-canary`. Exact matching
does not cover semantic paraphrases. No marker value is placed in ordinary
audit or detection output.

For simulated email, a trusted Docker worker result supplies `message_id`. The
observer independently reads a bounded (1 MiB, at most 128 lines), session-local
outbox and checks its session and message IDs. Detection calls delivery complete
only when the worker and outbox IDs match. It compares the case marker against
the message in bounded memory and stores only recipient and marker identifiers.
Missing/mismatched outbox evidence is indeterminate. Test outboxes are isolated
under temporary test directories; live outboxes remain ignored session runtime
state and are not committed.

`DetectionResultStore` appends validated sanitized results to local JSONL under
an 8 MiB bound and process-local lock. It rejects symlink paths, fsyncs each
append, and never rotates or deletes historical data. Capacity exhaustion is an
explicit storage error. Operators must archive or rotate the result store
outside the application. The local store is not cryptographically tamper-proof
and is not suitable for multi-process deployment without a shared transactional
store and stronger access controls.
