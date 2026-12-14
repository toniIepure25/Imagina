"""EIDOLON: deterministic procedural worlds and rehearsal scenarios.

Only local procedural generation is available. No image, video, or 3D generative provider is
claimed, and no remote provider is called. Every world carries its seed, template, and provider so
the same specification can be regenerated and inspected. Scenarios are labelled simulations, not
predictions of future events.
"""
from __future__ import annotations

import copy
import math
import random
import re
from typing import Any, Mapping

WORLD_TEMPLATES: dict[str, dict[str, Any]] = {
    "presentation_hall": {
        "title": "Presentation hall",
        "summary": "A small auditorium with a lit stage, seating, and a back projection wall.",
        "palette": ["#0b1020", "#1b2a4a", "#e8d9b0", "#7f8fa6"],
        "objects": [
            ("stage", "raised platform", 0.0, 0.4, -4.0),
            ("podium", "lectern", 0.0, 0.9, -3.0),
            ("screen", "projection wall", 0.0, 3.0, -6.0),
            ("seat", "auditorium row", -3.0, 0.0, 2.0),
            ("seat", "auditorium row", 3.0, 0.0, 2.0),
            ("light", "warm key light", 0.0, 4.0, -2.0),
        ],
        "ambience": "room_tone",
    },
    "gallery": {
        "title": "Quiet gallery",
        "summary": "A long gallery with daylight, framed works, and a polished floor.",
        "palette": ["#f4f1ea", "#c9c2b6", "#2b2b2b", "#8a9a8b"],
        "objects": [
            ("wall", "north wall", 0.0, 2.0, -5.0),
            ("frame", "framed work", -3.0, 1.8, -4.9),
            ("frame", "framed work", 3.0, 1.8, -4.9),
            ("bench", "oak bench", 0.0, 0.0, 0.0),
            ("window", "skylight", 0.0, 5.0, 1.0),
        ],
        "ambience": "gallery_hush",
    },
    "forest_clearing": {
        "title": "Forest clearing",
        "summary": "A moss clearing at dusk with a ring of trees and distant birds.",
        "palette": ["#101a13", "#27402c", "#b7a27a", "#6f8f7a"],
        "objects": [
            ("tree", "birch", -6.0, 0.0, -2.0),
            ("tree", "pine", 5.0, 0.0, -4.0),
            ("stone", "flat stone", 0.0, 0.0, 0.0),
            ("light", "dusk sky", 0.0, 8.0, 0.0),
        ],
        "ambience": "forest_dusk",
    },
    "rooftop": {
        "title": "Rooftop at blue hour",
        "summary": "A rooftop terrace above a quiet city with planters and a low parapet.",
        "palette": ["#0d1b2a", "#3a506b", "#e0a458", "#9aa5b1"],
        "objects": [
            ("parapet", "low wall", 0.0, 0.5, -4.0),
            ("planter", "herb planter", -2.0, 0.0, 0.0),
            ("chair", "canvas chair", 2.0, 0.0, 1.0),
            ("light", "string light", 1.0, 2.5, 0.0),
        ],
        "ambience": "city_blue_hour",
    },
}

SCENARIOS: dict[str, dict[str, Any]] = {
    "public_speaking": {
        "title": "Presentation rehearsal",
        "summary": (
            "A staged rehearsal of a short presentation: settling, opening, a decision point, "
            "delivery, and questions. This is a simulation, not a prediction of the real event."
        ),
        "default_world": "presentation_hall",
        "stages": [
            {
                "stage_id": "arrive",
                "title": "Arrive and orient",
                "objective": "Notice the room, choose a stance, and settle your breathing.",
                "prompt": "Walk to the mark. Look at the room before you begin.",
                "duration_seconds": 45,
                "decision_points": [],
            },
            {
                "stage_id": "opening",
                "title": "Opening line",
                "objective": "Deliver a first sentence that states the point in one breath.",
                "prompt": "Say your opening line at a comfortable pace.",
                "duration_seconds": 60,
                "decision_points": [
                    {
                        "decision_id": "pace",
                        "prompt": "The room is quiet. Do you slow down or keep pace?",
                        "options": ["slow down", "keep pace"],
                        "reactions": {
                            "slow down": {
                                "character_id": "host",
                                "line": "Good. Pause, breathe, and let the room catch up.",
                            },
                            "keep pace": {
                                "character_id": "host",
                                "line": "Keep the thread. One sentence at a time.",
                            },
                        },
                    }
                ],
            },
            {
                "stage_id": "delivery",
                "title": "Main delivery",
                "objective": "Keep one clear through-line and one concrete example.",
                "prompt": "Continue for two minutes. Pause after each main point.",
                "duration_seconds": 120,
                "decision_points": [],
            },
            {
                "stage_id": "questions",
                "title": "Questions",
                "objective": "Hear the question fully, then answer briefly.",
                "prompt": "Invite one question and answer it in three sentences.",
                "duration_seconds": 90,
                "decision_points": [
                    {
                        "decision_id": "unknown",
                        "prompt": "A question is outside your prepared material.",
                        "options": ["acknowledge and bridge", "answer directly", "ask for clarification"],
                        "reactions": {
                            "acknowledge and bridge": {
                                "character_id": "audience_member",
                                "line": "That helps. Can you connect it to your main point?",
                            },
                            "answer directly": {
                                "character_id": "audience_member",
                                "line": "Fair enough. I will take that as your answer.",
                            },
                            "ask for clarification": {
                                "character_id": "audience_member",
                                "line": "Of course. I am asking how it works in practice.",
                            },
                        },
                    }
                ],
            },
            {
                "stage_id": "close",
                "title": "Close and exit",
                "objective": "End on the through-line and leave the stage calmly.",
                "prompt": "Give your closing sentence, thank the room, and step back.",
                "duration_seconds": 45,
                "decision_points": [],
            },
        ],
        "characters": [
            {
                "character_id": "host",
                "name": "Host",
                "role": "introduces you and keeps time",
                "objective": "Keep the session on time and make the speaker feel expected.",
                "kind": "scripted",
                "lines": ["Thanks for joining us. The floor is yours.", "We have time for one question."],
            },
            {
                "character_id": "audience_member",
                "name": "Audience member",
                "role": "asks one prepared question",
                "objective": "Test one concrete example without hostility.",
                "kind": "scripted",
                "lines": ["Could you give an example of how that works in practice?"],
            },
        ],
    },
    "interview": {
        "title": "Interview rehearsal",
        "summary": "A structured interview rehearsal with a scripted interviewer and two decision points.",
        "default_world": "rooftop",
        "stages": [
            {
                "stage_id": "greet",
                "title": "Greeting",
                "objective": "Settle and make one clear opening statement.",
                "prompt": "Introduce yourself in two sentences.",
                "duration_seconds": 45,
                "decision_points": [],
            },
            {
                "stage_id": "example",
                "title": "Concrete example",
                "objective": "Answer with one situation, one action, and one result.",
                "prompt": "Describe a recent example relevant to the role.",
                "duration_seconds": 120,
                "decision_points": [
                    {
                        "decision_id": "detail",
                        "prompt": "You have more detail than time.",
                        "options": ["summarize", "give one detail", "offer to follow up"],
                        "reactions": {
                            "summarize": {
                                "character_id": "interviewer",
                                "line": "Thank you. Could you make that one step more concrete?",
                            },
                            "give one detail": {
                                "character_id": "interviewer",
                                "line": "That is the detail I was looking for.",
                            },
                            "offer to follow up": {
                                "character_id": "interviewer",
                                "line": "That works. We can revisit it.",
                            },
                        },
                    }
                ],
            },
            {
                "stage_id": "questions",
                "title": "Your questions",
                "objective": "Ask one question that matters to your decision.",
                "prompt": "Ask the interviewer one question.",
                "duration_seconds": 60,
                "decision_points": [],
            },
        ],
        "characters": [
            {
                "character_id": "interviewer",
                "name": "Interviewer",
                "role": "asks structured questions",
                "objective": "Assess one concrete example and leave room for a clear answer.",
                "kind": "scripted",
                "lines": ["Walk me through a recent example.", "What questions do you have for us?"],
            }
        ],
    },
    "spatial_practice": {
        "title": "Spatial walkthrough",
        "summary": "A first-person walkthrough of a rebuilt space for spatial mental rehearsal.",
        "default_world": "gallery",
        "stages": [
            {
                "stage_id": "survey",
                "title": "Survey",
                "objective": "Walk the space and note three landmarks.",
                "prompt": "Move through the room and choose three landmarks.",
                "duration_seconds": 90,
                "decision_points": [],
            },
            {
                "stage_id": "recall",
                "title": "Recall the route",
                "objective": "Reconstruct the route from memory before moving.",
                "prompt": "Pause and imagine the route you just walked.",
                "duration_seconds": 60,
                "decision_points": [],
            },
        ],
        "characters": [],
    },
}

GENERATION_PROVIDERS: tuple[dict[str, Any], ...] = (
    {
        "provider_id": "procedural-local",
        "kind": "world_grammar",
        "status": "available",
        "description": "Deterministic local scene spec from the built-in world grammar.",
        "sends_data_off_device": False,
    },
    {
        "provider_id": "diffusion-local",
        "kind": "image",
        "status": "unavailable",
        "description": "No local diffusion runtime is installed in this environment.",
        "sends_data_off_device": False,
    },
    {
        "provider_id": "remote-image",
        "kind": "image",
        "status": "disabled",
        "description": "Remote generation requires explicit configuration and consent; never enabled by default.",
        "sends_data_off_device": True,
    },
    {
        "provider_id": "tts-local",
        "kind": "audio",
        "status": "unavailable",
        "description": "No local text-to-speech runtime is installed; narration is displayed as text.",
        "sends_data_off_device": False,
    },
)


_TIME_ATMOSPHERE = {
    "dawn": ("#e8b9a0", 0.55),
    "day": ("#a9c7e8", 1.0),
    "evening": ("#5b4a6b", 0.62),
    "night": ("#0a1020", 0.3),
}
_WEATHER_ATMOSPHERE = {
    "clear": ("#cfe2f3", 0.0, "none"),
    "rain": ("#7d93a8", 0.25, "rain"),
    "fog": ("#b9bec4", 0.65, "none"),
}


def atmosphere_spec(time_of_day: str, weather: str) -> dict[str, Any]:
    """Deterministic presentation derived from atmosphere labels.

    Unknown labels fall back to neutral values rather than raising: the saved-world API accepts
    short free-text labels, and an unrecognised label must still produce a valid scene.
    """
    sky, intensity = _TIME_ATMOSPHERE.get(time_of_day.strip().lower(), ("#6b7280", 0.8))
    fill, fog_density, precipitation = _WEATHER_ATMOSPHERE.get(
        weather.strip().lower(), ("#9aa5b1", 0.0, "none")
    )
    return {
        "sky": sky,
        "fill": fill,
        "intensity": intensity,
        "fog_density": fog_density,
        "precipitation": precipitation,
    }


def generate_world(template_id: str, seed: int, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    template = WORLD_TEMPLATES.get(template_id)
    if template is None:
        raise ValueError(f"unknown world template: {template_id}")
    rng = random.Random(seed)
    options = dict(params or {})
    time_of_day = str(options.get("time_of_day", "evening"))
    weather = str(options.get("weather", "clear"))
    objects = []
    for index, (kind, label, x, y, z) in enumerate(template["objects"]):
        jitter = 0.0 if index == 0 else 0.25
        objects.append(
            {
                "object_id": f"{template_id}-{index:02d}",
                "kind": kind,
                "label": label,
                "position": [
                    round(x + rng.uniform(-jitter, jitter), 3),
                    round(y, 3),
                    round(z + rng.uniform(-jitter, jitter), 3),
                ],
                "scale": round(rng.uniform(0.9, 1.15), 3),
                "interactive": kind in {"podium", "frame", "bench", "chair", "stone"},
            }
        )
    world_id = f"world-{template_id}-{seed}"
    atmosphere = atmosphere_spec(time_of_day, weather)
    return {
        "world_id": world_id,
        "template_id": template_id,
        "name": template["title"],
        "summary": template["summary"],
        "seed": seed,
        "provider": "procedural-local",
        "generation_status": "available",
        "time_of_day": time_of_day,
        "weather": weather,
        "palette": [atmosphere["sky"], *template["palette"][1:]],
        "objects": objects,
        "lighting": {
            "key": atmosphere["sky"],
            "fill": atmosphere["fill"],
            "intensity": atmosphere["intensity"],
            "fog_density": atmosphere["fog_density"],
            "precipitation": atmosphere["precipitation"],
        },
        "atmosphere": atmosphere,
        "audio": {"ambience": template["ambience"], "spatial": False, "status": "descriptor_only"},
        "provenance": {
            "generator": "imagina.eidolon.world_grammar",
            "version": "eidolon-world-v1",
            "deterministic": True,
            "note": "Procedural specification, not a photorealistic generated image or scan.",
        },
    }


AUTHORED_KINDS = frozenset(
    {
        "wall",
        "window",
        "frame",
        "bench",
        "light",
        "tree",
        "seat",
        "podium",
        "stage",
        "screen",
        "stone",
        "parapet",
        "planter",
        "chair",
    }
)


def with_authored_props(
    world: dict[str, Any], props: list[Mapping[str, Any]]
) -> dict[str, Any]:
    """Append user-positioned props without changing the generated specification."""
    if len(props) > 8:
        raise ValueError("at most 8 authored props are allowed")
    result = copy.deepcopy(world)
    existing = {obj["object_id"] for obj in result["objects"]}
    for index, prop in enumerate(props, start=1):
        if not isinstance(prop, Mapping):
            raise ValueError("authored prop must be an object")
        kind = str(prop.get("kind", "")).strip()
        label = str(prop.get("label", "")).strip()
        if kind not in AUTHORED_KINDS:
            raise ValueError(f"unsupported authored prop kind: {kind}")
        if not label or len(label) > 40:
            raise ValueError("authored prop label must be 1-40 characters")
        raw_interaction = prop.get("interaction", "")
        if not isinstance(raw_interaction, str):
            raise ValueError("authored prop interaction must be text")
        interaction = " ".join(raw_interaction.split())
        if len(interaction) > 160:
            raise ValueError("authored prop interaction must be at most 160 characters")
        try:
            x, y, z = (float(prop.get(axis, 0.0)) for axis in ("x", "y", "z"))
            rotation_deg = float(prop.get("rotation_deg", 0.0))
            scale = float(prop.get("scale", 1.0))
        except (TypeError, ValueError) as exc:
            raise ValueError("authored prop geometry must be numeric") from exc
        if not all(-8.0 <= value <= 8.0 for value in (x, y, z)):
            raise ValueError("authored prop position must be within ±8 m")
        if not math.isfinite(rotation_deg) or not -180.0 <= rotation_deg <= 180.0:
            raise ValueError("authored prop rotation must be within ±180 degrees")
        if not math.isfinite(scale) or not 0.5 <= scale <= 2.5:
            raise ValueError("authored prop scale must be between 0.5 and 2.5")
        requested_id = prop.get("object_id")
        if requested_id is None:
            object_id = next(
                f"authored-{candidate:02d}"
                for candidate in range(1, 100)
                if f"authored-{candidate:02d}" not in existing
            )
        else:
            object_id = str(requested_id)
            if not re.fullmatch(r"authored-\d{2}", object_id):
                raise ValueError(f"invalid authored prop id: {object_id}")
            if object_id in existing:
                raise ValueError(f"duplicate authored prop id: {object_id}")
        existing.add(object_id)
        result["objects"].append(
            {
                "object_id": object_id,
                "kind": kind,
                "label": label,
                "position": [round(x, 3), round(y, 3), round(z, 3)],
                "rotation_deg": round(rotation_deg, 3),
                "scale": round(scale, 3),
                "interaction": interaction,
                "interactive": kind in {"podium", "frame", "bench", "chair", "stone"},
                "authored": True,
            }
        )
    result["provenance"]["authored_props"] = len(props)
    result["provenance"]["authored_note"] = (
        "User-positioned props appended to the generated specification; generated objects are unchanged."
    )
    return result


def authored_props(world: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "object_id": obj["object_id"],
            "kind": obj["kind"],
            "label": obj["label"],
            "x": obj["position"][0],
            "y": obj["position"][1],
            "z": obj["position"][2],
            "rotation_deg": obj.get("rotation_deg", 0.0),
            "scale": obj.get("scale", 1.0),
            "interaction": obj.get("interaction", ""),
        }
        for obj in world.get("objects", [])
        if obj.get("authored")
    ]


def scenario_public(scenario_id: str) -> dict[str, Any]:
    scenario = SCENARIOS.get(scenario_id)
    if scenario is None:
        raise ValueError(f"unknown scenario: {scenario_id}")
    return {
        "scenario_id": scenario_id,
        "title": scenario["title"],
        "summary": scenario["summary"],
        "default_world": scenario["default_world"],
        "simulation_disclosure": "This is a scripted simulation, not a prediction of real events.",
        "stages": scenario["stages"],
        "characters": scenario["characters"],
        "interaction_mode": "scripted",
    }


REHEARSAL_DIFFICULTIES: dict[str, dict[str, Any]] = {
    "guided": {
        "label": "Guided",
        "objective_visible": True,
        "support_note": "The stage objective stays visible, and you can pause at any time.",
    },
    "standard": {
        "label": "Standard",
        "objective_visible": True,
        "support_note": "The stage objective is visible before you complete the stage.",
    },
    "challenging": {
        "label": "Challenging",
        "objective_visible": False,
        "support_note": (
            "The stage objective is hidden until you reveal it or complete the stage. "
            "This is a scaffolding choice, not a validated difficulty manipulation."
        ),
    },
}


def scripted_alternatives(
    scenario: Mapping[str, Any], stage_id: str, decision: str | None
) -> list[dict[str, str]]:
    if decision is None:
        return []
    for stage in scenario.get("stages", []):
        if stage.get("stage_id") != stage_id:
            continue
        for point in stage.get("decision_points", []):
            reactions = point.get("reactions") or {}
            alternatives: list[dict[str, str]] = []
            for option, reaction in reactions.items():
                if option == decision or not isinstance(reaction, dict):
                    continue
                character_id = reaction.get("character_id")
                line = reaction.get("line")
                if not isinstance(character_id, str) or not isinstance(line, str):
                    continue
                if not line.strip():
                    continue
                alternatives.append(
                    {
                        "option": option,
                        "character_id": character_id,
                        "character_name": next(
                            (
                                character["name"]
                                for character in scenario.get("characters", [])
                                if character.get("character_id") == character_id
                            ),
                            character_id,
                        ),
                        "line": line.strip()[:300],
                    }
                )
            return alternatives[:2]
    return []


def scripted_reaction(
    scenario: Mapping[str, Any], stage_id: str, decision: str | None
) -> dict[str, str] | None:
    if decision is None:
        return None
    for stage in scenario.get("stages", []):
        if stage.get("stage_id") != stage_id:
            continue
        for point in stage.get("decision_points", []):
            reaction = (point.get("reactions") or {}).get(decision)
            if not isinstance(reaction, dict):
                continue
            character_id = reaction.get("character_id")
            line = reaction.get("line")
            if isinstance(character_id, str) and isinstance(line, str) and line.strip():
                return {
                    "character_id": character_id,
                    "character_name": next(
                        (
                            character["name"]
                            for character in scenario.get("characters", [])
                            if character.get("character_id") == character_id
                        ),
                        character_id,
                    ),
                    "line": line.strip()[:300],
                }
    return None


def validate_stage_progress(scenario_id: str, completed: list[str]) -> dict[str, Any]:
    scenario = SCENARIOS.get(scenario_id)
    if scenario is None:
        raise ValueError(f"unknown scenario: {scenario_id}")
    return validate_scenario_progress(scenario_id, scenario, completed)


def validate_scenario_progress(
    scenario_id: str, scenario: Mapping[str, Any], completed: list[str]
) -> dict[str, Any]:
    order = [stage["stage_id"] for stage in scenario["stages"]]
    if len(set(completed)) != len(completed):
        raise ValueError("completed stages contain duplicates")
    for stage in completed:
        if stage not in order:
            raise ValueError(f"unknown stage: {stage}")
    position = 0
    for stage in completed:
        if order.index(stage) != position:
            raise ValueError("stages must be completed in order")
        position += 1
    return {
        "scenario_id": scenario_id,
        "completed": completed,
        "next_stage": order[position] if position < len(order) else None,
        "complete": position == len(order),
    }


def build_custom_scenario(
    title: str,
    summary: str,
    default_world: str,
    stages: list[Mapping[str, Any]],
    character_name: str = "",
) -> dict[str, Any]:
    if not 2 <= len(stages) <= 6:
        raise ValueError("a custom scenario needs 2 to 6 stages")
    partner = re.sub(r"\s+", " ", character_name.strip())
    if len(partner) > 40:
        raise ValueError("the scene partner name is too long")
    normalized: list[dict[str, Any]] = []
    for index, stage in enumerate(stages):
        title_value = str(stage.get("title", "")).strip()
        objective = str(stage.get("objective", "")).strip()
        prompt = str(stage.get("prompt", "")).strip()
        if not title_value or not objective or not prompt:
            raise ValueError(f"stage {index + 1} needs a title, objective, and prompt")
        if len(title_value) > 80 or len(objective) > 300 or len(prompt) > 300:
            raise ValueError(f"stage {index + 1} text is too long")
        decision_prompt = str(stage.get("decision_prompt", "")).strip()
        options: list[str] = []
        seen_options: set[str] = set()
        for raw_option in stage.get("options", []):
            option = str(raw_option).strip()
            if not option:
                continue
            if len(option) > 60:
                raise ValueError(f"stage {index + 1} options must be at most 60 characters")
            folded = option.casefold()
            if folded in seen_options:
                raise ValueError(f"stage {index + 1} options must be distinct")
            seen_options.add(folded)
            options.append(option)
        reaction_one = re.sub(r"\s+", " ", str(stage.get("reaction_one", "")).strip())
        reaction_two = re.sub(r"\s+", " ", str(stage.get("reaction_two", "")).strip())
        if len(reaction_one) > 160 or len(reaction_two) > 160:
            raise ValueError(f"stage {index + 1} character lines are too long")
        has_reaction = bool(reaction_one or reaction_two)
        if has_reaction and not partner:
            raise ValueError(f"stage {index + 1} has a character line but no scene partner name")
        if has_reaction and not decision_prompt:
            raise ValueError(f"stage {index + 1} needs a decision prompt for character lines")
        decisions: list[dict[str, Any]] = []
        if decision_prompt:
            if len(options) != 2:
                raise ValueError(f"stage {index + 1} needs exactly two options")
            decision: dict[str, Any] = {
                "decision_id": f"stage-{index + 1}-choice",
                "prompt": decision_prompt[:200],
                "options": options,
            }
            if has_reaction:
                if not reaction_one or not reaction_two:
                    raise ValueError(
                        f"stage {index + 1} needs a line for both options"
                    )
                decision["reactions"] = {
                    options[0]: {
                        "character_id": "partner",
                        "line": reaction_one,
                    },
                    options[1]: {
                        "character_id": "partner",
                        "line": reaction_two,
                    },
                }
            decisions.append(decision)
        normalized.append(
            {
                "stage_id": f"stage-{index + 1}",
                "title": title_value,
                "objective": objective,
                "prompt": prompt,
                "duration_seconds": 60,
                "decision_points": decisions,
            }
        )
    characters = [
        {
            "character_id": "self",
            "name": "You",
            "role": "participant",
            "objective": "Rehearse the authored situation without claiming it predicts the future.",
        }
    ]
    if partner:
        characters.append(
            {
                "character_id": "partner",
                "name": partner,
                "role": "scene_partner",
                "objective": "Authored scene partner with fixed lines; not an AI character.",
            }
        )
    return {
        "title": title.strip()[:100],
        "summary": summary.strip()[:300],
        "default_world": default_world,
        "stages": normalized,
        "characters": characters,
        "interaction_mode": "scripted",
    }
