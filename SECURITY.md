# Security Policy

## Reporting a vulnerability

Please do not open a public issue for security problems.

Report vulnerabilities privately using GitHub's private vulnerability reporting
(Security tab → Report a vulnerability) on the affected repository, or email
<info@iok.digital> with details and steps to reproduce.

We aim to acknowledge reports within 2 business days and to provide a
remediation timeline after triage.

## Scope

This policy covers all repositories in the `iokdigital` GitHub organisation.

## Supported versions

Security fixes are applied to the default branch (`develop` or `main`) and
included in the next release. Older releases are not maintained separately
unless agreed in writing.

## Security tooling

Shared CI security workflows live in this repository:

- `security-reusable.yml` — OSV-Scanner, govulncheck, Grype, gosec and gitleaks
- `semgrep.yml` — Semgrep SAST (findings are reported by default; set the
  repository or organisation variable `SECURITY_ENFORCE=true` to gate merges)
- `org-security-scan.yml` — weekly dependency scan across active repositories

Set the repository or organisation variable `SECURITY_ENFORCE=true` to make
Semgrep findings blocking.
