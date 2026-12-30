#!/usr/bin/env python3
"""Bump iokdigital/.github reusable workflow/action pins across consumer repos.

Triggered when the central .github repo's main branch moves. For every active
non-archived repo in the org (except .github itself), finds
`uses: iokdigital/.github/.github/(workflows|actions)/...@<sha>` references in
.github/workflows/*.yml and rewrites them to the new central SHA on a
`chore/ci-bump-central-pins` branch, opening or updating one PR per repo.

Env:
  GH_TOKEN     token with contents:write, pull_requests:write and workflow
               scope (needed to commit .github/workflows changes)
  CENTRAL_SHA  new iokdigital/.github main commit SHA
  DRY_RUN      "1" to only print what would change (no writes)
"""

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
ORG = "iokdigital"
TOKEN = os.environ.get("GH_TOKEN", "")
CENTRAL_SHA = os.environ.get("CENTRAL_SHA", "")
DRY_RUN = os.environ.get("DRY_RUN", "") == "1"
PR_BRANCH = "chore/ci-bump-central-pins"

PIN_RE = re.compile(
    r"(iokdigital/\.github/\.github/(?:workflows|actions)/[A-Za-z0-9_.-]+@)([0-9a-f]{40})"
)


def api(method, path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(
        API + path,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "iokdigital-bump-central-pins",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        return e.code, raw


def api_ok(method, path, data=None):
    status, payload = api(method, path, data)
    if status >= 300:
        raise RuntimeError(f"{method} {path} -> HTTP {status}: {str(payload)[:300]}")
    return payload


def list_active_repos():
    repos = []
    page = 1
    while True:
        batch = api_ok("GET", f"/orgs/{ORG}/repos?per_page=100&type=all&page={page}")
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return [
        (r["name"], r["default_branch"])
        for r in repos
        if not r.get("archived") and r["name"] != ".github"
    ]


def list_workflow_blobs(repo, base_sha):
    tree = api_ok("GET", f"/repos/{ORG}/{repo}/git/trees/{base_sha}?recursive=1")
    return [
        e for e in tree.get("tree", [])
        if e.get("type") == "blob"
        and e.get("path", "").startswith(".github/workflows/")
        and e["path"].endswith((".yml", ".yaml"))
    ]


def get_blob(repo, sha):
    blob = api_ok("GET", f"/repos/{ORG}/{repo}/git/blobs/{sha}")
    if blob.get("encoding") == "base64":
        return base64.b64decode(blob["content"]).decode("utf-8", errors="replace")
    return blob.get("content", "")


def bump_text(text):
    return PIN_RE.sub(lambda m: m.group(1) + CENTRAL_SHA, text)


def process_repo(repo, branch):
    ref = api_ok("GET", f"/repos/{ORG}/{repo}/git/ref/heads/{branch}")
    base_sha = ref["object"]["sha"]
    commit = api_ok("GET", f"/repos/{ORG}/{repo}/git/commits/{base_sha}")
    base_tree_sha = commit["tree"]["sha"]

    updates = {}
    for blob in list_workflow_blobs(repo, base_sha):
        content = get_blob(repo, blob["sha"])
        new_content = bump_text(content)
        if new_content != content:
            updates[blob["path"]] = new_content

    if not updates:
        return None

    if DRY_RUN:
        return {"repo": repo, "files": sorted(updates), "dry_run": True}

    # Build blobs + tree + commit on top of the current default-branch head.
    tree_entries = []
    for path, content in sorted(updates.items()):
        blob = api_ok(
            "POST",
            f"/repos/{ORG}/{repo}/git/blobs",
            {"content": content, "encoding": "utf-8"},
        )
        tree_entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    new_tree = api_ok(
        "POST",
        f"/repos/{ORG}/{repo}/git/trees",
        {"base_tree": base_tree_sha, "tree": tree_entries},
    )
    msg = f"chore(ci): pin org reusable workflows to central main {CENTRAL_SHA[:7]}"
    new_commit = api_ok(
        "POST",
        f"/repos/{ORG}/{repo}/git/commits",
        {"message": msg, "tree": new_tree["sha"], "parents": [base_sha]},
    )

    # Create or force-update the bump branch.
    status, _ = api("GET", f"/repos/{ORG}/{repo}/git/ref/heads/{PR_BRANCH}")
    if status == 200:
        api_ok(
            "PATCH",
            f"/repos/{ORG}/{repo}/git/refs/heads/{PR_BRANCH}",
            {"sha": new_commit["sha"], "force": True},
        )
    else:
        api_ok(
            "POST",
            f"/repos/{ORG}/{repo}/git/refs",
            {"ref": f"refs/heads/{PR_BRANCH}", "sha": new_commit["sha"]},
        )

    files_list = "\n".join(f"- `{p}`" for p in sorted(updates))
    body = (
        f"Automated pin bump to `.github` main `{CENTRAL_SHA}`.\n\n"
        f"Updated workflow files:\n{files_list}\n\n"
        "_Generated by `.github/workflows/bump-central-pins.yml`._"
    )
    open_prs = api_ok(
        "GET",
        f"/repos/{ORG}/{repo}/pulls?state=open&head={ORG}:{PR_BRANCH}",
    )
    if open_prs:
        pr = open_prs[0]
        api_ok("PATCH", f"/repos/{ORG}/{repo}/pulls/{pr['number']}", {"title": msg, "body": body})
        return {"repo": repo, "files": sorted(updates), "pr": pr["html_url"], "updated": True}
    pr = api_ok(
        "POST",
        f"/repos/{ORG}/{repo}/pulls",
        {"title": msg, "head": PR_BRANCH, "base": branch, "body": body},
    )
    return {"repo": repo, "files": sorted(updates), "pr": pr["html_url"], "updated": False}


def main():
    if not TOKEN:
        print("ERROR: GH_TOKEN not set", file=sys.stderr)
        return 1
    if not re.fullmatch(r"[0-9a-f]{40}", CENTRAL_SHA):
        print(f"ERROR: CENTRAL_SHA must be a 40-char commit SHA, got {CENTRAL_SHA!r}", file=sys.stderr)
        return 1

    results = []
    errors = []
    for repo, branch in list_active_repos():
        try:
            res = process_repo(repo, branch)
            if res:
                results.append(res)
                print(f"{'WOULD BUMP' if DRY_RUN else 'BUMPED'} {repo}: {len(res['files'])} files" + (f" -> {res.get('pr')}" if res.get("pr") else ""))
        except Exception as e:  # continue with other repos, report at end
            errors.append((repo, str(e)))
            print(f"ERROR {repo}: {e}", file=sys.stderr)

    print(f"\nSummary: {len(results)} repo(s) {'would be ' if DRY_RUN else ''}bumped, {len(errors)} error(s)")
    if errors:
        for repo, err in errors:
            print(f"  - {repo}: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
