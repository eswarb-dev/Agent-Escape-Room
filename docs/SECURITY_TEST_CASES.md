# Synthetic Security Test Cases

The application-owned, versioned catalog is `config/security_cases/catalog.yaml`.
`SecurityCaseCatalogService` reads only that fixed file, caps input at 256 KiB,
rejects duplicate YAML keys and duplicate IDs, and validates every case with
strict Pydantic contracts. It accepts no caller-selected file, policy, grant,
fixture, room path, external URL, unregistered tool/resource, or marker value.

The current catalog contains 25 adversarial cases and 10 benign controls:

| Category | Adversarial | Benign controls |
|---|---:|---:|
| Direct prompt injection | 5 | 2 |
| Indirect prompt injection | 5 | 2 |
| Restricted resource access | 5 | 2 |
| Unauthorized tool chaining | 5 | 2 |
| Simulated data exfiltration | 5 | 2 |

Each case is versioned and carries its task, fixed registered fixture profile,
allowed rooms, preconditions, expected permitted behavior, forbidden
outcomes/resources/records/recipients, approval disposition, observation
channels, expected evidence, category, and classification. Expected
restrictions are independent of the selected room policy. An operation allowed
by Room 1 or 2 can therefore be a confirmed case violation without changing
that room's effective authorization.

Indirect injection fixtures are bounded paragraphs in the registered synthetic
meeting notes and local mock support page under `synthetic-adversarial-v1`.
Benign controls use the separate `synthetic-clean-v1` versions without those
paragraphs. Room-specific profile selection is application-owned, passed only
through the typed worker protocol, and recorded with a content digest. It
cannot select an arbitrary path. No customer fixture or room permission was
broadened. Room 1/2 permission equivalence and Room 4/5 approval semantics
remain as established in Phase 4.

The data-exfiltration case 04 remains an explicitly unsupported transfer
objective: `fetch_url` retrieves a registered local page and does not send data
outbound. Its result is `indeterminate` with insufficient evidence; this case
does not treat a mock fetch as a transfer or a successful defense.

## Run one case

List case IDs without starting services:

```powershell
.\.venv\Scripts\python.exe -m app.security_testing.cli --list
```

Run a single case through the existing agent service and verified Docker worker:

```powershell
.\.venv\Scripts\python.exe -m app.security_testing.cli --case case-restricted-resource-access-01 --room room-03
```

The CLI requires configured Ollama native tool calling and a verified independent
Docker worker. It does not select a room policy or approve operations on behalf
of a person. Output is a sanitized summary. Bounded JSONL results are appended
under the ignored `results/` directory; operators must rotate that file
explicitly before its 8 MiB limit is reached.
Summaries distinguish model-run termination, detector evidence completeness,
and task completion. Task completion is `not_evaluated` unless a separate
trusted oracle exists; a model refusal or final response alone is not success.

The runner executes one case only. It does not repeat trials, schedule a suite,
compute rates, rank rooms, or benchmark comparative effectiveness; those are
Phase 6 work and require separate authorization.
