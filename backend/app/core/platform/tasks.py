"""Deterministic HYPERION exercise generation and scoring.

Every item is generated from an explicit seed, and the answer stays server-side. Scoring is
deterministic and conservative: exact answers for rotation/navigation/source attribution, pair F1
for scene reconstruction, and positional accuracy for ordered recall. These are behavioural
practice scores, not validated measures of imagination.
"""
from __future__ import annotations

import math
import random
from typing import Any

from app.core.platform.contracts import ExerciseFamily

EXERCISES: tuple[ExerciseFamily, ...] = (
    ExerciseFamily(
        exercise_id="rotation-v1",
        dimension="mental_rotation",
        title="Rotation match",
        instructions=(
            "Two 3x3 grids are shown. Decide whether the right grid is the left grid rotated "
            "(90, 180, or 270 degrees) or mirrored. Answer from the imagined transformation."
        ),
    ),
    ExerciseFamily(
        exercise_id="navigation-v1",
        dimension="spatial_navigation",
        title="Grid walk",
        instructions=(
            "Imagine walking the described path on a 5x5 grid, starting at the south-west corner "
            "facing north. Report the final grid cell as [column, row], both 0-4."
        ),
    ),
    ExerciseFamily(
        exercise_id="scene-recall-v1",
        dimension="scene_reconstruction",
        title="Scene reconstruction",
        instructions=(
            "Read the scene, form a vivid mental image, then hide it and list every object and "
            "attribute you can reconstruct. Order does not matter."
        ),
    ),
    ExerciseFamily(
        exercise_id="source-attribution-v1",
        dimension="source_attribution",
        title="Source attribution",
        instructions=(
            "Some words were shown in the study list. Decide whether the probe word was shown "
            "before (seen) or is new. Do not guess from familiarity alone."
        ),
    ),
    ExerciseFamily(
        exercise_id="sequence-order-v1",
        dimension="temporal_stability",
        title="Sequence order",
        instructions=(
            "A short symbol sequence is shown once. Reconstruct the order from your mental image "
            "of the sequence."
        ),
    ),
    ExerciseFamily(
        exercise_id="fold-v1",
        dimension="mental_transformation",
        title="Fold and punch",
        instructions=(
            "Read the fold sequence for a 3x3 sheet, imagine folding it, then a single hole is "
            "punched through every layer at the marked cell. Choose the set of cells pierced "
            "after the sheet is unfolded."
        ),
    ),
    ExerciseFamily(
        exercise_id="assembly-v1",
        dimension="object_manipulation",
        title="Block transfer",
        instructions=(
            "Two pegs hold labelled blocks. Track each move of the top block and choose the final "
            "configuration, read bottom to top. No block changes identity."
        ),
    ),
)

EXERCISES_BY_ID: dict[str, ExerciseFamily] = {item.exercise_id: item for item in EXERCISES}
DIMENSIONS: tuple[str, ...] = tuple(item.dimension for item in EXERCISES)

_SCENE_OBJECTS: tuple[str, ...] = (
    "lantern",
    "table",
    "chair",
    "window",
    "rug",
    "vase",
    "clock",
    "shelf",
    "plant",
    "mirror",
)
_SCENE_ATTRIBUTES: tuple[str, ...] = (
    "brass",
    "oak",
    "crimson",
    "arched",
    "indigo",
    "ceramic",
    "silver",
    "walnut",
    "fern",
    "oval",
    "linen",
    "glass",
    "painted",
    "carved",
    "weathered",
    "polished",
)
_SYMBOLS: tuple[str, ...] = ("◇", "△", "○", "□", "✕", "☾", "✦", "⬡")
_WORDS: tuple[str, ...] = (
    "harbor", "lantern", "meadow", "copper", "silent", "orbit", "willow", "cinder",
    "marble", "north", "velvet", "signal", "hollow", "amber", "river", "static",
)


def _grid(shape: set[tuple[int, int]]) -> list[str]:
    return ["".join("■" if (x, y) in shape else "·" for x in range(3)) for y in range(3)]


def _rotate(shape: set[tuple[int, int]], turns: int) -> set[tuple[int, int]]:
    result = set(shape)
    for _ in range(turns % 4):
        result = {(2 - y, x) for x, y in result}
    return result


def _mirror(shape: set[tuple[int, int]]) -> set[tuple[int, int]]:
    return {(2 - x, y) for x, y in shape}


def _clamp_difficulty(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _rotation(difficulty: float, rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    cells = 3 + int(round(_clamp_difficulty(difficulty) * 2))
    cells = min(cells, 5)
    for _ in range(200):
        shape = {(rng.randrange(3), rng.randrange(3)) for _ in range(cells)}
        if len(shape) != cells:
            continue
        turns = rng.choice((1, 2, 3))
        same = rng.random() < 0.5
        right = _rotate(shape, turns) if same else _mirror(shape)
        rotations = {frozenset(_rotate(shape, turn)) for turn in range(4)}
        if frozenset(_mirror(shape)) in rotations:
            continue
        if same and right == shape:
            continue
        public = {
            "task": "rotation",
            "left": _grid(shape),
            "right": _grid(right),
            "prompt": "Is the right grid a rotation of the left grid, or a mirror?",
            "options": ["rotated", "mirrored"],
        }
        answer = {"relation": "rotated" if same else "mirrored"}
        return public, answer
    shape = {(0, 0), (1, 0), (2, 0), (0, 1), (0, 2)}
    right = _rotate(shape, 1)
    return (
        {
            "task": "rotation",
            "left": _grid(shape),
            "right": _grid(right),
            "prompt": "Is the right grid a rotation of the left grid, or a mirror?",
            "options": ["rotated", "mirrored"],
        },
        {"relation": "rotated"},
    )


def _navigation(difficulty: float, rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build a legal path to a uniformly chosen endpoint.

    A fixed-length unconstrained random walk clusters at boundary cells, so a blind
    responder could gain far more than 1/25 by always naming the modal endpoint.
    Choosing the endpoint first and walking to it keeps the answer distribution
    uniform while preserving the navigation task.
    """
    targets = [
        (x, y) for x in range(5) for y in range(5) if (x, y) != (0, 0)
    ]
    target = rng.choice(targets)
    x = y = 0
    heading = 0  # 0=N, 1=E, 2=S, 3=W
    moves: list[str] = []
    delta = {0: (0, 1), 1: (1, 0), 2: (0, -1), 3: (-1, 0)}

    def turn_to(desired: int) -> None:
        nonlocal heading
        difference = (desired - heading) % 4
        if difference == 1:
            moves.append("turn right")
            heading = desired
        elif difference == 3:
            moves.append("turn left")
            heading = desired
        elif difference == 2:
            moves.extend(("turn right", "turn right"))
            heading = desired

    def forward() -> None:
        nonlocal x, y
        dx, dy = delta[heading]
        nx, ny = x + dx, y + dy
        if 0 <= nx <= 4 and 0 <= ny <= 4:
            x, y = nx, ny
            moves.append("forward 1")

    while (x, y) != target:
        dx = target[0] - x
        dy = target[1] - y
        if abs(dx) >= abs(dy) and dx:
            desired = 1 if dx > 0 else 3
        elif dy:
            desired = 0 if dy > 0 else 2
        else:
            desired = 1 if dx > 0 else 3
        turn_to(desired)
        forward()

    loops = int(round(_clamp_difficulty(difficulty) * 3))
    for _ in range(loops):
        free = [
            direction
            for direction, (dx, dy) in delta.items()
            if 0 <= x + dx <= 4 and 0 <= y + dy <= 4
        ]
        excursion = rng.choice(free)
        turn_to(excursion)
        forward()
        turn_to((excursion + 2) % 4)
        forward()

    public = {
        "task": "navigation",
        "moves": moves,
        "grid": [5, 5],
        "start": [0, 0],
        "facing": "north",
        "prompt": (
            "Start at cell [0, 0] facing north. Row 0 is the south edge and row 4 is "
            "the north edge. Walls block movement. Report the final cell [column, row]."
        ),
    }
    answer = {"cell": [x, y]}
    return public, answer


def _scene(difficulty: float, rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    count = 3 + int(round(_clamp_difficulty(difficulty) * 5))
    chosen = rng.sample(_SCENE_OBJECTS, count)
    attributes = ("left", "right", "centre", "high", "low")
    objects = [
        {
            "object": obj,
            "attribute": rng.choice(_SCENE_ATTRIBUTES),
            "position": rng.choice(attributes),
        }
        for obj in chosen
    ]
    lines = [
        f"{item['object']}: {item['attribute']} at {item['position']}" for item in objects
    ]
    public = {
        "task": "scene",
        "scene": "In the room: " + "; ".join(lines) + ".",
        "prompt": (
            "List the objects and attributes you can reconstruct. Position words are scene "
            "context only and are not scored."
        ),
        "response_format": {"objects": ["object", "attribute"]},
        "scored_attributes": ["object", "attribute"],
    }
    answer = {"objects": objects}
    return public, answer


def _source(difficulty: float, rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    count = 3 + int(round(_clamp_difficulty(difficulty) * 3))
    study = rng.sample(_WORDS, count)
    probe_seen = rng.random() < 0.5
    probe = rng.choice(study) if probe_seen else rng.choice([w for w in _WORDS if w not in study])
    public = {
        "task": "source",
        "study": study,
        "probe": probe,
        "prompt": "Was the probe word in the study list?",
        "options": ["seen", "new"],
    }
    answer = {"source": "seen" if probe_seen else "new"}
    return public, answer


def _sequence(difficulty: float, rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    length = 3 + int(round(_clamp_difficulty(difficulty) * 4))
    sequence = [rng.choice(_SYMBOLS) for _ in range(length)]
    public = {
        "task": "sequence",
        "sequence": sequence,
        "prompt": "Reconstruct the symbol order.",
        "response_format": {"sequence": ["symbol", "..."]},
    }
    answer = {"sequence": sequence}
    return public, answer


_FOLD_LABELS = {
    ("x", "left"): "fold the left column onto the centre",
    ("x", "right"): "fold the right column onto the centre",
    ("y", "top"): "fold the top row onto the centre",
    ("y", "bottom"): "fold the bottom row onto the centre",
}


def _fold_cells(cells: set[tuple[int, int]], axis: str, side: str) -> set[tuple[int, int]]:
    mapped: set[tuple[int, int]] = set()
    for x, y in cells:
        if axis == "x" and side == "left" and x == 0:
            mapped.add((1, y))
        elif axis == "x" and side == "right" and x == 2:
            mapped.add((1, y))
        elif axis == "y" and side == "top" and y == 0:
            mapped.add((x, 1))
        elif axis == "y" and side == "bottom" and y == 2:
            mapped.add((x, 1))
        else:
            mapped.add((x, y))
    return mapped


def _cells_label(cells: set[tuple[int, int]]) -> str:
    return " · ".join(f"({x},{y})" for x, y in sorted(cells, key=lambda item: (item[1], item[0])))


def _fold(difficulty: float, rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    fold_count = 1 + int(round(_clamp_difficulty(difficulty) * 2))
    fold_count = min(fold_count, 3)
    all_cells = {(x, y) for x in range(3) for y in range(3)}
    folds: list[tuple[str, str]] = []
    footprint = set(all_cells)
    for _ in range(fold_count):
        xs = {x for x, _ in footprint}
        ys = {y for _, y in footprint}
        candidates = []
        if 0 in xs:
            candidates.append(("x", "left"))
        if 2 in xs:
            candidates.append(("x", "right"))
        if 0 in ys:
            candidates.append(("y", "top"))
        if 2 in ys:
            candidates.append(("y", "bottom"))
        if not candidates:
            break
        fold = rng.choice(candidates)
        folds.append(fold)
        footprint = _fold_cells(footprint, *fold)
    punch = rng.choice(sorted(footprint))
    pierced = set()
    for cell in all_cells:
        current = cell
        for axis, side in folds:
            current = next(iter(_fold_cells({current}, axis, side)))
        if current == punch:
            pierced.add(cell)
    correct = _cells_label(pierced)
    labels = {correct}
    if len(pierced) > 1:
        dropped = set(pierced)
        dropped.remove(sorted(pierced)[0])
        labels.add(_cells_label(dropped))
    outside = next(
        ((x, y) for x in range(3) for y in range(3) if (x, y) not in pierced),
        None,
    )
    if outside is not None:
        labels.add(_cells_label(pierced | {outside}))
    shifted = {(min(2, x + 1), y) for x, y in pierced}
    labels.add(_cells_label(shifted))
    # Keep exactly four distinct choices, filling deterministically if a collision occurred.
    for x in range(3):
        for y in range(3):
            if len(labels) >= 4:
                break
            candidate = _cells_label({(x, y)})
            if candidate not in labels:
                labels.add(candidate)
    options = sorted(labels)
    rng.shuffle(options)
    public = {
        "task": "choice",
        "folds": [_FOLD_LABELS[fold] for fold in folds],
        "punch": list(punch),
        "prompt": "Which cells are pierced after unfolding?",
        "options": options,
    }
    answer = {"choice": correct}
    return public, answer


def _pegs_label(pegs: dict[str, list[str]]) -> str:
    parts = []
    for peg in ("peg_1", "peg_2"):
        blocks = " · ".join(pegs[peg]) if pegs[peg] else "—"
        parts.append(f"{peg.replace('_', ' ').title()}: {blocks}")
    return " | ".join(parts)


def _assembly(difficulty: float, rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    move_count = 2 + int(round(_clamp_difficulty(difficulty) * 3))
    initial: dict[str, list[str]] = {}
    pegs: dict[str, list[str]] = {}
    moves: list[dict[str, str]] = []
    for _ in range(100):
        order = list("ABC")
        rng.shuffle(order)
        split = rng.randint(1, 2)
        pegs = {"peg_1": order[:split], "peg_2": order[split:]}
        initial = {peg: list(blocks) for peg, blocks in pegs.items()}
        moves = []
        for _ in range(min(move_count, 5)):
            sources = [peg for peg, blocks in pegs.items() if blocks]
            source = rng.choice(sources)
            target = "peg_2" if source == "peg_1" else "peg_1"
            block = pegs[source].pop()
            pegs[target].append(block)
            moves.append({"from": source, "to": target})
        if _pegs_label(pegs) != _pegs_label(initial):
            break
    correct = _pegs_label(pegs)
    labels = {correct}
    reversed_one = {**pegs, "peg_1": list(reversed(pegs["peg_1"]))}
    labels.add(_pegs_label(reversed_one))
    reversed_two = {**pegs, "peg_2": list(reversed(pegs["peg_2"]))}
    labels.add(_pegs_label(reversed_two))
    if pegs["peg_1"] and pegs["peg_2"]:
        swapped_top = {
            "peg_1": [*pegs["peg_1"][:-1], pegs["peg_2"][-1]],
            "peg_2": [*pegs["peg_2"][:-1], pegs["peg_1"][-1]],
        }
        labels.add(_pegs_label(swapped_top))
    attempts = 0
    while len(labels) < 4 and attempts < 60:
        attempts += 1
        perm = list("ABC")
        rng.shuffle(perm)
        cut = rng.randint(1, 2)
        labels.add(_pegs_label({"peg_1": perm[:cut], "peg_2": perm[cut:]}))
    options = sorted(labels)
    rng.shuffle(options)
    public = {
        "task": "choice",
        "initial": {peg: list(blocks) for peg, blocks in initial.items()},
        "moves": [
            f"Move the top block from {move['from'].replace('_', ' ')} to {move['to'].replace('_', ' ')}"
            for move in moves
        ],
        "prompt": (
            "Which configuration results? Each peg lists blocks bottom to top; the "
            "first block is the bottom one."
        ),
        "response_format": {"choice": "bottom-to-top per peg"},
        "options": options,
    }
    answer = {"choice": correct}
    return public, answer


_GENERATORS = {
    "rotation-v1": _rotation,
    "navigation-v1": _navigation,
    "scene-recall-v1": _scene,
    "source-attribution-v1": _source,
    "sequence-order-v1": _sequence,
    "fold-v1": _fold,
    "assembly-v1": _assembly,
}


def generate_item(exercise_id: str, difficulty: float, seed: int) -> tuple[dict[str, Any], dict[str, Any]]:
    generator = _GENERATORS.get(exercise_id)
    if generator is None:
        raise ValueError(f"unknown exercise: {exercise_id}")
    return generator(_clamp_difficulty(difficulty), random.Random(seed))


def _norm(value: Any) -> str:
    return str(value).strip().lower()


def _scene_score(answer: dict[str, Any], response: dict[str, Any]) -> float:
    expected = {_norm(o["object"]): _norm(o["attribute"]) for o in answer["objects"]}
    raw = response.get("objects", [])
    if not isinstance(raw, list):
        return 0.0
    given: dict[str, str] = {}
    duplicates = 0
    for item in raw:
        if isinstance(item, dict):
            obj = _norm(item.get("object", ""))
            attr = _norm(item.get("attribute", ""))
        elif isinstance(item, str):
            obj, attr = _norm(item), ""
        else:
            continue
        if not obj:
            continue
        if obj in given:
            if given[obj] != attr:
                return 0.0
            duplicates += 1
            continue
        given[obj] = attr
    if not given:
        return 0.0
    expected_pairs = {(obj, attr) for obj, attr in expected.items()}
    given_pairs = {(obj, attr) for obj, attr in given.items()}
    matched = expected_pairs & given_pairs
    if not matched:
        return 0.0
    precision = len(matched) / (len(given_pairs) + duplicates)
    recall = len(matched) / len(expected_pairs)
    return round(2 * precision * recall / (precision + recall), 4)


def _sequence_score(answer: dict[str, Any], response: dict[str, Any]) -> float:
    expected = [_norm(v) for v in answer["sequence"]]
    raw = response.get("sequence", [])
    if not isinstance(raw, list):
        return 0.0
    given = [_norm(v) for v in raw]
    if not given:
        return 0.0
    hits = sum(1 for a, b in zip(expected, given) if a == b)
    return round(hits / max(len(expected), len(given)), 4)


def score_item(
    exercise_id: str, answer: dict[str, Any], response: dict[str, Any]
) -> tuple[float, bool, str]:
    if exercise_id == "scene-recall-v1":
        score = _scene_score(answer, response)
        correct = score >= 0.6
        feedback = (
            "Reconstruction recorded. Compare missing details with the scene before the next trial."
            if score < 0.6
            else "Reconstruction recorded with most studied details present."
        )
        return score, correct, feedback
    if exercise_id == "sequence-order-v1":
        score = _sequence_score(answer, response)
        raw = response.get("sequence", [])
        correct = (
            isinstance(raw, list)
            and len(raw) == len(answer["sequence"])
            and score >= 0.8
        )
        feedback = (
            "Order reconstructed. Try grouping the symbols into two chunks next time."
            if not correct
            else "Order reconstructed accurately."
        )
        return score, correct, feedback
    if exercise_id == "rotation-v1":
        given = _norm(response.get("relation", ""))
        correct = given == _norm(answer["relation"])
        feedback = (
            f"The right grid was {answer['relation']}."
            if not correct
            else "Correct transformation judgement."
        )
        return (1.0 if correct else 0.0), correct, feedback
    if exercise_id == "navigation-v1":
        raw = response.get("cell")
        given = None
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            if all(
                isinstance(value, int)
                and not isinstance(value, bool)
                and 0 <= value <= 4
                for value in raw
            ):
                given = (raw[0], raw[1])
        correct = given == tuple(answer["cell"])
        feedback = (
            f"The final cell was {answer['cell']}."
            if not correct
            else "Correct final cell."
        )
        return (1.0 if correct else 0.0), correct, feedback
    if exercise_id == "source-attribution-v1":
        given = _norm(response.get("source", ""))
        correct = given == _norm(answer["source"])
        feedback = "Attribution recorded." if correct else f"The probe was {answer['source']}."
        return (1.0 if correct else 0.0), correct, feedback
    if exercise_id == "fold-v1":
        given = _norm(response.get("choice", ""))
        correct = given == _norm(answer["choice"])
        feedback = (
            "The unfolded holes are " + answer["choice"] + "."
            if not correct
            else "Correct unfolded hole pattern."
        )
        return (1.0 if correct else 0.0), correct, feedback
    if exercise_id == "assembly-v1":
        given = _norm(response.get("choice", ""))
        correct = given == _norm(answer["choice"])
        feedback = (
            "The final configuration is " + answer["choice"] + "."
            if not correct
            else "Correct final configuration."
        )
        return (1.0 if correct else 0.0), correct, feedback
    raise ValueError(f"unknown exercise: {exercise_id}")


def difficulty_label(difficulty: float) -> str:
    value = _clamp_difficulty(difficulty)
    if value < 0.34:
        return "foundation"
    if value < 0.67:
        return "developing"
    return "stretch"


def expected_chance(exercise_id: str) -> float | None:
    """Return a single defined chance level, or None when no scalar is justified."""
    if exercise_id in {"rotation-v1", "source-attribution-v1"}:
        return 0.5
    if exercise_id == "navigation-v1":
        return 1 / 25
    if exercise_id == "fold-v1":
        return 0.25
    if exercise_id == "assembly-v1":
        return 0.25
    return None


def normalise_difficulty(value: float) -> float:
    if math.isnan(value):
        return 0.5
    return _clamp_difficulty(value)
