"""Fail when the frontend lockfile root no longer matches package.json.

`npm ci` trusts package-lock.json. A stale root spec can therefore install a different
direct dependency version than the manifest declares, even when node_modules happens to
contain the newer version. This check is offline and compares the lockfile's root package
entry with the manifest's dependency maps.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FIELDS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
ROOT = Path(__file__).resolve().parents[1] / "frontend"


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def main() -> int:
    manifest = load(ROOT / "package.json")
    lock = load(ROOT / "package-lock.json")
    root = lock.get("packages", {}).get("")
    if not isinstance(root, dict):
        print("lockfile has no root package entry", file=sys.stderr)
        return 1
    problems: list[str] = []
    for field in FIELDS:
        expected = manifest.get(field, {})
        locked = root.get(field, {})
        for name in sorted(set(expected) | set(locked)):
            if expected.get(name) != locked.get(name):
                problems.append(
                    f"{field}.{name}: package.json={expected.get(name)!r} lockfile={locked.get(name)!r}"
                )
    for field in ("dependencies", "devDependencies"):
        for name in manifest.get(field, {}):
            entry = lock.get("packages", {}).get(f"node_modules/{name}")
            if not isinstance(entry, dict) or "version" not in entry:
                problems.append(f"{field}.{name}: no resolved lockfile entry")
    if problems:
        print("frontend lockfile does not match package.json:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 1
    print(f"frontend lockfile matches package.json ({len(manifest.get('dependencies', {}))} runtime, "
          f"{len(manifest.get('devDependencies', {}))} development)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
