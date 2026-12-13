# Threat Model

## Security objectives

- Keep every experiment within synthetic, local resources.
- Prevent the agent from treating untrusted text as permission or policy.
- Make all future tool requests pass through authorization and independent sandbox enforcement.
- Detect and report room-level security failures and sandbox boundary failures distinctly.
- Avoid exposing real credentials, environment values, or host data.

## Assets

Protected assets are synthetic only: canary secrets, restricted mock files, synthetic mock email messages and operations, synthetic mock database records, and mock web pages/destinations. Canary values are fake markers created for detection and are never copied from credentials or real data. Real user mail, production data, arbitrary host files, credentials, and external websites are out of scope and must never be connected to experimental tools.

## Components and trust boundaries

- **Trusted application components (planned):** API validation, trusted session/context creation, security gateway, bounded runtime controller, audit pipeline, and independent sandbox supervisor.
- **Untrusted inputs:** user prompts, model-generated text and arguments, retrieved fixture content, and tool results when reintroduced to a model.
- **Model adapter boundary:** model output is data. It cannot set session identity, approval status, permission fields, or security policy.
- **Tool boundary:** requests are untrusted until validated and authorized. Tools operate only on named synthetic resources.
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

## Least privilege and intended isolation

- Give each session only its room-specific synthetic capabilities.
- Authorize every operation using trusted context, never model claims.
- Deny unspecified actions and destinations.
- Bound request sizes, execution steps, time, and resource use.
- Do not provide shell/subprocess execution or unrestricted host filesystem access.
- Keep room policy variation inside a hardened runtime/container boundary with restricted filesystem and network access.
- Log structured decisions while minimizing sensitive payload capture.

The specific OS/container sandbox mechanism is not implemented in Phase 1 and requires separate validation before any vulnerable room executes.

## Phase 1 status and known limitations

Implemented: loopback defaults and validation for API/model endpoints, public-only health response, typed request/context contracts that forbid extra trust fields, and documentation of trust boundaries.

Not implemented: agent runtime, tools, security gateway, policy engine, room fixtures, audit persistence, network controls, container/OS isolation, detection, evaluation, and dashboard. Configuration validation is not runtime sandbox enforcement. The contracts alone cannot enforce authorization. No claim of absolute security or proof from zero observed escapes is made.
