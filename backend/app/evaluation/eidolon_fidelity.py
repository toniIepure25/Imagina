"""Deterministic reference-versus-scene fidelity scoring for EIDOLON.

This measures agreement between an explicit reference specification and a scene
specification. It is not a measure of a person's internal imagination.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
from typing import Any, Iterable, Mapping

POSITION_TOLERANCE = 0.25
SCALE_TOLERANCE = 0.05
ROTATION_TOLERANCE_DEG = 5.0
SPATIAL_EPSILON = 0.35
OVERLAP_EPSILON = 0.15
WORLD_BOUND = 8.0


def _position(obj: Mapping[str, Any]) -> tuple[float, float, float]:
    raw = obj.get("position") or [0.0, 0.0, 0.0]
    try:
        x, y, z = (float(raw[0]), float(raw[1]), float(raw[2]))
    except (TypeError, ValueError, IndexError):
        return (0.0, 0.0, 0.0)
    return (x, y, z)


def _distance(a: Mapping[str, Any], b: Mapping[str, Any]) -> float:
    ax, ay, az = _position(a)
    bx, by, bz = _position(b)
    return math.sqrt((ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2)


def _match_objects(
    expected: Iterable[Mapping[str, Any]], actual: Iterable[Mapping[str, Any]]
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    remaining = list(actual)
    pairs: list[tuple[Mapping[str, Any], Mapping[str, Any]]] = []
    for want in expected:
        candidates = [
            obj
            for obj in remaining
            if obj.get("object_id") == want.get("object_id")
            or (
                obj.get("kind") == want.get("kind")
                and obj.get("label") == want.get("label")
            )
        ]
        if not candidates:
            continue
        best = min(candidates, key=lambda obj: _distance(want, obj))
        remaining.remove(best)
        pairs.append((want, best))
    return pairs


def _spatial_relation(a: Mapping[str, Any], b: Mapping[str, Any]) -> tuple[str, str, str]:
    ax, ay, az = _position(a)
    bx, by, bz = _position(b)
    horizontal = "same"
    if ax < bx - SPATIAL_EPSILON:
        horizontal = "left"
    elif ax > bx + SPATIAL_EPSILON:
        horizontal = "right"
    vertical = "same"
    if ay < by - SPATIAL_EPSILON:
        vertical = "below"
    elif ay > by + SPATIAL_EPSILON:
        vertical = "above"
    depth = "same"
    if az < bz - SPATIAL_EPSILON:
        depth = "behind"
    elif az > bz + SPATIAL_EPSILON:
        depth = "front"
    return (horizontal, vertical, depth)


def _attribute_score(
    want: Mapping[str, Any], got: Mapping[str, Any]
) -> tuple[float, float]:
    checks: list[bool] = []
    checks.append(str(want.get("label", "")) == str(got.get("label", "")))
    checks.append(str(want.get("kind", "")) == str(got.get("kind", "")))
    checks.append(_distance(want, got) <= POSITION_TOLERANCE)
    if "scale" in want:
        try:
            scale_ok = abs(float(want["scale"]) - float(got.get("scale"))) <= SCALE_TOLERANCE
        except (TypeError, ValueError):
            scale_ok = False
        checks.append(scale_ok)
    if "rotation_deg" in want:
        try:
            rotation_ok = (
                abs(
                    float(want["rotation_deg"])
                    - float(got.get("rotation_deg"))
                )
                <= ROTATION_TOLERANCE_DEG
            )
        except (TypeError, ValueError):
            rotation_ok = False
        checks.append(rotation_ok)
    return (sum(checks) / len(checks), float(sum(checks)))


def _constraint_violations(actual: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    objects = list(actual)
    violations: list[dict[str, Any]] = []
    seen: set[str] = set()
    for obj in objects:
        object_id = str(obj.get("object_id", ""))
        if object_id in seen:
            violations.append({"kind": "duplicate_object_id", "object_id": object_id})
        seen.add(object_id)
        if any(abs(value) > WORLD_BOUND for value in _position(obj)):
            violations.append({"kind": "out_of_bounds", "object_id": object_id})
    for index, first in enumerate(objects):
        for second in objects[index + 1 :]:
            if _distance(first, second) < OVERLAP_EPSILON:
                violations.append(
                    {
                        "kind": "overlap",
                        "object_id": first.get("object_id"),
                        "other_id": second.get("object_id"),
                    }
                )
    return violations


def score_scene(
    reference: Iterable[Mapping[str, Any]], actual: Iterable[Mapping[str, Any]]
) -> dict[str, Any]:
    expected = list(reference)
    observed = list(actual)
    pairs = _match_objects(expected, observed)
    matched = len(pairs)

    precision = matched / len(observed) if observed else (1.0 if not expected else 0.0)
    recall = matched / len(expected) if expected else 1.0
    object_f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    attribute_scores = [_attribute_score(want, got)[0] for want, got in pairs]
    attribute_accuracy = (
        sum(attribute_scores) / len(attribute_scores) if attribute_scores else 0.0
    )

    expected_relations = 0
    correct_relations = 0
    for index, (want_a, _) in enumerate(pairs):
        for want_b, _ in pairs[index + 1 :]:
            expected_relations += 1
            got_a = next(obj for want, obj in pairs if want is want_a)
            got_b = next(obj for want, obj in pairs if want is want_b)
            if _spatial_relation(want_a, want_b) == _spatial_relation(got_a, got_b):
                correct_relations += 1
    spatial_accuracy = (
        correct_relations / expected_relations if expected_relations else 1.0
    )

    violations = _constraint_violations(observed)
    unwanted = len(observed) - matched
    return {
        "expected_objects": len(expected),
        "actual_objects": len(observed),
        "matched_objects": matched,
        "object_precision": round(precision, 4),
        "object_recall": round(recall, 4),
        "object_f1": round(object_f1, 4),
        "attribute_accuracy": round(attribute_accuracy, 4),
        "spatial_accuracy": round(spatial_accuracy, 4),
        "constraint_violations": violations,
        "constraint_violation_count": len(violations),
        "unwanted_objects": unwanted,
        "composite_fidelity": round(
            0.4 * object_f1 + 0.3 * attribute_accuracy + 0.3 * spatial_accuracy,
            4,
        ),
    }


def perturbation_cases(
    reference: list[dict[str, Any]]
) -> dict[str, list[dict[str, Any]]]:
    identity = copy.deepcopy(reference)
    dropped = copy.deepcopy(reference[:-1]) if len(reference) > 1 else []
    moved = copy.deepcopy(reference)
    if moved:
        x, y, z = _position(moved[0])
        moved[0]["position"] = [round(x + 0.8, 3), y, z]
    relabelled = copy.deepcopy(reference)
    if relabelled:
        relabelled[0]["label"] = "mislabeled"
    distractor = copy.deepcopy(reference)
    distractor.append(
        {
            "object_id": "distractor-99",
            "kind": "stone",
            "label": "distractor",
            "position": [5.0, 0.0, 5.0],
            "scale": 1.0,
        }
    )
    return {
        "identity": identity,
        "missing_object": dropped,
        "moved_object": moved,
        "relabelled_object": relabelled,
        "added_distractor": distractor,
    }


def benchmark(template_id: str, seed: int) -> dict[str, Any]:
    from app.core.platform.eidolon import generate_world, with_authored_props

    world = generate_world(template_id, seed)
    reference = [
        {
            "object_id": "ref-00",
            "kind": "podium",
            "label": "speaker podium",
            "position": [0.0, 0.0, -1.5],
            "scale": 1.0,
            "rotation_deg": 0.0,
        },
        {
            "object_id": "ref-01",
            "kind": "chair",
            "label": "audience chair",
            "position": [1.5, 0.0, 1.0],
            "scale": 1.0,
            "rotation_deg": 180.0,
        },
        {
            "object_id": "ref-02",
            "kind": "frame",
            "label": "back wall frame",
            "position": [0.0, 2.0, -3.0],
            "scale": 1.0,
            "rotation_deg": 0.0,
        },
    ]
    authored = [
        {
            "kind": "podium",
            "label": "speaker podium",
            "x": 0.0,
            "y": 0.0,
            "z": -1.5,
            "scale": 1.0,
            "rotation_deg": 0.0,
        },
        {
            "kind": "chair",
            "label": "audience chair",
            "x": 1.5,
            "y": 0.0,
            "z": 1.0,
            "scale": 1.0,
            "rotation_deg": 180.0,
        },
        {
            "kind": "frame",
            "label": "back wall frame",
            "x": 0.0,
            "y": 2.0,
            "z": -3.0,
            "scale": 1.0,
            "rotation_deg": 0.0,
        },
    ]
    scene = with_authored_props(world, authored)
    actual = [
        obj for obj in scene["objects"] if obj.get("object_id", "").startswith("authored-")
    ]
    results = {
        name: score_scene(reference, case)
        for name, case in perturbation_cases(reference).items()
    }
    return {
        "benchmark": "eidolon-reference-fidelity-v1",
        "template_id": template_id,
        "seed": seed,
        "reference_objects": len(reference),
        "generated_world_objects": len(world["objects"]),
        "authored_scene": score_scene(reference, actual),
        "cases": results,
        "note": "Synthetic specification agreement only; not human imagination fidelity.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", default="rehearsal_hall")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.template, args.seed), indent=2))


if __name__ == "__main__":
    main()
