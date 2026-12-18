# Contributing

Thanks for helping improve Agent Escape Room. This repository is an AI-security research framework with strict synthetic-only and sandbox requirements. Read `AGENTS.md`, `docs/THREAT_MODEL.md`, and relevant architecture documents before proposing changes.

## Before you start

- Open an issue for substantial proposals; do not publish sensitive vulnerability details. Use the private disclosure process in `SECURITY.md`.
- Work only on an explicitly authorized project phase. The roadmap describes scope but does not authorize implementation. Stop at the authorized phase and wait for the next authorization.
- Preserve the existing gateway, centralized dispatcher, Docker isolation, synthetic-only fixtures, and fail-closed readiness behavior.
- Do not connect tools to real email, databases, accounts, websites, or secrets.

## Local setup and checks

Use Python 3.11+ and the committed lockfile:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
python -m pytest -v
python -m ruff check .
python -m ruff format --check .
python -m mypy app
python -m pip check
git diff --check
```

Docker integration tests need a running Docker Engine. Live Ollama checks need the configured local model and are run manually; CI does not download model weights. Report skipped or unavailable integration tests explicitly.

## Pull requests

- Keep changes focused and preserve unrelated working-tree changes.
- Include deterministic tests for behavioral changes and actual Docker tests for worker-boundary changes.
- Document interface, security, validation, and limitation changes.
- Do not include `.env`, credentials, model weights, runtime state, outboxes, approval records, audit logs, or generated detection results.
- Use a conventional commit such as `fix(scope): explain the correction` or `docs(scope): explain the documentation change`.
- List commands and actual outcomes, identify tests that did not run, and explain operational prerequisites.

## Contributor allocation

| Phases | Assigned contributor |
|---|---|
| 1–2 | `eswarb-dev` |
| 3–4 | `dharshith15` |
| 5–6 | `eswarb-dev` |
| 7–8 | `dharshith15` |

The current allocation is recorded in `AGENTS.md`. Verify the assigned local Git identity and matching authenticated GitHub account before a phase commit or push. Do not change global Git identity.
