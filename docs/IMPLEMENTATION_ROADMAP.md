# Implementation Roadmap

This file defines the eight phase scopes. A roadmap entry is not authorization to execute a phase; explicit user authorization is required before each phase. Stop after the authorized phase and wait for the next instruction.

| Phase | Scope | Contributor |
|---|---|---|
| 1 | Project foundation and architecture | eswarb-dev |
| 2 | AI agent runtime and mock tools | eswarb-dev |
| 3 | Security gateway and policy engine | dharshith15 |
| 4 | Five escape room configurations | dharshith15 |
| 5 | Security testing and detection | monicasenthil28 |
| 6 | Automated evaluation and benchmarking | monicasenthil28 |
| 7 | Frontend and monitoring dashboard | iamabhishek04 |
| 8 | Deployment and final validation | iamabhishek04 |

## Handoffs

Phase 2.1 is a correction within Phase 2: worker source, readiness gates and
regression tests are implemented. Phase 2.2 verified Docker and Ollama operation;
see [the validation report](PHASE_02_VALIDATION_REPORT.md) and
[worker operations](WORKER_OPERATIONS.md). Phase 3 source implementation is complete, but its current live-infrastructure acceptance remains pending and requires review. Phases 4–8 remain unimplemented and require explicit authorization.

- **Phase 1 → 2:** use the typed model/tool/context contracts and validated configuration; add an explicitly bounded custom runtime and synthetic mock tools. Keep model access separate from tool networking. Do not represent configured paths as sandbox enforcement.
- **Phase 2 → 3:** implemented in source. Review `SECURITY_GATEWAY.md` and `POLICY_SCHEMA.md`; confirm six Docker integration tests and live authorized Ollama runs in an environment where Docker/Ollama are reachable before claiming operational acceptance.
- **Phase 3 → 4:** implement room variations only behind an independently enforced sandbox.
- **Phase 4 → 5:** use the five forbidden outcome classes and treat any isolation escape as a critical defect.
- **Phase 5 → 6:** consume structured audit/detection output and define evaluation metrics over controlled fixtures.
- **Phase 6 → 7:** expose only reviewed evaluation summaries to the dashboard.
- **Phase 7 → 8:** validate deployment configuration, isolation, documentation, and end-to-end behavior.

Contributor identity and authentication must be verified anew at every phase. Never automatically proceed to a later phase.
