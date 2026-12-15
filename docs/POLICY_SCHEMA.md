# Policy Schema

The application loads one trusted policy from `AER_POLICY_FILE` (default `config/policies/protected-development.yaml`). The API does not accept policy paths. YAML is parsed with a `SafeLoader` subclass that rejects duplicate mapping keys, capped at 32 KiB, validated as a strict Pydantic model, and restricted to registered tool/resource catalogs. The active content digest is attached to trusted session context.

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

See [Security Gateway](SECURITY_GATEWAY.md) for decision, audit and failure behavior.
