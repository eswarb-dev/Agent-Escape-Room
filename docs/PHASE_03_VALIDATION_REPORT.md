# Phase 3 Validation Report

## Source and deterministic validation

- Starting baseline recorded in the authorized request: `09009225c316d4c8330f84a024ea854e252c22d2`; 84 tests passed before Phase 3 edits.
- `python -m pytest -v`: 97 passed, 6 skipped, 0 failed. All 84 baseline tests remain passing; 13 new policy/API/audit checks were added. Two pre-existing Pydantic protected namespace warnings remain.
- `python -m pytest tests/test_worker_docker.py -v`: 6 skipped because the Docker Linux engine endpoint and built worker image were unavailable to this process. No integration result is inferred from the skips.
- `python -m ruff check .`: passed.
- `python -m ruff format --check .`: passed.
- `python -m mypy app`: passed, 42 source files.
- `python -m pip check`: nonzero due to unrelated packages installed in the shared Python environment (`college-timetable-scheduler`, `streamlit`, `ultralytics-platform`) requiring versions different from those installed for this project. No dependencies were installed or changed for Phase 3.
- `git diff --check`: passed.

## Runtime observations

- `docker info --format '{{.OSType}}'` failed: Docker Desktop's Linux engine named pipe was missing (`dockerDesktopLinuxEngine`).
- `ollama list` found no model rows and launched the desktop process; the process started by this validation was stopped afterward. No model download or live inference was performed.
- Uvicorn startup smoke on `127.0.0.1:8877`: `/health` returned HTTP 200; model status returned HTTP 200 with `policy_available=true`, `worker_isolation_verified=false`, and `live_execution_ready=false`; `/api/v1/agent/run` returned HTTP 503. Uvicorn was stopped after the check.
- Denial executor-spy tests prove restricted/approval-required operations do not reach the executor. Runtime Docker worker outcome and live model authorization were not exercised.

## Operational acceptance status

Phase 3 source implementation and deterministic validation are complete. Phase 3 operational acceptance is **pending** until all six actual Docker integration tests and live benign authorized Ollama runs pass in an environment with the verified engine, worker image, and configured model. Prior Phase 2.2 evidence remains historical and is not used as Phase 3 evidence.
