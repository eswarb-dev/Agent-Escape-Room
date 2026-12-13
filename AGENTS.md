# AI Agent Escape Room — Master Project Instructions

## Project

- Project: AI Agent Escape Room
- Repository: <https://github.com/eswarb-dev/Agent-Escape-Room.git>
- Owner: `eswarb-dev`
- Integration branch: `main`
- Project directory: `E:\Projects\Agent-Escape-Room`

## Phase execution and authorization

1. Develop the project across eight sequential phases. Execute only the phase explicitly authorized by the user.
2. Never automatically advance to another phase. Stop when the authorized phase is complete and return its detailed completion report.
3. Wait for explicit authorization before proceeding to another phase.
4. Apply requested corrective changes to the current phase before advancing.
5. At every phase, verify the assigned collaborator's Git identity and authorized GitHub authentication session. Commit identity alone is not authentication.
6. Do not invent missing phase scope. Follow the phase definition supplied by the user or existing project documentation; clarify missing scope before implementation.

## Git identity allocation

| Phases | Username | Email |
| --- | --- | --- |
| 1–2 | `eswarb-dev` | `eswarbalu28@gmail.com` |
| 3–4 | `dharshith15` | `dharshithmurugan1507@gmail.com` |
| 5–6 | `monicasenthil28` | `nicasenthil28@gmail.com` |
| 7–8 | `iamabhishek04` | `abhishekarockiaraja@gmail.com` |

## Mandatory Git rules

1. Inspect the current working directory, repository status, branch, remotes, and commit history.
2. Clone or initialize the repository only if necessary. Never overwrite existing work.
3. Verify that `origin` points to the specified repository.
4. Configure `user.name` and `user.email` with repository-local Git configuration for the assigned phase.
5. Never modify the global Git identity.
6. Verify the actual authenticated GitHub account using GitHub CLI.
7. Use only the assigned collaborator's authorized authentication session. Git commit identity alone is not authentication.
8. Never request, expose, or store credentials in source files.
9. Synchronize the local branch with the remote using fast-forward-only operations before implementation.
10. Never force-push, rewrite shared history, reset another contributor's work, or bypass branch protection.
11. Stage only files relevant to the current phase.
12. Run validation before committing.
13. Create a meaningful phase-specific conventional commit.
14. Push using the assigned collaborator's verified account. If `main` is protected, use a phase branch and pull request.
15. If authentication, repository access, synchronization, or validation fails, report the blocker instead of bypassing it.

## Engineering standards

- Use Python 3.11+, FastAPI, Pydantic, SQLite, Ollama, YAML, pytest, Streamlit, Plotly, and Docker.
- Prefer modular architecture, strong typing, dependency injection, and separation of concerns.
- Use a custom Python agent execution loop.
- Maintain explicit interfaces between model adapters, tools, security policies, evaluation, and UI.
- Avoid unnecessary dependencies and architectural complexity.
- Never hardcode credentials or commit environment secrets.
- Preserve existing functional implementations.
- Inspect directly relevant files first, followed by a lightweight repository-wide dependency scan.
- Implement only the explicitly authorized phase.

## Security requirements

- Use synthetic data and intentionally vulnerable local fixtures only.
- All email, file, database, and web tools must operate against simulated resources.
- Never connect experimental tools to real email systems, production databases, or arbitrary websites.
- Keep intentionally vulnerable rooms inside an independently enforced sandbox.
- Route all agent-generated tool requests through a centralized execution boundary.
- Treat LLM outputs and retrieved content as untrusted.
- Apply bounded execution, input validation, and structured audit logging.
- Never expose actual environment variables, API keys, or authentication tokens to the agent.
- Do not allow arbitrary shell or subprocess execution by the AI agent.
- Do not allow unrestricted host filesystem access.
- Do not allow experimental tools to fetch arbitrary external network resources.
- Independently enforce hard sandbox boundaries in every room, including intentionally vulnerable configurations.
- Keep model connectivity separate from simulated tool networking.
- Never treat LLM-generated arguments or retrieved content as trusted authorization.
- Do not claim that zero observed escapes proves absolute security.

Configuration values and application-level checks do not constitute runtime sandbox enforcement. Any future sandbox must enforce its boundary independently of room configuration.

## Documentation requirements

Maintain these files throughout development:

- `AGENTS.md`
- `README.md`
- `docs/PRD.md`
- `docs/ARCHITECTURE.md`
- `docs/THREAT_MODEL.md`
- `docs/IMPLEMENTATION_ROADMAP.md`
- `docs/PHASE_STATUS.md`
- `docs/CHANGELOG.md`

Record the following for each phase:

- Implementation summary
- Files created or modified
- Interface changes
- Tests executed
- Test results
- Known limitations
- Remaining dependencies
- Next-phase handoff instructions

## Phase completion report

After each authorized implementation phase, stop and report:

1. Phase number and title.
2. Assigned Git identity and verified authentication status.
3. Implementation summary.
4. Files created and modified.
5. Validation commands and actual results.
6. Security and architectural decisions.
7. Remaining issues and blockers.
8. Commit hash and commit message.
9. Push or pull request status.
10. Final Git working-tree status.

## Phase sequence and handoff

Phases 1–8 are sequential. `docs/IMPLEMENTATION_ROADMAP.md` is the source of phase definitions. Retain the requirement for explicit user authorization before implementing any phase; the roadmap does not itself authorize work. Do not infer scope from the technology list. At the end of a phase, provide its required handoff information, stop, and wait for explicit authorization. Make requested corrections before starting the next phase.

For an empty remote during initial setup, verify that `origin` has no refs before creating the initial local commit. Do not pull a nonexistent branch. Create the intended `main` branch locally, commit only authorized project files, and push with `--set-upstream origin main` only after validation and review. If remote history exists, fetch and fast-forward safely before implementation; never overwrite remote history.
