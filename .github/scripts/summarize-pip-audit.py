#!/usr/bin/env python3
"""Summarize pip-audit JSON output to a few lines."""
import json
import sys

try:
    with open(sys.argv[1]) as f:
        d = json.load(f)
except Exception as e:
    print(f"  (parse error: {e})")
    sys.exit(0)

deps = d.get("dependencies", []) if isinstance(d, dict) else []
vulns = 0
rows = []
for dep in deps:
    for v in dep.get("vulns", []) or []:
        vulns += 1
        fix = ",".join(v.get("fix_versions", []) or []) or "no fix"
        rows.append((dep.get("name", "?"), dep.get("version", "?"), v.get("id", "?"), fix))

print(f"  Dependencies: {len(deps)}; vulnerabilities: {vulns}")
for name, ver, vid, fix in rows[:20]:
    print(f"    - {name}=={ver}: {vid} (fix: {fix})")
if len(rows) > 20:
    print(f"    ... and {len(rows) - 20} more")
