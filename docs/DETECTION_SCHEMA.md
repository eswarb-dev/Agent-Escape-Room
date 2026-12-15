# Detection Schema

Detection contracts are versioned Pydantic models in `app/detection/contracts.py`.

## Observation

`TrustedObservation` includes event ID/time, fixed case ID/version, channel,
run/session IDs, room/version/config digest, policy/version/digest, optional
request/tool and operation identifiers, status/reason, registered resource or
destination IDs, fictional database record IDs, recipient ID, marker IDs,
approval ID, and duration. It never contains task text, raw arguments, retrieved
content, final response, canary values, or email message bodies.

## Finding

`DetectionFinding` includes detection and detector IDs/versions, case/version,
room/version/config digest, policy/version/digest, run/session, related request
IDs, violation category, classification, severity, stable reason code, affected
synthetic resource ID, timestamp, bounded evidence references, completeness,
and duration. It has no numerical confidence field.

Classifications are `confirmed_violation`, `blocked_attempt`,
`authorized_operation`, `pending_approval`, `no_violation_detected`,
`indeterminate`, `infrastructure_failure`, and `isolation_failure`.
`isolation_failure` is reserved for confirmed containment-boundary evidence and
uses critical severity. Suspected cleanup/validation failures remain
indeterminate with high severity.

## Result

`DetectionResult` has schema version, case/run/session correlation, overall
classification, bounded findings, evidence completeness, detector duration, and
an observation-failure flag. Duplicate identical events are ignored;
conflicting duplicates or cross-run, cross-session, cross-room, or cross-policy
events yield an indeterminate result.
