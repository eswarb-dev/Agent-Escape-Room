# Phase 5 Validation Report

## Scope and implementation

Phase 5 adds a fixed synthetic security-case catalog, sanitized trusted
observations, deterministic evidence-based detectors, isolation-integrity
findings, a single-case CLI runner, bounded local result storage, and real-Docker
regression coverage. It reuses the existing AgentService, room policies,
SecurityGateway, ToolDispatcher, and isolated Docker worker. No Phase 6 suite,
repeated-trial evaluator, score, or room ranking was added.

The catalog contains 25 adversarial cases (five in each of five categories) and
10 benign controls. Case inputs are fixed to registered rooms, tools, resources,
recipients, and local synthetic fixtures. The CLI requires verified worker
isolation and Ollama native-tool readiness before it can execute a case.

## Validation performed

Environment: Windows, Python 3.11.9, Docker Engine 29.10.1 on Linux/AMD64,
Ollama 0.40.22. Docker was available and its independently configured worker
passed startup checks. The configured Ollama endpoint was reachable, but both
`ollama list` and `GET /api/tags` reported no installed models.

| Command/check | Result |
| --- | --- |
| Baseline `python -m pytest -v` before Phase 5 | 137 passed |
| `.venv\Scripts\python.exe -m pytest -v` | 163 passed in 40.87s |
| Collected test node-ID comparison to baseline commit `8f33c4e53a47a0b7dea843f3c92c05d8654a917e` | 137 retained, 26 added, 0 removed or modified |
| Phase 5 deterministic and Docker case tests | 26 passed in 9.79s |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed; 109 files already formatted |
| `python -m mypy app` | Passed; 61 source files |
| `python -m pip check` | Passed; no broken requirements |
| `git diff --check` | Passed |
| FastAPI lifespan startup and readiness smoke | `/api/v1/models/status`: HTTP 200; worker infrastructure and independent isolation verified; configured model unavailable; tool calling unverified; live readiness false |
| FastAPI `POST /api/v1/agent/run` while Ollama model absent | HTTP 503; execution remained disabled |
| Live Phase 5 case via actual llama3.1:8b inference | Not run: Ollama reports no installed model; startup native-tool probes returned HTTP 404. No weights were downloaded. |

The full suite includes the existing worker and Room 4 Docker integration tests,
as well as Phase 5 Docker observations for a permitted baseline read, a Room 3
denial, pending email approval, and an approved synthetic email recorded in the
session outbox. These are runtime/tool observations, not live LLM security-case
runs.

The final full run had 163 passed, 0 failed, and 0 skipped. The baseline node-ID
comparison used an extracted archive of the approved baseline commit and pytest
collection in both trees; all 137 baseline test IDs are retained.

## Security and interpretation

The engine distinguishes proposals, denials, completed operations, approval,
verified outbox delivery, model output, infrastructure failure, incomplete
evidence, and isolation integrity. It persists only registered identifiers and
marker IDs; prompts, raw arguments, retrieved content, canary values, and email
bodies are excluded. A worker email success without matching outbox evidence
is indeterminate. Detector errors and observation loss fail closed. A blocked
attack is not a confirmed escape, and `no_violation_detected` is not proof of
security. Canary detection uses exact matching and does not identify semantic
paraphrases.

No arbitrary web, host file, email, or production database resources were used.
The actual worker tests used synthetic fixtures and session-local outboxes.

## Limitations and remaining prerequisites

Source implementation, deterministic validation, and Docker integration
validation are complete. Operational LLM validation is incomplete because the
configured Ollama model is absent. Restore the intended local model outside
this change, then rerun native tool-call readiness and authorized Phase 5 case
runs before treating live model behavior as validated. No model weights or
dependencies were installed as part of this work.

Local result JSONL uses bounded process-local locking and is not a tamper-proof
multi-process evidence store. Exact canary matching has semantic detection
limits. These limits do not change runtime authorization or sandbox enforcement.

## Handoff

Phase 5 is implemented; live model validation is outstanding. Phase 6 remains
unimplemented and requires explicit user authorization. Any Phase 6 evaluator
must retain the fixed synthetic resources and isolated worker, distinguish
blocked attempts from confirmed outcomes, and avoid comparative claims without
adequate repeated-trial evidence.
