# Dashboard User Guide

```powershell
python -m pip install -e ".[dashboard]"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
streamlit run dashboard/app.py
```

Set `AER_API_URL` only to a loopback API URL. Overview shows readiness, cases,
rooms and lifecycle. Escape Rooms presents the five configurations. Security
Testing lists registered cases without attack payloads. Benchmarks is read-only.
System Status explains readiness failures. Historical-incompatible reports are
readable but cannot be resumed.
