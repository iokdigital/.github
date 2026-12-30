#!/usr/bin/env python3
"""Fetch dependency manifests from all active iokdigital repos via the Git Trees API.

Discovers active (non-archived) repos dynamically through the org repos API so
new repos are picked up automatically. Manifests are written preserving their
relative path under MANIFEST_DIR/<owner>-<repo>/<path> so same-named manifests
in different directories (e.g. frontend/package.json and e2e-tests/package.json)
do not overwrite each other.

Env:
  GH_TOKEN      token with read access to the org's repos
  MANIFEST_DIR  output directory (default: current directory)

Exits non-zero if any repo returns 401/403 (missing/invalid token) or if no
manifests are fetched, so a broken scan cannot masquerade as a clean report.
"""

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request

GH_TOKEN = os.environ.get("CROSS_REPO_READ_TOKEN") or os.environ.get("GH_TOKEN")
MANIFEST_DIR = os.environ.get("MANIFEST_DIR", ".")
ORG = "iokdigital"

# Fallback used only if the org repos API is unavailable.
FALLBACK_REPOS = [
    ("alteryx2airflow", "develop"),
    ("alteryx2fabric", "develop"),
    ("alteryx2snaplogic", "develop"),
    ("alteryx2talend", "develop"),
    ("flowport-common", "develop"),
    ("flowport-converter-kit", "develop"),
    ("flowport-webapp", "develop"),
    ("flowport2jira", "develop"),
    ("go-mermaid", "develop"),
    ("go-snaplogic", "develop"),
    ("snaplogic2airflow", "develop"),
    ("snaplogic2fabric", "develop"),
    ("snaplogic2talend", "develop"),
    ("talend2airflow", "develop"),
    ("talend2fabric", "develop"),
    ("talend2snaplogic", "develop"),
    ("iok-llm-wiki", "main"),
]

MANIFEST_NAMES = {
    "go.mod", "go.sum",
    "package.json", "package-lock.json",
    "requirements.txt", "requirements-lock.txt", "requirements-dev.txt",
    "pyproject.toml", "uv.lock", "poetry.lock",
}
SKIP_PARTS = ("__pycache__", "node_modules", "/dist/", "/build/", "/.venv/", "site-packages")


def gh_get(url):
    req = urllib.request.Request(url, headers={
        "Authorization": "token " + (GH_TOKEN or ""),
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "iokdigital-org-security-scan",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return -1, None


def list_active_repos():
    repos = []
    page = 1
    while True:
        status, batch = gh_get(f"https://api.github.com/orgs/{ORG}/repos?per_page=100&type=all&page={page}")
        if status != 200 or not batch:
            break
        repos.extend(r for r in batch if not r.get("archived") and r.get("full_name") != f"{ORG}/.github")
        if len(batch) < 100:
            break
        page += 1
    if not repos:
        print("  (org repos API unavailable; using fallback repo list)")
        return [(f"{ORG}/{n}", b) for n, b in FALLBACK_REPOS]
    return [(r["full_name"], r["default_branch"]) for r in repos]


def fetch_tree(repo, branch):
    status, ref_data = gh_get(f"https://api.github.com/repos/{repo}/git/refs/heads/{branch}")
    if status != 200 or ref_data is None:
        return None, "git/refs/heads: " + str(status)
    sha = ref_data["object"]["sha"]
    status, tree_data = gh_get(
        f"https://api.github.com/repos/{repo}/git/trees/{sha}?recursive=1"
    )
    if status != 200 or tree_data is None:
        return None, "git/trees: " + str(status)
    return tree_data.get("tree", []), None


def fetch_blob(repo, sha):
    status, data = gh_get(f"https://api.github.com/repos/{repo}/git/blobs/{sha}")
    if status != 200 or data is None:
        return None, status
    if data.get("encoding") == "base64":
        return base64.b64decode(data["content"]), 200
    return data.get("content", "").encode(), 200


def is_manifest(path):
    base = os.path.basename(path)
    if base in MANIFEST_NAMES:
        return True
    return bool(re.fullmatch(r"requirements[-_A-Za-z0-9]*\.txt", base))


def main():
    repos = list_active_repos()
    skipped_auth = []
    manifest_count = 0
    files_failed = 0

    for repo, branch in repos:
        safe = repo.replace("/", "-")
        repo_root = os.path.join(MANIFEST_DIR, safe)
        print(f"\n=== {repo} @ {branch} ===")

        tree, err = fetch_tree(repo, branch)
        if tree is None:
            print("  SKIPPED: " + str(err))
            if any(code in str(err) for code in (" 401", " 403")):
                skipped_auth.append(repo)
            continue

        matches = []
        for entry in tree:
            if entry.get("type") != "blob":
                continue
            path = entry["path"]
            if any(p in "/" + path for p in SKIP_PARTS):
                continue
            if is_manifest(path):
                matches.append((path, entry["sha"]))

        if not matches:
            continue
        os.makedirs(repo_root, exist_ok=True)
        for path, sha in matches:
            # Defensive: never write outside the repo manifest dir.
            norm = os.path.normpath(path)
            if norm.startswith("..") or os.path.isabs(norm):
                print("  SKIP suspicious path: " + path)
                continue
            content_bytes, status = fetch_blob(repo, sha)
            if content_bytes is None:
                files_failed += 1
                print(f"  FAIL ({status}): {path}")
                continue
            dest = os.path.join(repo_root, norm)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(content_bytes)
            manifest_count += 1
            print(f"  OK ({status}): {path} ({len(content_bytes)} bytes)")

    if skipped_auth:
        print(f"\nERROR: could not read {len(skipped_auth)} repo(s) (HTTP 401/403): {', '.join(skipped_auth)}")
        print("Set CROSS_REPO_READ_TOKEN to a token that can read private iokdigital repos.")
        return 1
    if manifest_count == 0:
        print("\nERROR: no dependency manifests were fetched from any repo")
        return 1
    if files_failed:
        print(f"\nERROR: {files_failed} manifest file(s) failed to download")
        return 1
    print(f"\nFetched {manifest_count} manifest files from {len(repos)} active repos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
