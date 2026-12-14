"""HYPNOS: governed, non-clinical guided preparation.

Only deterministic narration templates are shipped. Three content classes are enabled:
general relaxation, guided imagery, and mental rehearsal. Experimental hypnosis and clinical
content remain disabled until independent expert review and an authorization gate exist. The
module never measures "hypnotic depth" and never suggests amnesia, loss of control, or memory
recovery.
"""
from __future__ import annotations

import hashlib
import json
import re
from enum import Enum
from typing import Any, Mapping

from app.core.platform.contracts import ConsentIn

PROTOCOL_VERSION = "hypnos-v1"


class ContentClass(str, Enum):
    GENERAL_RELAXATION = "general_relaxation"
    GUIDED_IMAGERY = "guided_imagery"
    MENTAL_REHEARSAL = "mental_rehearsal"
    EXPERIMENTAL = "experimental"
    EXPERT_APPROVED_HYPNOSIS = "expert_approved_hypnosis"
    CLINICAL = "clinical"


ENABLED_CLASSES: frozenset[ContentClass] = frozenset(
    {
        ContentClass.GENERAL_RELAXATION,
        ContentClass.GUIDED_IMAGERY,
        ContentClass.MENTAL_REHEARSAL,
    }
)

_PROHIBITED_PATTERNS = (
    r"\byou (?:will|must|can(?:not|'t)) (?:forget|sleep|obey)\b",
    r"\bforget (?:everything|this|what happened)\b",
    r"\bhidden memories?\b",
    r"\byou are (?:now )?(?:powerless|helpless)\b",
    r"\bcan(?:not|'t) (?:move|open your eyes|wake)\b",
    r"\bno (?:one|one) can (?:wake|stop) you\b",
    r"\brecover(?:ed)? (?:repressed )?memories\b",
)


class ProtocolDisabled(PermissionError):
    def __init__(self, protocol_id: str, reason: str) -> None:
        self.protocol_id = protocol_id
        self.reason = reason
        super().__init__(f"{protocol_id} is disabled: {reason}")


PROTOCOLS: dict[str, dict[str, Any]] = {    "calm-baseline-v1": {
        "protocol_id": "calm-baseline-v1",
        "version": PROTOCOL_VERSION,
        "title": "Settle and orient",
        "content_class": ContentClass.GENERAL_RELAXATION.value,
        "authorization": "enabled",
        "purpose": "Non-clinical relaxation and attention orientation before practice.",
        "duration_seconds": 240,
        "eligibility": "Adults who can sit comfortably and stop at any time.",
        "limitations": (
            "Not a treatment, not hypnosis, and not evidence of reduced anxiety. "
            "No physiological measure of relaxation is claimed."
        ),
        "steps": [
            {
                "index": 0,
                "kind": "orient",
                "title": "Orientation",
                "narration": (
                    "Sit comfortably and let your hands rest. Look around the room and name three "
                    "things you can see. You remain in control and can stop at any time."
                ),
                "duration_seconds": 40,
            },
            {
                "index": 1,
                "kind": "breathe",
                "title": "Even breathing",
                "narration": (
                    "Breathe in through your nose for about four counts, and out for about six. "
                    "Keep the pace comfortable; do not force the breath."
                ),
                "duration_seconds": 80,
            },
            {
                "index": 2,
                "kind": "body_scan",
                "title": "Brief body scan",
                "narration": (
                    "Notice your feet, your legs, your back against the chair, and your shoulders. "
                    "Where there is tension, let the muscles soften without changing your posture."
                ),
                "duration_seconds": 80,
            },
            {
                "index": 3,
                "kind": "orient",
                "title": "Return",
                "narration": (
                    "Bring your attention back to the room. Move your fingers. When you are ready, "
                    "open your eyes if they were closed."
                ),
                "duration_seconds": 40,
            },
        ],
    },
    "guided-scene-v1": {
        "protocol_id": "guided-scene-v1",
        "version": PROTOCOL_VERSION,
        "title": "Guided scene",
        "content_class": ContentClass.GUIDED_IMAGERY.value,
        "authorization": "enabled",
        "purpose": "A short, user-directed guided imagery exercise with no suggested loss of control.",
        "duration_seconds": 300,
        "eligibility": "Adults who are comfortable with quiet guided imagery.",
        "limitations": (
            "Imagery content is user-generated; vividness is self-reported and not a validated "
            "measure of imagery ability."
        ),
        "steps": [
            {
                "index": 0,
                "kind": "orient",
                "title": "Choose a place",
                "narration": (
                    "Choose a place that feels calm or interesting to you. It can be real or "
                    "invented. You are choosing it, and you can change it at any moment."
                ),
                "duration_seconds": 50,
            },
            {
                "index": 1,
                "kind": "imagery",
                "title": "Notice detail",
                "narration": (
                    "Notice one colour, one surface, and one sound in that place. There is no need "
                    "to make the image perfect; notice what is already there."
                ),
                "duration_seconds": 90,
            },
            {
                "index": 2,
                "kind": "imagery",
                "title": "Move through it",
                "narration": (
                    "Imagine moving one step through the place. What changes in the light, the "
                    "sound, or the distance between objects?"
                ),
                "duration_seconds": 90,
            },
            {
                "index": 3,
                "kind": "orient",
                "title": "Return",
                "narration": (
                    "Let the image go. Feel the chair and the floor. Name one thing you can see "
                    "now in the room."
                ),
                "duration_seconds": 70,
            },
        ],
    },
    "rehearsal-v1": {
        "protocol_id": "rehearsal-v1",
        "version": PROTOCOL_VERSION,
        "title": "Mental rehearsal",
        "content_class": ContentClass.MENTAL_REHEARSAL.value,
        "authorization": "enabled",
        "purpose": "Structured rehearsal of a user-chosen task sequence before an immersive scenario.",
        "duration_seconds": 300,
        "eligibility": "Adults rehearsing a non-emergency performance or presentation task.",
        "limitations": (
            "Rehearsal is not a guarantee of real-world performance. Outcome follow-up is "
            "correlational unless a controlled design is used."
        ),
        "steps": [
            {
                "index": 0,
                "kind": "orient",
                "title": "Name the sequence",
                "narration": (
                    "Name the first and last action of the task you are rehearsing. Keep the "
                    "sequence short enough to hold in mind."
                ),
                "duration_seconds": 60,
            },
            {
                "index": 1,
                "kind": "rehearsal",
                "title": "First person",
                "narration": (
                    "Imagine the sequence from your own eyes, in real time. Include one sensory "
                    "detail at the start and one at the end."
                ),
                "duration_seconds": 120,
            },
            {
                "index": 2,
                "kind": "rehearsal",
                "title": "Adjustment",
                "narration": (
                    "Replay one moment that felt uncertain, and choose a specific response. "
                    "Notice that you are choosing it, not being directed."
                ),
                "duration_seconds": 90,
            },
            {
                "index": 3,
                "kind": "orient",
                "title": "Return",
                "narration": "Return attention to the room and write down one sentence about the rehearsal.",
                "duration_seconds": 30,
            },
        ],
    },
    "hypnosis-research-v1": {
        "protocol_id": "hypnosis-research-v1",
        "version": PROTOCOL_VERSION,
        "title": "Self-hypnosis research protocol (gated)",
        "content_class": ContentClass.EXPERIMENTAL.value,
        "authorization": "disabled_pending_expert_review",
        "purpose": "Research-only protocol reserved for independent expert review.",
        "duration_seconds": 0,
        "eligibility": "Not available.",
        "limitations": "Disabled. No expert approval, ethics authorization, or validated depth measure exists.",
        "steps": [],
    },
    "clinical-hypnosis-v1": {
        "protocol_id": "clinical-hypnosis-v1",
        "version": PROTOCOL_VERSION,
        "title": "Clinical hypnosis (not authorized)",
        "content_class": ContentClass.CLINICAL.value,
        "authorization": "disabled_clinical_not_authorized",
        "purpose": "Not available and not implemented.",
        "duration_seconds": 0,
        "eligibility": "Not available.",
        "limitations": "Clinical use is prohibited by the current governance ceiling.",
        "steps": [],
    },
}


REVIEW_ROLES = (
    "clinical_psychologist",
    "research_scientist",
    "safety_reviewer",
    "other_qualified_reviewer",
)
REVIEW_DECISIONS = ("approved_with_scope", "rejected", "needs_changes")


AUTHORED_CONTENT_CLASSES = (
    ContentClass.GENERAL_RELAXATION.value,
    ContentClass.GUIDED_IMAGERY.value,
    ContentClass.MENTAL_REHEARSAL.value,
)
_AUTHORED_PROHIBITED = (
    r"\bhypno(?:sis|tic)\b",
    r"(?<!non-)(?<!Non-)\bclinical\b",
    r"\bdiagnos\w*\b",
    r"\bcures?\b",
    r"\btherap\w*\b",
)
MAX_AUTHORED_STEPS = 6
MAX_AUTHORED_SECONDS = 900


def _registry(extra: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    merged: dict[str, Any] = dict(PROTOCOLS)
    if extra:
        merged.update({str(key): value for key, value in extra.items()})
    return merged


def build_authored_protocol(payload: Mapping[str, Any], created_at: str) -> dict[str, Any]:
    """Validate and canonicalize a user-authored non-clinical protocol."""
    title = str(payload.get("title", "")).strip()
    purpose = str(payload.get("purpose", "")).strip()
    eligibility = str(payload.get("eligibility", "")).strip()
    limitations = str(payload.get("limitations", "")).strip()
    content_class = str(payload.get("content_class", ""))
    if content_class not in AUTHORED_CONTENT_CLASSES:
        raise ValueError("authored protocols must use an enabled non-clinical content class")
    if not 3 <= len(title) <= 80:
        raise ValueError("title must be 3-80 characters")
    if not 10 <= len(purpose) <= 300:
        raise ValueError("purpose must be 10-300 characters")
    if not 10 <= len(eligibility) <= 300:
        raise ValueError("eligibility must be 10-300 characters")
    if not 20 <= len(limitations) <= 400:
        raise ValueError("limitations must be 20-400 characters")
    raw_steps = payload.get("steps")
    if not isinstance(raw_steps, list) or not 1 <= len(raw_steps) <= MAX_AUTHORED_STEPS:
        raise ValueError(f"steps must contain 1-{MAX_AUTHORED_STEPS} entries")
    steps: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_steps):
        if not isinstance(raw, Mapping):
            raise ValueError("each step must be an object")
        step_title = str(raw.get("title", "")).strip()
        narration = str(raw.get("narration", "")).strip()
        try:
            duration = int(raw.get("duration_seconds"))
        except (TypeError, ValueError) as exc:
            raise ValueError("step duration must be an integer") from exc
        if not 3 <= len(step_title) <= 60:
            raise ValueError("step title must be 3-60 characters")
        if not 20 <= len(narration) <= 600:
            raise ValueError("step narration must be 20-600 characters")
        if not 10 <= duration <= 120:
            raise ValueError("step duration must be 10-120 seconds")
        steps.append(
            {
                "index": index,
                "kind": "authored",
                "title": step_title,
                "narration": narration,
                "duration_seconds": duration,
            }
        )
    total = sum(step["duration_seconds"] for step in steps)
    if total > MAX_AUTHORED_SECONDS:
        raise ValueError(f"total duration must not exceed {MAX_AUTHORED_SECONDS} seconds")
    texts = [
        title,
        purpose,
        eligibility,
        limitations,
        *[step["title"] for step in steps],
        *[step["narration"] for step in steps],
    ]
    for text in texts:
        for pattern in _AUTHORED_PROHIBITED:
            if re.search(pattern, text, flags=re.IGNORECASE):
                raise ValueError(
                    "authored text must not use clinical or hypnosis framing; use a "
                    "non-clinical description"
                )
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:24] or "protocol"
    canonical = {
        "version": PROTOCOL_VERSION,
        "title": title,
        "content_class": content_class,
        "authorization": "enabled",
        "requires_expert_authorization": bool(
            payload.get("requires_expert_authorization", False)
        ),
        "purpose": purpose,
        "duration_seconds": total,
        "eligibility": eligibility,
        "limitations": limitations,
        "steps": steps,
        "authored": True,
    }
    token = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()[:8]
    protocol = {
        "protocol_id": f"authored-{slug}-{token}",
        **canonical,
        "authored_at": created_at,
    }
    _check_content(protocol)
    return protocol


def _public_protocol(protocol: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "protocol_id": protocol["protocol_id"],
        "title": protocol["title"],
        "content_class": protocol["content_class"],
        "authorization": protocol["authorization"],
        "enabled": protocol["content_class"] in {c.value for c in ENABLED_CLASSES}
        and protocol["authorization"] == "enabled",
        "duration_seconds": protocol["duration_seconds"],
        "purpose": protocol["purpose"],
        "limitations": protocol["limitations"],
        "requires_expert_authorization": bool(
            protocol.get("requires_expert_authorization", False)
        ),
        "authored": bool(protocol.get("authored", False)),
    }


def protocol_digest(
    protocol_id: str, extra: Mapping[str, Mapping[str, Any]] | None = None
) -> str:
    protocol = _registry(extra).get(protocol_id)
    if protocol is None:
        raise KeyError(protocol_id)
    canonical = json.dumps(protocol, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _check_content(protocol: Mapping[str, Any]) -> None:
    texts = [
        str(protocol.get("title", "")),
        str(protocol.get("purpose", "")),
        str(protocol.get("eligibility", "")),
        str(protocol.get("limitations", "")),
    ]
    for step in protocol.get("steps", []):
        texts.append(str(step.get("title", "")))
        texts.append(str(step.get("narration", "")))
    for text in texts:
        for pattern in _PROHIBITED_PATTERNS:
            if re.search(pattern, text, flags=re.IGNORECASE):
                raise ValueError(f"prohibited suggestion pattern in {protocol['protocol_id']}")


def list_protocols(extra: Mapping[str, Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    return [_public_protocol(protocol) for protocol in _registry(extra).values()]


def get_protocol(
    protocol_id: str, extra: Mapping[str, Mapping[str, Any]] | None = None
) -> dict[str, Any]:
    protocol = _registry(extra).get(protocol_id)
    if protocol is None:
        raise KeyError(protocol_id)
    if protocol["content_class"] not in {c.value for c in ENABLED_CLASSES}:
        raise ProtocolDisabled(protocol_id, protocol["limitations"])
    _check_content(protocol)
    return {
        **protocol,
        "controls": ["pause", "resume", "stop"],
        "stop_instruction": (
            "End this session at any time. No explanation is required. Ending the session "
            "stops the script and does not complete the remaining phases."
        ),
        "consent_required": True,
        "claims": "Non-clinical guided preparation. Not hypnosis and not a treatment.",
    }


def prepare_session(
    protocol_id: str,
    consent: ConsentIn,
    comfort_before: int,
    extra: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    protocol = get_protocol(protocol_id, extra)
    if not consent.non_clinical_acknowledgement or not consent.stop_control_acknowledgement:
        raise PermissionError("guided preparation requires non-clinical and stop-control consent")
    if comfort_before < 4:
        return {
            "allowed": False,
            "reason": "comfort_below_threshold",
            "message": (
                "Comfort is low right now. Rest, ground yourself, or choose a shorter session. "
                "Guided preparation is not a substitute for care."
            ),
            "protocol": protocol,
        }
    return {"allowed": True, "reason": "ok", "protocol": protocol}


def verify_playback_complete(protocol: Mapping[str, Any], completed_steps: list[int]) -> dict[str, Any]:
    expected = [step["index"] for step in protocol.get("steps", [])]
    if not expected:
        raise ValueError("disabled protocols cannot be played")
    if sorted(set(completed_steps)) != completed_steps:
        raise ValueError("completed steps must be unique and ordered")
    missing = [index for index in expected if index not in completed_steps]
    return {
        "protocol_id": protocol["protocol_id"],
        "complete": not missing,
        "missing_steps": missing,
        "completed_steps": completed_steps,
    }
