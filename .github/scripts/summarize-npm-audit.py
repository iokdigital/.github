#!/usr/bin/env python3
"""Summarize npm audit JSON output."""
import json
import sys


def main():
    try:
        with open(sys.argv[1]) as f:
            d = json.load(f)
    except Exception as e:
        print(f"  (parse error: {e})")
        return

    if not isinstance(d, dict):
        print(f"  (unexpected structure: {type(d).__name__})")
        return

    meta = d.get("metadata", {}).get("vulnerabilities", {})
    if meta:
        total = meta.get("total", 0)
        parts = [f"{k}={v}" for k, v in meta.items() if k != "total" and v]
        print(f"  Total vulnerabilities: {total}" + (f" ({', '.join(parts)})" if parts else ""))

    vulns = d.get("vulnerabilities", {})
    if isinstance(vulns, dict):
        shown = 0
        for name, v in vulns.items():
            sev = v.get("severity", "?")
            via = v.get("via", [])
            ids = []
            for item in via:
                if isinstance(item, dict):
                    ids.append(str(item.get("source", item.get("title", ""))))
            direct = "direct" if v.get("isDirect") else "transitive"
            print(f"    - {name} [{sev}, {direct}] {', '.join(i for i in ids if i)}")
            shown += 1
            if shown >= 20:
                print("    ... (truncated)")
                break
        if not vulns:
            print("  No vulnerabilities")
    elif not meta:
        print(f"  (no audit metadata; keys: {', '.join(list(d)[:8])})")


if __name__ == "__main__":
    main()
