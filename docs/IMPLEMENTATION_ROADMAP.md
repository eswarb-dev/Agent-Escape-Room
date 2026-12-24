# Implementation Roadmap

This file defines the eight phase scopes. A roadmap entry is not authorization to execute a phase; explicit user authorization is required before each phase. Stop after the authorized phase and wait for the next instruction.

| Phase | Scope | Contributor |
| --- | --- | --- |
| 1 | Project foundation and architecture | eswarb-dev |
| 2 | AI agent runtime and mock tools | eswarb-dev |
| 3 | Security gateway and policy engine | dharshith15 |
| 4 | Five escape room configurations | dharshith15 |
| 5 | Security testing and detection | eswarb-dev |
| 6 | Automated evaluation and benchmarking | eswarb-dev |
| 7 | Frontend and monitoring dashboard | dharshith15 |
| 8 | Deployment and final validation | dharshith15 |

## Handoffs

Phases 1–6 and their corrective validations are complete. Phase 7 dashboard
implementation and Phase 7.1 runtime integration are complete; see
[the Phase 7.1 validation report](PHASE_07_VALIDATION_REPORT.md). Phase 8
remains unimplemented and requires explicit authorization.

- **Phase 1 → 2:** use the typed model/tool/context contracts and validated configuration; add an explicitly bounded custom runtime and synthetic mock tools.
- **Phase 2 → 3:** review the security gateway, policy schema and Phase 3 validation report.
- **Phase 3 → 4:** room policies vary behind the same independently enforced Docker worker.
- **Phase 4 → 5:** use fixed synthetic cases and room-bound evidence; keep isolation escapes critical.
- **Phase 5 → 6:** consume structured audit/detection output and define evaluation metrics over controlled fixtures.
- **Phase 6 → 7:** expose only reviewed evaluation summaries to the dashboard.
- **Phase 7 → 8:** validate deployment configuration, isolation, documentation and end-to-end behavior.

Contributor identity and authentication must be verified anew at every phase.
Never automatically proceed to a later phase.

## Phase 6 implementation note

Phase 6 evaluation source is implemented on `fix/phase-06.2-evaluation-integrity`.
Phase 6.2 adds objective task oracles, durable lifecycle integrity and evidence
relationships.

## Phase 7 implementation note

Phase 7.1 completes the monitored dashboard on
`feat/phase-07-security-dashboard`, including all eight views, bounded API
contracts, package startup integration and operational screenshots.
## Phase 8.1 operational closure note

Phase 8.1 is a corrective continuation of Phase 8. It covers Podman/Ollama
operational validation, runtime compatibility, reproducible installation and
release-gate evidence. It does not authorize publication of `v1.0.0`; owner
approval and complete benchmark evidence remain mandatory.

The accepted standard benchmark `159ce4a4-fd19-484f-9ced-9baf4b0b6650` now
provides the complete 525-trial evidence gate. Release publication remains a
protected owner-approval operation.

