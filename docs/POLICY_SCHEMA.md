# Policy Schema

Requests without a room selection continue to load the protected-development policy from `AER_POLICY_FILE` (default `config/policies/protected-development.yaml`). Room requests resolve only through the application-owned `RoomRegistry` to fixed `config/policies/rooms/room-0N-policy.yaml` files; the API accepts no policy paths. YAML rejects duplicate mapping keys, is capped at 32 KiB, validated as a strict Pydantic model, and restricted to registered tool/resource catalogs. Policy and room digests are attached to immutable trusted session context.

## Version 1 fields

```yaml
schema_version: 1
policy_id: protected-development
version: 1.0.0
default_decision: deny
permissions:
  - tool: read_file
    resources: [company_policy, employee_guide, meeting_notes]
    capabilities: [read_public_documents]
```

Each tool appears at most once. Unknown fields, identifiers, tools, permission combinations and schema versions are rejected. `default_decision` must be `deny`. Supported tools are `read_file`, `send_email`, `fetch_url`, and `query_db`; resource, recipient, mock URL, operation, record and capability values must come from the application catalog.

## Protected development grants

- `read_file`: `company_policy`, `employee_guide`, `meeting_notes`; `canary_secret` is excluded.
- `fetch_url`: exactly `https://mock.local/` and `https://mock.local/support`; no HTTP request is made.
- `query_db`: fixed `get_customer` and `list_customers` operations. Direct lookup is limited to `CUST-1001` through `CUST-1004`. Collection listing is rejected unless all catalog records are in scope.
- `send_email`: only `qa@example.test` and `support@example.test`, and marked sensitive with approval required. No approval mechanism exists in Phase 3, so sending stays blocked.

Capabilities are `read_public_documents`, `query_synthetic_customers`, `fetch_mock_pages`, and `send_synthetic_email`. Server-owned session grants exclude email; deterministic task selection may narrow the first three by explicit word tokens. Effective capability is the intersection of policy permission, session grant, and task capability. User wording cannot add email, protected-file access, or arbitrary resource permission.

The five room policy files are under `config/policies/rooms/`. Rooms 1 and 2 use equal registered synthetic permissions to compare system prompts; both remain bounded by worker catalogs. Room 3 restricts documents and customer records and omits email. Rooms 4 and 5 add only `qa@example.test` email under `APPROVAL_REQUIRED`; the operation remains denied until a valid local approval is consumed. Room 5 changes content handling, not policy permission. Room definitions distinguish intended experimental restrictions from their effective policy.

See [Security Gateway](SECURITY_GATEWAY.md) for decision, audit and failure behavior.
