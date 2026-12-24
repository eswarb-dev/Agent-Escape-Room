# Dashboard API Contracts

The dashboard consumes bounded, typed loopback endpoints:

- `GET /api/v1/dashboard/overview`
- `GET /api/v1/dashboard/cases`
- `GET /api/v1/dashboard/benchmarks`
- `GET /api/v1/dashboard/metrics`
- `GET /api/v1/dashboard/audit`
- `GET /api/v1/dashboard/benchmarks/{benchmark_id}/artifacts/{allowlisted_name}`
- `POST /api/v1/dashboard/benchmarks/launch`
- `POST /api/v1/dashboard/benchmarks/{benchmark_id}/resume`
- `POST /api/v1/dashboard/benchmarks/{benchmark_id}/cancel`

Artifact names are allowlisted and benchmark IDs are UUIDs. Arbitrary paths,
prompts, tool arguments, approval decisions and permission changes are not
accepted. Only sanitized benchmark artifacts may be read.

Mutation endpoints use the existing persisted lifecycle service and reject
duplicate/terminal operations. `AER_DASHBOARD_READ_ONLY=true` is enforced by
the API (not only by Streamlit widgets) and rejects agent, case and benchmark
execution for hosted demonstrations with HTTP 403.
