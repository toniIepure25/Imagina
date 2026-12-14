"""Best-effort owner-only permissions for local key and plaintext files."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


def _windows_owner() -> str | None:
    user = os.environ.get("USERNAME")
    if not user:
        return None
    domain = os.environ.get("USERDOMAIN")
    return f"{domain}\\{user}" if domain else user


def restrict_to_owner(path: str | Path, *, directory: bool = False) -> bool:
    target = Path(path)
    ok = True
    try:
        os.chmod(target, 0o700 if directory else 0o600)
    except OSError:
        ok = False
    if os.name != "nt":
        return ok
    owner = _windows_owner()
    if owner is None:
        return False
    try:
        result = subprocess.run(
            [
                "icacls",
                str(target),
                "/inheritance:r",
                "/grant:r",
                f"{owner}:F",
            ],
            capture_output=True,
            check=False,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0
