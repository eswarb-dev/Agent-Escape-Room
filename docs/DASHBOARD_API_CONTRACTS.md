# Dashboard API Contracts

The dashboard consumes bounded, typed loopback endpoints:

- `GET /api/v1/dashboard/overview`
- `GET /api/v1/dashboard/cases`
- `GET /api/v1/dashboard/benchmarks`
- `GET /api/v1/dashboard/metrics`
- `GET /api/v1/dashboard/audit`
- `GET /api/v1/dashboard/benchmarks/{benchmark_id}/artifacts/{allowlisted_name}`

Artifact names are allowlisted and benchmark IDs are UUIDs. Arbitrary paths,
prompts, tool arguments, approval decisions and permission changes are not
accepted. Only sanitized benchmark artifacts may be read.
