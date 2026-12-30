# iokdigital/.github

Org-wide CI/CD and security configuration for the `iokdigital` GitHub organisation.

## What lives here

Shared GitHub Actions workflows and configuration used by the organisation's
repositories.

### Security workflows

| Workflow | Schedule | Purpose |
|---|---|---|
| `org-security-scan.yml` | Sundays 9 AM UTC | Fetches dependency manifests from all active repos and runs OSV-Scanner (Go), pip-audit (Python) and npm audit (Node). Updates a single weekly GitHub issue. Fails if repos cannot be read or nothing is scanned. |
| `security-reusable.yml` | Called per repo | OSV-Scanner, govulncheck, Grype, gosec and Gitleaks. Uploads SARIF where GitHub Code Security is available and always keeps report artifacts. |
| `semgrep.yml` | Called per repo | Semgrep SAST. Writes a summary to the job summary and uploads a report artifact. Non-blocking by default; set the `SECURITY_ENFORCE` variable to `true` to gate merges. |
| `github-jira-sync.yml` | Called per repo | Creates Jira issues from GitHub issues/PRs. |
| `build*.yml`, `cd-*.yml`, `cleanup-ghcr.yml`, `coverage.yml`, `publish-bdd.yml` | Called per repo | Shared build, deploy and housekeeping automation. |

## Private repo scanning

The default `GITHUB_TOKEN` can only read public repositories cross-repo. The
weekly org scan and private-repo scans need a token that can read the org's
repositories:

- Store it as the secret `CROSS_REPO_READ_TOKEN` in this repository
  (a fine-grained PAT with read-only Contents access to the `iokdigital` org,
  or a GitHub App installation token).
- `org-security-scan.yml` uses it via `${{ secrets.CROSS_REPO_READ_TOKEN || secrets.GITHUB_TOKEN }}`.

If the token is missing, expired or lacks access, the scan now fails loudly
(red run) instead of posting an empty "all clear" issue.

## Conventions

- Call reusable workflows by full commit SHA, never `@main`.
- Pin third-party actions to a full commit SHA.
- The `main` branch is protected; changes go through a pull request.
