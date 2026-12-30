#!/usr/bin/env python3
"""Fetch dependency manifests from all active iokdigital repos via the Git Trees API.

Uses git/trees to discover file paths+SHAs, then git/blobs on the
correct repo to fetch content. Works with the default GITHUB_TOKEN for
public repos; private repos need a token with read access to the org's
repos (CROSS_REPO_READ_TOKEN, or GH_TOKEN).

Exits non-zero if any repo returns 401/403 (missing/invalid token) or
if no manifests are fetched, so a broken scan cannot masquerade as a
clean weekly report.
"""

import sys
import json
import base64
import os
import urllib.error
import urllib.request

# Allow override via env var (for PAT use)
GH_TOKEN = os.environ.get('CROSS_REPO_READ_TOKEN') or os.environ.get('GH_TOKEN')
MANIFEST_DIR = os.environ.get('MANIFEST_DIR', '.')
REPOS = [
    ('iokdigital/alteryx2airflow', 'develop'),
    ('iokdigital/alteryx2fabric', 'develop'),
    ('iokdigital/alteryx2snaplogic', 'develop'),
    ('iokdigital/alteryx2talend', 'develop'),
    ('iokdigital/flowport-common', 'develop'),
    ('iokdigital/flowport-converter-kit', 'develop'),
    ('iokdigital/flowport-webapp', 'develop'),
    ('iokdigital/flowport2jira', 'develop'),
    ('iokdigital/go-mermaid', 'develop'),
    ('iokdigital/go-snaplogic', 'develop'),
    ('iokdigital/snaplogic2airflow', 'develop'),
    ('iokdigital/snaplogic2fabric', 'develop'),
    ('iokdigital/snaplogic2talend', 'develop'),
    ('iokdigital/talend2airflow', 'develop'),
    ('iokdigital/talend2fabric', 'develop'),
    ('iokdigital/talend2snaplogic', 'develop'),
    ('iokdigital/iok-llm-wiki', 'main'),
]

MANIFEST_NAMES = {
    'go.mod', 'go.sum',
    'package.json', 'package-lock.json',
    'requirements.txt', 'requirements-lock.txt', 'requirements-dev.txt',
    'pyproject.toml',
}


def gh_get(url):
    req = urllib.request.Request(url, headers={
        'Authorization': 'token ' + GH_TOKEN,
        'Accept': 'application/vnd.github+json',
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return -1, None


def fetch_tree(repo, branch):
    status, ref_data = gh_get('https://api.github.com/repos/' + repo + '/git/refs/heads/' + branch)
    if status != 200 or ref_data is None:
        return None, 'git/refs/heads: ' + str(status)
    sha = ref_data['object']['sha']

    status, tree_data = gh_get(
        'https://api.github.com/repos/' + repo + '/git/trees/' + sha + '?recursive=1'
    )
    if status != 200 or tree_data is None:
        return None, 'git/trees: ' + str(status)
    return tree_data.get('tree', []), None


def fetch_blob(repo, sha):
    status, data = gh_get('https://api.github.com/repos/' + repo + '/git/blobs/' + sha)
    if status != 200 or data is None:
        return None, status
    if data.get('encoding') == 'base64':
        return base64.b64decode(data['content']), 200
    return data.get('content', '').encode(), 200


skipped_auth = []
manifest_count = 0

for repo, branch in REPOS:
    safe = repo.replace('/', '-')
    os.makedirs(os.path.join(MANIFEST_DIR, safe), exist_ok=True)
    print('\n=== ' + repo + ' @ ' + branch + ' ===')

    tree, err = fetch_tree(repo, branch)
    if tree is None:
        print('  SKIPPED: ' + str(err))
        if any(code in str(err) for code in (' 401', ' 403')):
            skipped_auth.append(repo)
        continue

    # Filter to manifest files
    matches = []
    for entry in tree:
        if entry['type'] != 'blob':
            continue
        path = entry['path']
        if any(p in path for p in ['__pycache__', 'node_modules', '/dist/', '/build/']):
            continue
        basename = os.path.basename(path)
        if basename in MANIFEST_NAMES:
            matches.append((path, entry['sha']))

    for path, sha in matches:
        content_bytes, status = fetch_blob(repo, sha)
        if content_bytes is not None:
            dest = os.path.join(MANIFEST_DIR, safe, os.path.basename(path))
            with open(dest, 'wb') as f:
                f.write(content_bytes)
            manifest_count += 1
            print('  OK (' + str(status) + '): ' + path + ' (' + str(len(content_bytes)) + ' bytes)')
        else:
            print('  FAIL (' + str(status) + '): ' + path)

if skipped_auth:
    print('\nERROR: could not read ' + str(len(skipped_auth)) + ' repo(s) (HTTP 401/403): ' + ', '.join(skipped_auth))
    print('Set CROSS_REPO_READ_TOKEN to a token that can read private iokdigital repos.')
    sys.exit(1)

if manifest_count == 0:
    print('\nERROR: no dependency manifests were fetched from any repo')
    sys.exit(1)

print('\nFetched ' + str(manifest_count) + ' manifest files')
