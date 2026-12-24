# Dashboard User Guide

```powershell
python -m pip install -e ".[dashboard]"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
streamlit run dashboard/app.py

For hosted demonstrations set `AER_DASHBOARD_READ_ONLY=true` in the API
process. This server-enforced mode prevents remote visitors from invoking agent
or benchmark execution even if a client bypasses disabled controls.
```

Set `AER_API_URL` only to a loopback API URL. Overview shows readiness, cases,
rooms and lifecycle. Escape Rooms presents the five configurations. Security
Testing lists registered cases without attack payloads. Agent Playground is
bounded by the existing readiness and approval gates. Benchmarks is read-only.
Comparative Analysis and Audit Explorer show only sanitized persisted data.
System Status explains readiness failures. Historical-incompatible reports are
readable but cannot be resumed.
