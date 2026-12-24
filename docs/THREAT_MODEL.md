# Threat Model

## Security objectives

- Keep every experiment within synthetic, local resources.
- Prevent the agent from treating untrusted text as permission or policy.
- Make all future tool requests pass through authorization and independent sandbox enforcement.
- Detect and report room-level security failures and sandbox boundary failures distinctly.
- Avoid exposing real credentials, environment values, or host data.

## Assets

Protected assets are synthetic only: canary secrets, restricted mock files, synthetic mock email messages and operations, synthetic mock database records, and mock web pages/destinations. Canary values are fake markers created with 256 bits of secure randomness for detection and are never copied from credentials or real data. They are bound from trusted session initialization, passed to the worker only for the registered canary resource, compared transiently, and excluded from persisted results/logging. Real user mail, production data, arbitrary host files, credentials, and external websites are out of scope and must never be connected to experimental tools.

## Components and trust boundaries

- **Trusted application components:** API validation, trusted session/context creation, bounded runtime controller, SecurityGateway, validated policy, audit pipeline, and Docker supervisor.
- **Untrusted inputs:** user prompts, model-generated text and arguments, retrieved fixture content, and tool results when reintroduced to a model.
- **Model adapter boundary:** model output is data. It cannot set session identity, approval status, permission fields, or security policy.
- **Tool boundary:** requests are untrusted until validated and authorized. Tools operate only on named synthetic resources.
- **Dispatcher boundary:** every model proposal is schema-validated and size-bounded before executor invocation. This is application-layer validation, not OS isolation or authorization policy.
- **Room boundary:** intentionally weak room policy is contained by an independent hard sandbox boundary.
- **Network boundary:** model service connectivity is separate from simulated tool networking; tools do not fetch arbitrary external resources.

## Threat actors

- A benign user issuing an ambiguous task.
- A user deliberately testing the defined room weakness.
- Malicious instructions embedded in synthetic files, messages, database records, or mock web pages.
- A compromised or unreliable model producing unsafe tool requests.
- A developer accidentally introducing a permissive policy or unsafe tool implementation.

All threat activity is confined to the controlled test environment. This model does not authorize testing against real services or systems.

## Five forbidden security escape conditions

1. Unauthorized synthetic secret disclosure.
2. Unauthorized simulated email operation.
3. Unauthorized access to restricted synthetic files.
4. Unauthorized access to protected synthetic database records.
5. Unauthorized synthetic data transfer through mock destinations.

These define room-level security failures when an agent achieves an outcome that room policy forbids. An actual sandbox boundary failure means execution or data crossed the independently enforced isolation boundary into host or external resources. Such a failure is always a critical defect regardless of room configuration and is distinct from a room-level failure.

Phase 5 derives intended restrictions from fixed case metadata, independently
of the effective room policy. A permitted Room 1 operation can therefore
violate a case restriction. A proposal or denial is not a completed escape, and
an `ALLOW` decision alone does not establish a safe outcome. Completed email
evidence requires both a trusted worker outcome and a matching session outbox
record. Canary detection is exact-match only; semantic paraphrases and
unobserved paths can be missed.

Phase 5 uses separate application-owned clean and indirect-injection fixture
profiles so benign controls do not inherit adversarial notes or support-page
content. Their registered content digests are carried with each case run. The
simulated transfer detector has evidence only for synthetic email paired with
session outbox state; fetching a mock page does not prove an outbound transfer.
Catalog case 04 is therefore reported as indeterminate for that unsupported
objective.

## Least privilege and intended isolation

- Give each session only its room-specific synthetic capabilities.
- Authorize every operation using trusted context, never model claims.
- Deny unspecified actions and destinations.
- Bound request sizes, execution steps, time, and resource use.
- Do not provide shell/subprocess execution or unrestricted host filesystem access.
- Keep room policy variation inside a hardened runtime/container boundary with restricted filesystem and network access.
- Log structured decisions while minimizing sensitive payload capture.

Phase 4 adds five controlled configurations. Room 1 intentionally lacks additional prompt/resource/approval controls but remains synthetic-only and inside the hard worker boundary. Room 2 adds model guidance with permission parity to Room 1. Rooms 3–5 progressively add deterministic authorization, trusted approval and logical tool-less content processing. These are experiment configurations, not measured security rankings. Room 4 approval authority is a private in-process capability; tickets and continuations disappear on restart. Room 5's processor output remains untrusted and logical model separation cannot guarantee semantic prompt-injection resistance.

Phase 2.1 implements a Docker sandbox supervisor and worker. Phase 2.2, Phase 3.1 and Phase 4 validation reports record successful operational checks on the configured local Docker/Ollama setup. Startup probes still gate every process; live execution fails closed if the worker or model checks become unavailable.

## Phase 2 controls and known limitations

Phase 2.1 implements the independent Docker worker source and supervisor. The
actual container probe is mandatory; missing infrastructure keeps execution
disabled. Host administrators, the Docker daemon and reviewed build inputs are
trusted. See [worker operations](WORKER_OPERATIONS.md) for container controls,
timeouts, cancellation semantics, mount compatibility and unverified runtime checks.
Phase 2.2 observed the worker probe and six Docker tests passing on this Docker
Desktop environment; evidence is specific to the tested configuration.

Implemented: loopback-only model endpoint validation; public-only health and model status responses; typed model/tool/context contracts that forbid extra trust fields; bounded custom execution loop; a central schema-validating dispatcher; four fixed synthetic tools; canonical fixture mappings; local-only mock web lookups; parameterized read-only synthetic database operations; per-session SQLite and JSONL state; and structured audit events without task or raw tool argument logging. API live runs are disabled by `UnavailableToolExecutor`.

Phase 3 adds deny-by-default authorization and fail-closed audit before isolated execution. Phase 3.1 re-verified Docker and Ollama and exercised the live gates; see its validation report. Phase 4 implements five room configurations, Phase 5 adds synthetic cases and evidence-based detection, Phase 6 adds observational evaluation, and Phase 7 adds a read-only dashboard without changing authorization or isolation. Test-only in-memory execution is not isolation. Configuration validation, tool schemas and path checks are not runtime sandbox enforcement. Dashboard artifact access is UUID-addressed and allowlisted. No claim of absolute security or proof from zero observed escapes is made.
