import pytest

from app.core.platform.eidolon import generate_world
from app.evaluation.eidolon_fidelity import (
    benchmark,
    perturbation_cases,
    score_scene,
)

REFERENCE = [
    {
        "object_id": "a",
        "kind": "podium",
        "label": "speaker podium",
        "position": [0.0, 0.0, -1.0],
        "scale": 1.0,
        "rotation_deg": 0.0,
    },
    {
        "object_id": "b",
        "kind": "chair",
        "label": "audience chair",
        "position": [1.5, 0.0, 1.0],
        "scale": 1.0,
        "rotation_deg": 180.0,
    },
]


def test_identity_scores_perfectly():
    result = score_scene(REFERENCE, REFERENCE)
    assert result["composite_fidelity"] == 1.0
    assert result["constraint_violation_count"] == 0
    assert result["unwanted_objects"] == 0


def test_missing_object_reduces_recall_and_composite():
    result = score_scene(REFERENCE, REFERENCE[:1])
    assert result["object_recall"] == 0.5
    assert result["composite_fidelity"] < 1.0


def test_moved_object_reduces_attribute_and_spatial_accuracy():
    moved = [dict(REFERENCE[0]), dict(REFERENCE[1])]
    moved[0]["position"] = [3.5, 0.0, -1.0]
    result = score_scene(REFERENCE, moved)
    assert result["attribute_accuracy"] < 1.0
    assert result["spatial_accuracy"] < 1.0


def test_mislabel_is_not_free():
    relabelled = [dict(REFERENCE[0]), dict(REFERENCE[1])]
    relabelled[0]["label"] = "mislabeled"
    result = score_scene(REFERENCE, relabelled)
    assert result["attribute_accuracy"] < 1.0
    assert result["composite_fidelity"] < 1.0


def test_distractor_reduces_precision():
    result = score_scene(REFERENCE, REFERENCE + [dict(REFERENCE[0], object_id="extra")])
    assert result["object_precision"] == pytest.approx(2 / 3, abs=1e-4)
    assert result["unwanted_objects"] == 1


def test_out_of_bounds_and_overlap_are_violations():
    actual = [dict(REFERENCE[0], position=[9.0, 0.0, 0.0]), dict(REFERENCE[1])]
    result = score_scene(REFERENCE, actual)
    kinds = {item["kind"] for item in result["constraint_violations"]}
    assert "out_of_bounds" in kinds
    overlapping = [dict(REFERENCE[0]), dict(REFERENCE[0], object_id="dup")]
    assert "overlap" in {
        item["kind"] for item in score_scene(REFERENCE, overlapping)["constraint_violations"]
    }


def test_benchmark_orders_cases_by_expected_direction():
    result = benchmark("presentation_hall", 7)
    cases = result["cases"]
    assert result["authored_scene"]["composite_fidelity"] == 1.0
    assert cases["identity"]["composite_fidelity"] == 1.0
    assert cases["missing_object"]["object_f1"] < cases["identity"]["object_f1"]
    assert cases["added_distractor"]["object_precision"] < 1.0
    assert cases["moved_object"]["composite_fidelity"] < 1.0
    assert "not human" in result["note"]
    assert set(perturbation_cases(REFERENCE)) == set(cases)


def test_atmosphere_labels_change_visual_spec_deterministically():
    day = generate_world("gallery", 11, {"time_of_day": "day", "weather": "clear"})
    night = generate_world("gallery", 11, {"time_of_day": "night", "weather": "fog"})
    assert day["palette"][0] != night["palette"][0]
    assert day["lighting"]["intensity"] > night["lighting"]["intensity"]
    assert night["lighting"]["fog_density"] > 0.0
    again = generate_world("gallery", 11, {"time_of_day": "night", "weather": "fog"})
    assert again["lighting"] == night["lighting"]
    unknown = generate_world("gallery", 11, {"time_of_day": "twilight", "weather": "hail"})
    assert unknown["lighting"]["fog_density"] == 0.0
