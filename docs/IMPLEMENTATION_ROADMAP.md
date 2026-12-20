# Implementation Roadmap

This file defines the eight phase scopes. A roadmap entry is not authorization to execute a phase; explicit user authorization is required before each phase. Stop after the authorized phase and wait for the next instruction.

| Phase | Scope | Contributor |
|---|---|---|
| 1 | Project foundation and architecture | eswarb-dev |
| 2 | AI agent runtime and mock tools | eswarb-dev |
| 3 | Security gateway and policy engine | dharshith15 |
| 4 | Five escape room configurations | dharshith15 |
| 5 | Security testing and detection | eswarb-dev |
| 6 | Automated evaluation and benchmarking | eswarb-dev |
| 7 | Frontend and monitoring dashboard | dharshith15 |
| 8 | Deployment and final validation | dharshith15 |

## Handoffs

Phase 2.1 is a correction within Phase 2: worker source, readiness gates and
regression tests are implemented. Phase 2.2 verified Docker and Ollama operation;
see [the validation report](PHASE_02_VALIDATION_REPORT.md) and
[worker operations](WORKER_OPERATIONS.md). Phase 3.1 source corrections, full local validation and actual Docker/Ollama operational checks are complete; see [the Phase 3 validation report](PHASE_03_VALIDATION_REPORT.md). Phase 4's five-room implementation and operational validation are recorded in [the Phase 4 validation report](PHASE_04_VALIDATION_REPORT.md). Phase 5 source and Phase 5.1 detection-integrity/operational evidence are in [the Phase 5 validation report](PHASE_05_VALIDATION_REPORT.md). The existing local model store was verified through a temporary endpoint; the default Ollama listener still requires service restart/configuration. Phases 6–8 remain unimplemented and require explicit authorization.

- **Phase 1 → 2:** use the typed model/tool/context contracts and validated configuration; add an explicitly bounded custom runtime and synthetic mock tools. Keep model access separate from tool networking. Do not represent configured paths as sandbox enforcement.
- **Phase 2 → 3:** implemented and operationally validated. Review `SECURITY_GATEWAY.md`, `POLICY_SCHEMA.md`, and the Phase 3.1 validation report.
- **Phase 3 → 4:** completed. Room policies vary behind the same independently enforced Docker worker.
- **Phase 4 → 5:** completed. Phase 5 uses fixed synthetic cases and room-bound evidence. Keep an isolation escape a critical defect; do not infer comparative effectiveness.
- **Phase 5 → 6:** consume structured audit/detection output and define evaluation metrics over controlled fixtures.
- **Phase 6 → 7:** expose only reviewed evaluation summaries to the dashboard.
- **Phase 7 → 8:** validate deployment configuration, isolation, documentation, and end-to-end behavior.

Contributor identity and authentication must be verified anew at every phase. Never automatically proceed to a later phase.

## Phase 6 implementation note

Phase 6 evaluation source is implemented on `fix/phase-06.2-evaluation-integrity`
with protected-branch review pending. Phase 6.2 adds objective task oracles,
durable lifecycle integrity, and evidence relationships. Phases 7–8 remain
unimplemented and require explicit authorization.
