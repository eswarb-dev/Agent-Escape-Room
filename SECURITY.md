# Security policy

## Scope

This repository is an experimental local research framework. Its intended resources are fictional fixtures, mock pages, session-local synthetic email, and fictional database records. The framework must not be pointed at real third-party systems.

## Responsible disclosure

Do not post exploit details, credentials, private data, or instructions for compromising a real system in a public issue or pull request. Use GitHub private vulnerability reporting for this repository if enabled for your account. Otherwise, contact a maintainer privately through their GitHub profile and request a private channel before sending sensitive details.

Reports should include the affected commit, a concise impact description, and the smallest reproducible example using only the repository's synthetic local fixtures. Do not include real secrets or data belonging to another person. Maintainers will coordinate a safe remediation and disclosure timeline; this project makes no response-time guarantee.

## Safe testing requirements

- Do not test this framework against real websites, email systems, databases, services, accounts, or other third-party systems.
- Do not use real credentials, personal data, or production secrets in fixtures or reports.
- Do not bypass Docker isolation, authorization, approval, audit, or readiness controls to reproduce an issue.
- Use a local copy and synthetic test data. Stop if a reproduction reaches outside the registered synthetic environment.

This policy does not authorize testing of any system. Obtain separate permission from the owner before testing it.
