# Repository Governance and Release Administration

## Current repository settings audit

This page records the GitHub repository maintenance snapshot used to configure
the release and governance files. Recheck remote settings before changing
access, branch protection, or security features.

- Repository: public `eswarb-dev/Agent-Escape-Room`, default branch `main`.
- Maintainers: `eswarb-dev` (owner) and `dharshith15` (maintainer).
- Topics and repository description are set in GitHub metadata.
- Secret scanning and push protection are enabled by GitHub. No local `.env`,
  runtime database, model weight, worker archive, outbox, approval state, or
  audit log is intentionally tracked. `.env.example` is a template. Tracked
  fixtures under `sandbox/fixtures/` are intentional synthetic inputs.
- The initial GitHub dependency audit identified a known vulnerable pytest
  pin; the test dependency and committed lock were updated to the first fixed
  version. The audit workflow is responsible for checking the revised lock on
  the follow-up commit.
- Private vulnerability reporting is currently disabled at the repository
  level. `SECURITY.md` therefore instructs reporters to contact a maintainer
  privately and request a private channel. The owner can enable GitHub private
  reporting in the repository Security settings.
- No license is present. Apache-2.0 remains a recommendation only; repository
  owner approval is required before adding a license.
- No prior releases, tags, milestones, workflows, or rulesets were present when
  this governance setup began. The eight phase milestones and validation
  workflows were added as part of this maintenance change.

## Branch and release protections

The `main` branch currently has no branch protection or ruleset. Recommended
settings for a future collaborative workflow are:

1. Block force pushes and deletion of `main`.
2. Protect version tags from deletion and force updates.
3. Require the Python CI, Docker integration, and security checks after these
   workflows have completed successfully and their status names are stable.
4. Require a pull request review for general contributions.
5. Consider linear history if it remains compatible with the sequential phase
   handoff process.

These settings were not enabled. Required reviews and checks could prevent the
current owner-directed phase workflow from pushing to `main`; maintainers
should first agree on how authorized phase changes will be reviewed and
integrated.

## Project board

The requested board name is **Agent Escape Room — Engineering Roadmap**. The
active `eswarb-dev` GitHub CLI session did not have the `project` OAuth scope,
so the board could not be inspected or created with that session. Repository
Projects are enabled. Do not treat the missing board as an existing project.
After the owner authorizes refreshing the existing GitHub CLI session with the
`project` scope, create one board and add phase, contributor, priority,
component, status, target release, and validation status fields. No issue cards
were invented or added.

## Release records

The draft `v0.4.0-alpha.1` pre-release targets the exact approved Phase 4
commit `8f33c4e53a47a0b7dea843f3c92c05d8654a917e`. Its notes are maintained in
[`releases/v0.4.0-alpha.1.md`](releases/v0.4.0-alpha.1.md). GitHub represents a
draft release without a published tag reference; the release's configured
`targetCommitish` was checked against the approved SHA. Publishing the draft is
an owner action and is outside this setup.

Future release names are described in the README. Do not create their tags
before the associated phase has been authorized, implemented, and accepted.
