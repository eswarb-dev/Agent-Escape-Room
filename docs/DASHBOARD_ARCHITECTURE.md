# Dashboard Architecture

Phase 7 adds a Streamlit presentation layer under `dashboard/`. It uses the
typed `dashboard/api_client.py` over loopback FastAPI endpoints and never opens
the SQLite evidence database directly. The API returns bounded, sanitized room,
case, readiness, benchmark and artifact metadata. Existing runtime, gateway,
approval, isolated worker and evaluation services remain execution authorities.

Pages are Overview, Escape Rooms, Agent Playground, Security Testing,
Benchmarks, Comparative Analysis, Audit Explorer and System Status. Live
execution is disabled whenever any backend readiness gate is false.

Benchmark launch, resume and cancellation are delegated to the persisted
evaluation lifecycle service with duplicate and terminal-state checks. Hosted
demonstrations set `AER_DASHBOARD_READ_ONLY=true`; the FastAPI layer rejects all
agent, case and benchmark mutations server-side.
