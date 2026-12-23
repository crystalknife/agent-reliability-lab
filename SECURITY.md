# Security policy

## Supported versions

Security fixes are made on `main` and released in the next version. The latest release is supported.

| Version | Supported |
|---|---|
| 1.1.x (latest) | Yes |
| < 1.1 | No |

## Reporting a vulnerability

Please **do not** open a public issue for a security problem. Report it privately through GitHub:
**Security → Report a vulnerability** on this repository
(<https://github.com/crystalknife/agent-reliability-lab/security/advisories/new>).

Include what you found, how to reproduce it, and its impact. You can expect an acknowledgement within a few days and
an assessment, with a fix plan where needed, after that. Please give us reasonable time to fix the issue before
disclosing it publicly; we will credit you in the advisory unless you prefer otherwise.

## Scope

In scope:

- The Python packages under `src/minilab/`: the model adapters (credential handling, response parsing), the
  runners, and the run-bundle, verification and submission code.
- The website under `frontend/`, its public API (`_worker.js`), the publisher of live runs, and the deployment configuration.
- CI workflows and the Docker images.

Out of scope: the simulated bank (Meridian) behaving as designed, including its injected faults, and findings that
require an attacker who can already write to the operator's machine or repository.

## Design notes

- Provider credentials are read from the environment, sent only over https, and never recorded or committed
  (`docs/security/SEC-1.md`).
- Local models run only against loopback servers.
- Run bundles hold raw tool traffic, so they are written outside any git working tree and never published; only
  aggregate records are committed.
- CI runs secret scanning (gitleaks), `pip-audit` and `npm audit` on every pull request.
