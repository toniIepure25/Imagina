"""Shared bounds for small user-supplied JSON mappings."""
from __future__ import annotations

import json
from typing import Any


def bounded_json_mapping(value: dict[str, Any], field: str) -> dict[str, Any]:
    stack: list[tuple[Any, int]] = [(value, 0)]
    nodes = 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if nodes > 200:
            raise ValueError(f"{field} has too many values")
        if depth > 4:
            raise ValueError(f"{field} nesting is too deep")
        if isinstance(item, dict):
            if len(item) > 64:
                raise ValueError(f"{field} object has too many keys")
            for key, child in item.items():
                if not isinstance(key, str) or len(key) > 64:
                    raise ValueError(f"{field} keys must be short strings")
                stack.append((child, depth + 1))
        elif isinstance(item, list):
            if len(item) > 64:
                raise ValueError(f"{field} list has too many items")
            for child in item:
                stack.append((child, depth + 1))
        elif isinstance(item, str):
            if len(item) > 500:
                raise ValueError(f"{field} string is too long")
        elif item is not None and not isinstance(item, (bool, int, float)):
            raise ValueError(f"{field} values must be JSON scalars, lists or objects")
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    if len(encoded.encode("utf-8")) > 8192:
        raise ValueError(f"{field} must be at most 8 KiB")
    return value
