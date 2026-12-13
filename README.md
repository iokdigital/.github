# flowport-management

Org-wide CI/CD configuration for the `iokdigital` GitHub organisation.
(GitHub-side name: `iokdigital/.github` — org config repo.)

## What lives here

This repository centralises shared GitHub Actions workflows and configuration so the rest of the org doesn't need to maintain its own copies.

### Workflows

| Workflow | Schedule | Purpose |
|---|---|---|
| `org-security-scan.yml` | Sundays 9 AM UTC | Cross-repo security scan that fetches dependency manifests and runs OSV-Scanner / pip-audit / npm audit. Posts aggregate results to a single weekly GitHub issue. |

## Known limitation: private repo scanning

The workflow's default `GITHUB_TOKEN` (a per-run installation token) can read **public** repos cross-org in this setup — including `iokdigital/go-mermaid`. (This repo itself is also public; private converter/worker repos are not readable.)

For the org's **private repos**, the workflow needs a Personal Access Token with `repo` scope.

### To enable private-repo scanning

1. Create a PAT at https://github.com/settings/tokens/new with these scopes:
   - `repo` (full control of private repositories)
   - `read:org` (read org membership)
2. Add it as a secret in this repo:
   - `gh secret set CROSS_REPO_READ_TOKEN --repo iokdigital/.github`
3. The workflow automatically uses it (`${{ secrets.CROSS_REPO_READ_TOKEN || secrets.GITHUB_TOKEN }}`)

Without this token, the workflow still runs successfully on Sundays and posts a weekly issue — it just reports "SKIPPED: 404" for private repos it cannot read, and reports actual findings for public ones.

## Migration safety net

The per-repo `security.yml` cron jobs (in alteryx2airflow, alteryx2talend, flowport2jira, talend2airflow, flowport-webapp) are kept active as a safety net. Once this central workflow has been running reliably with the PAT for ~4 weeks, those per-repo crons can be removed in a follow-up PR.

Refs: docs/DEPENDABOT_ALERT_RISK_REPORT_2026-08-24.md
