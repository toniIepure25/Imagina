"""Deterministic structural comparison of saved world revisions.

Only user-visible fields are compared. Object identity uses ``object_id`` and authored props keep
their generated ids, so moving or relabelling a prop is reported as a modification rather than a
delete plus add.
"""
from __future__ import annotations

from typing import Any, Mapping


def _objects(world: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not isinstance(world, Mapping):
        return {}
    raw = world.get("objects")
    if not isinstance(raw, list):
        return {}
    result = {}
    for obj in raw:
        if isinstance(obj, Mapping) and obj.get("object_id"):
            result[str(obj["object_id"])] = dict(obj)
    return result


def _position(obj: Mapping[str, Any]) -> list[float] | None:
    value = obj.get("position")
    if isinstance(value, list) and len(value) == 3:
        try:
            return [round(float(item), 4) for item in value]
        except (TypeError, ValueError):
            return None
    return None


def _summary(obj: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "kind": obj.get("kind"),
        "label": obj.get("label"),
        "position": _position(obj),
        "rotation_deg": obj.get("rotation_deg", 0.0),
        "scale": obj.get("scale", 1.0),
        "interaction": obj.get("interaction", ""),
        "interactive": bool(obj.get("interactive")),
        "authored": bool(obj.get("authored")),
    }


def compare_world_specs(
    before_world: Mapping[str, Any] | None,
    after_world: Mapping[str, Any] | None,
    *,
    before_meta: Mapping[str, Any] | None = None,
    after_meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    before = _objects(before_world)
    after = _objects(after_world)
    added = [_summary(after[key]) | {"object_id": key} for key in after.keys() - before.keys()]
    removed = [_summary(before[key]) | {"object_id": key} for key in before.keys() - after.keys()]
    modified = []
    for key in before.keys() & after.keys():
        old = before[key]
        new = after[key]
        changes = []
        if old.get("kind") != new.get("kind"):
            changes.append({"field": "kind", "before": old.get("kind"), "after": new.get("kind")})
        if old.get("label") != new.get("label"):
            changes.append(
                {"field": "label", "before": old.get("label"), "after": new.get("label")}
            )
        if _position(old) != _position(new):
            changes.append(
                {"field": "position", "before": _position(old), "after": _position(new)}
            )
        for field, default in (
            ("rotation_deg", 0.0),
            ("scale", 1.0),
            ("interaction", ""),
        ):
            if field == "interaction" and old.get("interactive") != new.get("interactive"):
                changes.append(
                    {
                        "field": "interactive",
                        "before": bool(old.get("interactive")),
                        "after": bool(new.get("interactive")),
                    }
                )
            if old.get(field, default) != new.get(field, default):
                changes.append(
                    {
                        "field": field,
                        "before": old.get(field, default),
                        "after": new.get(field, default),
                    }
                )
        if changes:
            modified.append({"object_id": key, **_summary(new), "changes": changes})
    ordering_changed = sorted(
        (
            key
            for key in before.keys() & after.keys()
            if list(before).index(key) != list(after).index(key)
        ),
        key=lambda key: list(after).index(key),
    )
    meta_changes = []
    for field in ("name", "time_of_day", "weather"):
        old = (before_meta or {}).get(field, before_world.get(field) if isinstance(before_world, Mapping) else None)
        new = (after_meta or {}).get(field, after_world.get(field) if isinstance(after_world, Mapping) else None)
        if old != new:
            meta_changes.append({"field": field, "before": old, "after": new})
    for field in ("palette", "lighting", "audio"):
        old = before_world.get(field) if isinstance(before_world, Mapping) else None
        new = after_world.get(field) if isinstance(after_world, Mapping) else None
        if old != new:
            meta_changes.append({"field": field, "before": old, "after": new})
    changed = bool(added or removed or modified or meta_changes or ordering_changed)
    return {
        "changed": changed,
        "added": sorted(added, key=lambda item: str(item.get("label"))),
        "removed": sorted(removed, key=lambda item: str(item.get("label"))),
        "modified": sorted(modified, key=lambda item: str(item.get("label"))),
        "ordering_changed": ordering_changed,
        "metadata_changes": meta_changes,
        "unchanged_objects": len(before.keys() & after.keys())
        - len(modified),
        "before_object_count": len(before),
        "after_object_count": len(after),
        "note": (
            "Structural comparison of stored specifications only. It does not render either "
            "world, infer intent, or score the quality of an edit."
        ),
    }
