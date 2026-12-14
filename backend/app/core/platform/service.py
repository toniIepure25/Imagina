"""Unified IMAGINA platform orchestration.

One service owns the lifecycle that spans HYPERION (adaptive behavioural practice), EIDOLON
(procedural worlds and scripted scenarios), and HYPNOS (governed guided preparation). The service
refuses to promote unauthorized observations into progress, refuses to start disabled protocols,
and records every state change in an append-only event log.
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import math
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from app.core.platform import (
    adaptive,
    apit,
    eidolon,
    hypnos,
    phase_contrast,
    protocols,
    signing,
    world_diff,
)
from app.core.platform.contracts import (
    SENSITIVE_MODALITIES,
    Authorization,
    ConsentIn,
    ObservationIn,
    ObservationKind,
    ObservationModality,
    PhaseAdvance,
    ReflectionIn,
    SensorReplayIn,
    SessionCreate,
    SessionPhase,
    SessionStatus,
    TrainingAnswer,
    iso,
    utcnow,
)
from app.core.platform.errors import (
    CapabilityDisabled,
    PlatformConflict,
    PlatformForbidden,
    PlatformInvalid,
    PlatformNotFound,
)
from app.core.platform.sensor_quality import assess_replay_windows
from app.core.platform.store import (
    DuplicateEventConflict,
    PlatformStore,
    SessionPhaseConflict,
    SessionStatusConflict,
    WorldRevisionConflict,
    _world_digest,
    platform_store,
    retention_due,
)
from app.core.platform.tasks import DIMENSIONS, EXERCISES, EXERCISES_BY_ID, generate_item, score_item
from app.core.platform.workflows import WORKFLOWS, get_workflow, workflow_public
from app.research.ledger import OPERATING_CEILING

CLAIM_STATEMENT = (
    "The platform scaffolds scene authoring, behavioural practice, procedural exploration, and "
    "non-clinical guided preparation. It does not decode thoughts or dreams, does not measure "
    "hypnotic depth, and does not establish imagery enhancement."
)


def _followup_is_early(followup: dict[str, Any], at: datetime | None = None) -> bool:
    due = followup.get("due_at")
    if not due:
        return False
    try:
        due_at = datetime.fromisoformat(str(due).replace("Z", "+00:00"))
    except ValueError:
        return False
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=timezone.utc)
    return (at or utcnow()) < due_at

PROHIBITED_CLAIMS = (
    "mind reading",
    "dream decoding",
    "direct reconstruction of spontaneous thoughts",
    "guaranteed imagery enhancement",
    "induction of hyperphantasia",
    "clinical efficacy",
    "hypnotic depth measurement",
    "paranormal information acquisition",
    "manifestation of external events through thought",
)

_KIND_AUTH = {
    ObservationKind.SELF_REPORT: Authorization.SELF_REPORT,
    ObservationKind.TASK_RESPONSE: Authorization.BEHAVIOURAL,
    ObservationKind.CONFIDENCE: Authorization.BEHAVIOURAL,
    ObservationKind.REACTION_TIME: Authorization.BEHAVIOURAL,
    ObservationKind.SCENE_GRAPH: Authorization.BEHAVIOURAL,
    ObservationKind.SESSION_CONTEXT: Authorization.BEHAVIOURAL,
}

_OPEN_TRIAL_PHASES = {SessionPhase.BASELINE.value, SessionPhase.TRAINING.value}

_REPLAY_KINDS = {
    ObservationModality.OCULOMOTOR: ObservationKind.EYE_TRACKING,
    ObservationModality.CARDIAC: ObservationKind.PHYSIOLOGY,
    ObservationModality.RESPIRATORY: ObservationKind.PHYSIOLOGY,
    ObservationModality.ELECTROPHYSIOLOGY: ObservationKind.NEURAL,
    ObservationModality.HAEMODYNAMIC: ObservationKind.NEURAL,
}


def _public_trial_record(record: dict[str, Any] | None) -> dict[str, Any] | None:
    if record is None:
        return None
    return {key: value for key, value in record.items() if key not in {"answer", "response"}}


def _project_stat(
    base: adaptive.DimensionStat,
    *,
    score: float,
    correct: bool,
    confidence: int,
) -> adaptive.DimensionStat:
    normalized_confidence = max(0.0, min(1.0, float(confidence) / 10.0))
    return adaptive.DimensionStat(
        dimension=base.dimension,
        n=base.n + 1,
        successes=base.successes + (1.0 if correct else 0.0),
        scores=(*base.scores, score),
        confidences=(*base.confidences, normalized_confidence),
        binary_n=base.beta_n + 1,
        calibration=(
            *base.calibration_pairs,
            (normalized_confidence, 1.0 if correct else 0.0),
        ),
    )


def _seed_for(session_id: str, index: int, exercise_id: str) -> int:
    digest = hashlib.sha256(f"{session_id}:{index}:{exercise_id}".encode()).hexdigest()
    return int(digest[:8], 16)


def _canonical_value(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return f"#num:{value}"
    if isinstance(value, float):
        if value.is_integer():
            return f"#num:{int(value)}"
        return f"#num:{format(value, '.17g')}"
    if isinstance(value, dict):
        return {str(key): _canonical_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical_value(item) for item in value]
    return value


def integrity_digest(payload: dict[str, Any]) -> str:
    """Serializer-stable digest: numbers normalize to decimal strings."""
    canonical = json.dumps(
        _canonical_value(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


_LOCAL_EXPORT_SCOPE = (
    "Platform sessions, events, observations, trials, follow-ups, APIT records, saved worlds and "
    "revisions, custom scenarios, registered and authored protocols, protocol reviews, and "
    "preparation authorizations. Legacy ANIMUS Studio, research, neural and multimodal tables are "
    "not included; use the encrypted database backup for a whole-database copy."
)


def _with_integrity(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        **payload,
        "integrity": {
            "algorithm": "sha256",
            "digest": integrity_digest(payload),
            "scope": "every field except integrity; numbers normalized before hashing",
            "verification": "python scripts/verify_export.py <export.json>",
            "note": "A checksum for corruption detection, not a signature or trusted timestamp.",
        },
    }


def _summarize_replay_event(event_type: str, payload: dict[str, Any]) -> str | None:
    if event_type == "session.created":
        return f"Session created for workflow {payload.get('workflow_id', 'unknown')}."
    if event_type == "session.phase_changed":
        return f"Phase changed from {payload.get('from')} to {payload.get('to')}."
    if event_type == "training.assigned":
        difficulty = payload.get("difficulty")
        suffix = f" at difficulty {float(difficulty):.2f}" if isinstance(difficulty, (int, float)) else ""
        return f"Assigned {payload.get('exercise_id', 'exercise')}{suffix}."
    if event_type == "training.answered":
        score = payload.get("score")
        verdict = "correct" if payload.get("correct") else "incorrect"
        detail = f", score {float(score):.2f}" if isinstance(score, (int, float)) else ""
        return f"Answered {payload.get('exercise_id', 'exercise')}: {verdict}{detail}."
    if event_type == "reflection.recorded":
        return f"Reflection recorded: vividness {payload.get('vividness')}, comfort {payload.get('comfort')}."
    if event_type == "preparation.step_completed":
        return f"Preparation step {payload.get('step_index')} completed."
    if event_type == "preparation.skipped":
        return f"Preparation skipped: {payload.get('reason', 'no reason recorded')}."
    if event_type == "preparation.stopped":
        return f"Preparation stopped by {payload.get('by', 'participant')}."
    if event_type == "experience.stage_completed":
        return f"Scenario stage {payload.get('stage_id')} completed."
    if event_type == "experience.skipped":
        return f"Experience skipped: {payload.get('reason', 'no reason recorded')}."
    if event_type == "phase.completed":
        return "Phase completed and notes recorded."
    if event_type == "session.pause":
        return f"Session paused while {payload.get('from', 'active')}."
    if event_type == "session.resume":
        return f"Session resumed from {payload.get('from', 'paused')}."
    if event_type == "session.cancel":
        return "Session cancelled by participant."
    if event_type == "observation.recorded":
        return "Observation recorded."
    if event_type == "preparation.comfort_check":
        return f"Comfort check recorded at {payload.get('comfort')}."
    if event_type == "followup.retention":
        return "Delayed retention assessment recorded."
    if event_type == "followup.completed":
        return "Real-world follow-up completed."
    return None


_AUTHORIZATION_SIGNED_FIELDS = (
    "authorization_id",
    "protocol_id",
    "protocol_version",
    "protocol_digest",
    "decision",
    "scope",
    "rationale",
    "authorized_by",
    "review_ids",
    "attestation",
    "decided_at",
    "recorded_at",
)


def _authorization_payload(record: Mapping[str, Any]) -> dict[str, Any]:
    return {
        **{field: record.get(field) for field in _AUTHORIZATION_SIGNED_FIELDS},
        "attestation": bool(record.get("attestation")),
        "review_ids": list(record.get("review_ids") or []),
    }

class PlatformService:
    def __init__(self, store: PlatformStore | None = None) -> None:
        self.store = store or platform_store
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock(self, session_id: str) -> asyncio.Lock:
        lock = self._locks.get(session_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[session_id] = lock
        return lock

    # ------------------------------------------------------------------ catalog
    def capabilities(self) -> dict[str, Any]:
        return {
            "operating_ceiling": OPERATING_CEILING,
            "claim_statement": CLAIM_STATEMENT,
            "prohibited_claims": list(PROHIBITED_CLAIMS),
            "engines": {
                "hyperion": {
                    "status": "engineering_verified_pending_product_eval",
                    "description": "Deterministic behavioural exercise families with server scoring "
                    "and an explainable coverage-first adaptive policy.",
                    "dimensions": list(adaptive.DIMENSIONS),
                    "composite_score": False,
                },
                "eidolon": {
                    "status": "procedural_local_only",
                    "description": "Deterministic world specifications and scripted rehearsal "
                    "scenarios. No photorealistic generation is claimed.",
                    "providers": list(eidolon.GENERATION_PROVIDERS),
                },
                "hypnos": {
                    "status": "non_clinical_enabled_hypnosis_gated",
                    "description": "Text-based non-clinical guided preparation with consent, "
                    "comfort checks, and immediate stop. Experimental and clinical protocols "
                    "remain disabled.",
                    "protocols": hypnos.list_protocols(),
                },
            },
            "neural": {
                "status": "research_only_no_claim",
                "description": "Neural and physiological observations may be stored locally with "
                "an explicit authorization label. They cannot feed progress or claims.",
            },
            "scientific_notes": [
                "All behavioural scores are task-specific and not validated measures of imagery ability.",
                "Guided preparation is not hypnosis and has no measured hypnotic depth.",
                "Scripted scenarios are simulations, not predictions of future events.",
                "Simulated signals must be labelled simulated and are never participant evidence.",
            ],
        }

    def catalog(self) -> dict[str, Any]:
        return {
            "exercises": [
                {
                    "exercise_id": item.exercise_id,
                    "dimension": item.dimension,
                    "title": item.title,
                    "instructions": item.instructions,
                }
                for item in EXERCISES
            ],
            "workflows": [workflow_public(w) for w in WORKFLOWS.values()],
            "worlds": [
                {
                    "template_id": key,
                    "title": value["title"],
                    "summary": value["summary"],
                }
                for key, value in eidolon.WORLD_TEMPLATES.items()
            ],
            "scenarios": [eidolon.scenario_public(key) for key in eidolon.SCENARIOS],
            "protocols": hypnos.list_protocols(),
            "generation_providers": list(eidolon.GENERATION_PROVIDERS),
            "rehearsal_difficulties": [
                {"difficulty": key, **value}
                for key, value in eidolon.REHEARSAL_DIFFICULTIES.items()
            ],
        }

    # ------------------------------------------------------------------ helpers
    async def _require_session(self, session_id: str) -> dict[str, Any]:
        session = await self.store.get_session(session_id)
        if session is None:
            raise PlatformNotFound(f"unknown session: {session_id}")
        return session

    @staticmethod
    def _require_active(session: dict[str, Any], action: str) -> None:
        if session["status"] != SessionStatus.ACTIVE.value:
            raise PlatformConflict(f"session must be active to {action}")

    async def _stats(self, user_id: str) -> dict[str, adaptive.DimensionStat]:
        return adaptive.stats_from_trials(
            trial
            for trial in await self.store.user_trials(user_id)
            if trial.get("phase") in _OPEN_TRIAL_PHASES
        )

    async def _completed_stages(self, session_id: str) -> list[str]:
        events = await self.store.list_events(session_id)
        return [
            str(event["payload"].get("stage_id"))
            for event in events
            if event["type"] == "experience.stage_completed"
        ]

    async def _completed_steps(self, session_id: str) -> list[int]:
        events = await self.store.list_events(session_id)
        steps = [
            int(event["payload"]["step_index"])
            for event in events
            if event["type"] == "preparation.step_completed"
        ]
        return sorted(set(steps))

    def _phase_spec(self, workflow_id: str, phase: str) -> Any:
        workflow = get_workflow(workflow_id)
        for spec in workflow.phases:
            if spec.phase.value == phase:
                return spec
        return None

    async def _prepare_trial(
        self,
        session: dict[str, Any],
        spec: Any | None = None,
        stats: dict[str, adaptive.DimensionStat] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        phase = session["phase"]
        if phase not in _OPEN_TRIAL_PHASES:
            raise PlatformConflict("trials can only be assigned during baseline or training")
        workflow = get_workflow(session["workflow_id"])
        if spec is None:
            spec = self._phase_spec(session["workflow_id"], phase)
        config = spec.config if spec is not None else {}
        mode = config.get("mode", "adaptive")
        trials = await self.store.list_trials(session["session_id"])
        index = len(trials)
        if stats is None:
            stats = await self._stats(session["user_id"])

        if mode == "baseline" and config.get("exercise_id"):
            exercise_id = str(config["exercise_id"])
            family = EXERCISES_BY_ID[exercise_id]
            cap = (session.get("context") or {}).get("difficulty_cap")
            difficulty = min(0.35, float(cap)) if cap is not None else 0.35
            decision = adaptive.PolicyDecision(
                exercise_id=exercise_id,
                dimension=family.dimension,
                difficulty=difficulty,
                rationale="Fixed baseline exercise; no adaptation before the first observation.",
                evidence_count=stats.get(family.dimension, adaptive.DimensionStat(family.dimension)).n,
                uncertainty=0.0,
            )
        else:
            session_goals = (session.get("context") or {}).get("goal_dimensions")
            cap = (session.get("context") or {}).get("difficulty_cap")
            decision = adaptive.choose_next(
                stats,
                session_goals or workflow.goal_dimensions,
                difficulty_cap=float(cap) if cap is not None else 1.0,
            )

        public_item, answer = generate_item(
            decision.exercise_id,
            decision.difficulty,
            _seed_for(session["session_id"], index, decision.exercise_id),
        )
        trial = {
            "trial_id": f"tr_{uuid.uuid4().hex}",
            "session_id": session["session_id"],
            "phase": phase,
            "exercise_id": decision.exercise_id,
            "dimension": decision.dimension,
            "difficulty": decision.difficulty,
            "trial_index": index,
            "item": public_item,
            "answer": answer,
            "assigned_at": iso(utcnow()),
        }
        event = {
            "type": "training.assigned",
            "phase": phase,
            "payload": {
                "trial_id": trial["trial_id"],
                "exercise_id": trial["exercise_id"],
                "dimension": trial["dimension"],
                "difficulty": trial["difficulty"],
                "policy_version": adaptive.POLICY_VERSION,
                "rationale": decision.rationale,
            },
        }
        policy = {
            "version": adaptive.POLICY_VERSION,
            "rationale": decision.rationale,
            "evidence_count": decision.evidence_count,
            "uncertainty": decision.uncertainty,
            "coverage": decision.coverage,
            "binary_coverage": decision.binary_coverage,
        }
        return trial, event, policy

    async def _assign_trial(self, session: dict[str, Any], spec: Any | None = None) -> dict[str, Any]:
        trial, event, policy = await self._prepare_trial(session, spec)
        try:
            stored = await self.store.assign_trial(
                session["session_id"],
                phase=trial["phase"],
                exercise_id=trial["exercise_id"],
                dimension=trial["dimension"],
                difficulty=trial["difficulty"],
                trial_index=trial["trial_index"],
                item=trial["item"],
                answer=trial["answer"],
                assigned_at=trial["assigned_at"],
                trial_id=trial["trial_id"],
            )
        except sqlite3.IntegrityError as exc:
            existing = await self.store.get_open_trial(session["session_id"])
            if existing is None or existing["trial_index"] != trial["trial_index"]:
                raise PlatformConflict("trial assignment changed concurrently") from exc
            return existing
        await self.store.append_event(
            session["session_id"],
            event["type"],
            event["phase"],
            event["payload"],
        )
        return {**stored, "policy": policy}
    # ------------------------------------------------------------------ session
    async def create_custom_scenario(
        self,
        *,
        user_id: str,
        title: str,
        summary: str,
        default_world: str,
        stages: list[dict[str, Any]],
        character_name: str = "",
    ) -> dict[str, Any]:
        try:
            built = eidolon.build_custom_scenario(
                title, summary, default_world, stages, character_name
            )
            eidolon.generate_world(default_world, 1)
        except (KeyError, ValueError) as exc:
            raise PlatformInvalid(str(exc)) from exc
        scenario_id = f"custom_{uuid.uuid4().hex[:12]}"
        row = await self.store.create_custom_scenario(
            scenario_id=scenario_id,
            user_id=user_id,
            title=built["title"],
            summary=built["summary"],
            default_world=built["default_world"],
            stages=built["stages"],
            characters=built["characters"],
        )
        if row is None:
            raise PlatformNotFound("custom scenario was not stored")
        return self._custom_scenario_public(row)

    async def _authored_protocols(self) -> dict[str, dict[str, Any]]:
        rows = await self.store.list_authored_preparation_protocols()
        protocols: dict[str, dict[str, Any]] = {}
        for row in rows:
            protocol = json.loads(row["protocol_json"])
            protocol_id = str(protocol.get("protocol_id"))
            if protocol_id != row["protocol_id"]:
                raise PlatformConflict("authored protocol id does not match its stored record")
            digest = hypnos.protocol_digest(protocol_id, {protocol_id: protocol})
            if digest != row["digest"]:
                raise PlatformConflict(f"authored protocol digest mismatch: {protocol_id}")
            protocols[protocol_id] = protocol
        return protocols

    async def protocol_catalogue(self) -> list[dict[str, Any]]:
        protocols = hypnos.list_protocols(await self._authored_protocols())
        for protocol in protocols:
            if not protocol.get("requires_expert_authorization"):
                continue
            state = await self.preparation_authorization(protocol["protocol_id"])
            protocol["authorization_state"] = state["authorization_state"]
            protocol["enabled"] = bool(protocol["enabled"]) and (
                state["authorization_state"] == "authorized"
            )
        return protocols

    async def create_authored_preparation_protocol(
        self, payload: dict[str, Any]
    ) -> dict[str, Any]:
        created_at = iso(utcnow())
        try:
            protocol = hypnos.build_authored_protocol(payload, created_at)
        except ValueError as exc:
            raise PlatformInvalid(str(exc)) from exc
        digest = hypnos.protocol_digest(protocol["protocol_id"], {protocol["protocol_id"]: protocol})
        stored = await self.store.insert_authored_preparation_protocol(
            {
                "protocol_id": protocol["protocol_id"],
                "digest": digest,
                "content_class": protocol["content_class"],
                "title": protocol["title"],
                "protocol_json": json.dumps(protocol, sort_keys=True, ensure_ascii=False),
                "created_at": created_at,
            }
        )
        if stored["digest"] != digest:
            existing = json.loads(stored["protocol_json"])
            if {**existing, "authored_at": None} != {**protocol, "authored_at": None}:
                raise PlatformConflict("a different protocol already uses this content id")
            protocol = existing
            digest = stored["digest"]
        created = protocol["authored_at"] == created_at
        return {
            "protocol": protocol,
            "protocol_digest": digest,
            "created": created,
            "note": (
                "Stored locally as an immutable, non-clinical protocol. It is playable with the same "
                "consent, comfort check, pause, and stop controls as built-in protocols. It is not "
                "expert-reviewed, not hypnosis, and not a treatment."
            ),
        }

    async def preparation_protocols(self) -> dict[str, Any]:
        authored = await self._authored_protocols()
        reviews = await self.store.list_protocol_reviews()
        counts: dict[str, int] = {}
        latest: dict[str, dict[str, Any]] = {}
        for review in reviews:
            protocol_id = review["protocol_id"]
            counts[protocol_id] = counts.get(protocol_id, 0) + 1
            latest.setdefault(protocol_id, review)
        protocols = []
        for protocol in hypnos.list_protocols(authored):
            protocol_id = protocol["protocol_id"]
            state = await self.preparation_authorization(protocol_id)
            requires_expert = bool(protocol.get("requires_expert_authorization"))
            protocols.append(
                {
                    **protocol,
                    "source": "authored" if protocol.get("authored") else "built_in",
                    "protocol_digest": hypnos.protocol_digest(protocol_id, authored),
                    "review_count": counts.get(protocol_id, 0),
                    "review_status": (
                        "recorded_pending_authorization"
                        if counts.get(protocol_id)
                        else "none_recorded"
                    ),
                    "last_reviewed_at": (
                        latest[protocol_id]["reviewed_at"]
                        if protocol_id in latest
                        else None
                    ),
                    "requires_expert_authorization": bool(
                        protocol.get("requires_expert_authorization")
                    ),
                    "authorization_state": state["authorization_state"],
                    "authorization_signature": (
                        (state["latest_decision"] or {}).get("signature_status")
                    ),
                    "authorization_signature_valid": bool(
                        (state["latest_decision"] or {})
                        .get("signature_verification", {})
                        .get("valid")
                    ),
                    "enabled": protocol["enabled"]
                    and (not requires_expert or state["authorization_state"] == "authorized"),
                }
            )
        return {
            "protocols": protocols,
            "reviews": reviews,
            "authorization_note": (
                "Review records document external review against an exact content digest. They never "
                "change authorization or enable playback; disabled protocols remain disabled."
            ),
        }

    async def _protocol_record(self, protocol_id: str) -> tuple[dict[str, Any], str]:
        authored = await self._authored_protocols()
        protocol = hypnos.PROTOCOLS.get(protocol_id) or authored.get(protocol_id)
        if protocol is None:
            raise PlatformNotFound("protocol not found")
        return protocol, hypnos.protocol_digest(protocol_id, authored)

    async def preparation_authorization(self, protocol_id: str) -> dict[str, Any]:
        protocol, digest = await self._protocol_record(protocol_id)
        reviews = [
            review
            for review in await self.store.list_protocol_reviews(protocol_id)
            if review["protocol_digest"] == digest
        ]
        approvals = [
            review
            for review in reviews
            if review["decision"] == "approved_with_scope"
        ]
        reviewer_ids = {review["reviewer_id"] for review in approvals}
        blocking = [
            review
            for review in reviews
            if review["decision"] in {"rejected", "needs_changes"}
        ]
        decisions = await self.store.list_preparation_authorizations(protocol_id)
        latest = next(
            (item for item in decisions if item["protocol_digest"] == digest), None
        )
        missing_review_count = 0
        if latest is not None:
            latest = self._describe_decision(latest)
            known_review_ids = {review["review_id"] for review in reviews}
            missing_review_ids = set(latest.get("review_ids") or []) - known_review_ids
            missing_review_count = len(missing_review_ids)
            latest["missing_review_count"] = missing_review_count
            latest["evidence_missing"] = bool(missing_review_ids)
        authorization_state = self._authorization_state(latest)
        if blocking and authorization_state == "authorized":
            authorization_state = "blocked_by_review"
        return {
            "protocol_id": protocol_id,
            "protocol_version": protocol["version"],
            "protocol_digest": digest,
            "requires_expert_authorization": bool(
                protocol.get("requires_expert_authorization")
            ),
            "approved_reviewers": len(reviewer_ids),
            "blocking_reviews": len(blocking),
            "eligible": len(reviewer_ids) >= 2 and not blocking,
            "latest_decision": latest,
            "authorization_state": authorization_state,
            "missing_review_count": missing_review_count,
            "note": (
                "Eligibility requires two distinct reviewer approvals for this exact digest "
                "and no rejected or needs-changes review. A decision whose recorded reviews "
                "have been erased is reported as evidence_missing and no longer enables the "
                "protocol. A decision is a local attestation, not identity verification, "
                "ethics approval, or clinical authorization."
            ),
        }

    async def decide_preparation_authorization(
        self, protocol_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        protocol, digest = await self._protocol_record(protocol_id)
        if protocol["authorization"] != "enabled":
            raise CapabilityDisabled(
                "disabled protocols cannot receive an authorization decision"
            )
        if payload["decision"] == "authorized":
            state = await self.preparation_authorization(protocol_id)
            if not state["eligible"]:
                raise PlatformConflict(
                    "authorization requires two distinct approvals for the current digest "
                    "and no rejected or needs-changes review"
                )
            if not payload["attestation"]:
                raise PlatformInvalid("the authorization attestation must be affirmed")
            reviews = [
                review
                for review in await self.store.list_protocol_reviews(protocol_id)
                if review["protocol_digest"] == digest
            ]
            if payload["authorized_by"] in {review["reviewer_id"] for review in reviews}:
                raise PlatformConflict("the authorizing operator cannot be a reviewer")
        record = {
            "authorization_id": f"pa_{uuid.uuid4().hex[:12]}",
            "protocol_id": protocol_id,
            "protocol_version": protocol["version"],
            "protocol_digest": digest,
            "decision": payload["decision"],
            "scope": payload["scope"],
            "rationale": payload["rationale"],
            "authorized_by": payload["authorized_by"],
            "review_ids": [
                review["review_id"]
                for review in await self.store.list_protocol_reviews(protocol_id)
                if review["protocol_digest"] == digest
                and review["decision"] == "approved_with_scope"
            ],
            "attestation": bool(payload["attestation"]),
            "decided_at": iso(utcnow()),
            "recorded_at": iso(utcnow()),
        }
        payload_fields = _authorization_payload(record)
        try:
            record["signature"] = signing.sign_payload(payload_fields)
            record["signature_status"] = "signed"
        except FileNotFoundError:
            record["signature"] = None
            record["signature_status"] = "unsigned_no_key"
        stored = await self.store.create_preparation_authorization(record)
        stored = self._describe_decision(stored)
        return {
            "decision": stored,
            "requires_expert_authorization": bool(
                protocol.get("requires_expert_authorization")
            ),
            "note": (
                "Recorded locally against the exact protocol digest. It does not verify reviewer "
                "identity, constitute ethics approval, or enable disabled protocols."
            ),
        }

    def _authorization_state(self, latest: dict[str, Any] | None) -> str:
        if latest is None:
            return "not_decided"
        if (
            latest["decision"] == "authorized"
            and latest.get("signature_status") == "signed"
            and not (latest.get("signature_verification") or {}).get("valid")
        ):
            return "invalid_signature"
        if latest["decision"] == "authorized" and latest.get("evidence_missing"):
            return "evidence_missing"
        return str(latest["decision"])

    def _describe_decision(self, record: dict[str, Any]) -> dict[str, Any]:
        signature = record.get("signature")
        if not signature:
            return {
                **record,
                "signature_verification": {
                    "valid": False,
                    "reason": "no local signature was recorded",
                    "key_id": None,
                },
            }
        verification = signing.verify_signature(_authorization_payload(record), signature)
        return {**record, "signature_verification": verification}

    async def _preparation_authorized(self, protocol_id: str) -> bool:
        state = await self.preparation_authorization(protocol_id)
        if not state["requires_expert_authorization"]:
            return True
        return state["authorization_state"] == "authorized"
    async def preparation_history(self, user_id: str, limit: int = 20) -> dict[str, Any]:
        sessions = await self.store.list_sessions(user_id, 100)
        authored = await self._authored_protocols()
        rows: list[dict[str, Any]] = []
        for listed in sessions:
            session = await self.store.get_session(listed["session_id"])
            if session is None:
                continue
            if session["workflow_id"] != "guided_preparation" and not session["protocol_id"]:
                continue
            protocol_summary: dict[str, Any] | None = None
            if session["protocol_id"]:
                try:
                    protocol = hypnos.get_protocol(session["protocol_id"], authored)
                    protocol_summary = {
                        "protocol_id": protocol["protocol_id"],
                        "title": protocol["title"],
                        "content_class": protocol["content_class"],
                        "duration_seconds": protocol["duration_seconds"],
                        "step_count": len(protocol["steps"]),
                        "protocol_digest": hypnos.protocol_digest(
                            protocol["protocol_id"], authored
                        ),
                    }
                except (KeyError, hypnos.ProtocolDisabled):
                    protocol_summary = None
            events = await self.store.list_events(session["session_id"])
            observations = await self.store.list_observations(session["session_id"])
            completed_steps = sorted(
                {
                    int(event["payload"]["step_index"])
                    for event in events
                    if event["type"] == "preparation.step_completed"
                }
            )
            comfort_checks = [
                {
                    "phase": observation["phase"],
                    "comfort": (observation.get("value") or {}).get("comfort"),
                    "timing": (observation.get("value") or {}).get("timing"),
                    "recorded_at": observation["recorded_at"],
                }
                for observation in observations
                if observation["source"] == "preparation.comfort_check"
            ]
            before_comfort = next(
                (
                    check["comfort"]
                    for check in comfort_checks
                    if check["timing"] == "before_preparation"
                ),
                None,
            )
            after_comfort = next(
                (
                    check["comfort"]
                    for check in reversed(comfort_checks)
                    if check["timing"] == "after_preparation"
                ),
                None,
            )
            reflection = next(
                (
                    observation.get("value")
                    for observation in reversed(observations)
                    if observation["source"] == "reflection.form"
                ),
                None,
            )
            stopped = [
                event for event in events if event["type"] == "preparation.stopped"
            ]
            skipped = [
                event for event in events if event["type"] == "preparation.skipped"
            ]
            rows.append(
                {
                    "session_id": session["session_id"],
                    "goal": session["goal"],
                    "phase": session["phase"],
                    "status": session["status"],
                    "created_at": session["created_at"],
                    "updated_at": session["updated_at"],
                    "completed_at": session["completed_at"],
                    "protocol": protocol_summary,
                    "completed_step_count": len(completed_steps),
                    "completed_steps": completed_steps,
                    "comfort_checks": comfort_checks,
                    "comfort_before": before_comfort,
                    "comfort_after": after_comfort,
                    "comfort_change": (
                        after_comfort - before_comfort
                        if after_comfort is not None and before_comfort is not None
                        else None
                    ),
                    "reflection": reflection,
                    "stopped": bool(stopped),
                    "skipped": bool(skipped),
                }
            )
            if len(rows) >= max(1, min(limit, 50)):
                break
        return {
            "user_id": user_id,
            "count": len(rows),
            "sessions": rows,
            "interpretation": (
                "Local session history for guided preparation. Comfort and reflection are "
                "single-item self-reports, not validated measures, and no outcome or efficacy "
                "claim is made."
            ),
        }

    async def record_protocol_review(
        self, protocol_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        lock_key = "protocol-review:{}:{}:{}".format(
            protocol_id,
            payload.get("protocol_digest", ""),
            payload.get("reviewer_id", ""),
        )
        async with self._lock(lock_key):
            return await self._record_protocol_review(protocol_id, payload)

    async def _record_protocol_review(
        self, protocol_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        authored = await self._authored_protocols()
        protocol = hypnos.PROTOCOLS.get(protocol_id) or authored.get(protocol_id)
        if protocol is None:
            raise PlatformNotFound("protocol not found")
        if payload["protocol_version"] != protocol["version"]:
            raise PlatformInvalid("review targets a different protocol version")
        digest = hypnos.protocol_digest(protocol_id, authored)
        if payload["protocol_digest"] != digest:
            raise PlatformInvalid("protocol content digest does not match the current protocol")
        if not payload["attestation"]:
            raise PlatformInvalid("the reviewer attestation must be affirmed")
        try:
            reviewed_at = datetime.fromisoformat(
                str(payload["reviewed_at"]).replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise PlatformInvalid("reviewed_at must be an ISO-8601 date or timestamp") from exc
        if reviewed_at.date() > utcnow().date():
            raise PlatformInvalid("reviewed_at cannot be in the future")
        authored_at = protocol.get("authored_at")
        if authored_at:
            try:
                authored_date = datetime.fromisoformat(
                    str(authored_at).replace("Z", "+00:00")
                ).date()
            except ValueError:
                authored_date = None
            if authored_date is not None and reviewed_at.date() < authored_date:
                raise PlatformInvalid("reviewed_at cannot precede the protocol content")
        existing = [
            review
            for review in await self.store.list_protocol_reviews(protocol_id)
            if review["protocol_digest"] == digest
            and review["reviewer_id"] == payload["reviewer_id"]
            and review["reviewed_at"] == str(payload["reviewed_at"])
        ]
        if existing:
            review = existing[0]
            for field in ("reviewer_role", "decision", "scope", "conditions", "conflicts"):
                if review[field] != payload[field]:
                    raise PlatformConflict(
                        "an identical reviewer, digest, and date already exist with different content"
                    )
            return {
                "review": review,
                "protocol_id": protocol_id,
                "authorization": protocol["authorization"],
                "authorization_changed": False,
                "idempotent_replay": True,
                "note": "This review was already recorded; the existing row is returned.",
            }
        record = {
            "review_id": f"pr_{uuid.uuid4().hex[:12]}",
            "protocol_id": protocol_id,
            "protocol_version": protocol["version"],
            "protocol_digest": digest,
            "reviewer_id": payload["reviewer_id"],
            "reviewer_role": payload["reviewer_role"],
            "decision": payload["decision"],
            "scope": payload["scope"],
            "conditions": payload["conditions"],
            "conflicts": payload["conflicts"],
            "reviewed_at": str(payload["reviewed_at"]),
            "recorded_at": iso(utcnow()),
        }
        stored = await self.store.create_protocol_review(record)
        return {
            "review": stored,
            "protocol_id": protocol_id,
            "authorization": protocol["authorization"],
            "authorization_changed": False,
            "note": (
                "Recorded locally. This attestation does not enable the protocol, change its "
                "authorization state, or constitute ethics approval."
            ),
        }

    async def get_custom_scenario(self, scenario_id: str, user_id: str) -> dict[str, Any]:
        row = await self.store.get_custom_scenario(scenario_id)
        if row is None:
            raise PlatformNotFound("custom scenario not found")
        if row["user_id"] != user_id:
            raise PlatformForbidden("scenario belongs to a different pseudonym")
        return row

    async def delete_custom_scenario(self, scenario_id: str, user_id: str) -> None:
        if scenario_id in eidolon.SCENARIOS:
            raise PlatformForbidden("built-in scenarios cannot be deleted")
        row = await self.store.get_custom_scenario(scenario_id)
        if row is None:
            raise PlatformNotFound("scenario not found")
        if row["user_id"] != user_id:
            raise PlatformForbidden("scenario belongs to a different pseudonym")
        if await self.store.count_sessions_for_scenario(scenario_id):
            raise PlatformConflict(
                "scenario is referenced by a session; delete or export those sessions first"
            )
        if not await self.store.delete_custom_scenario(scenario_id, user_id):
            raise PlatformNotFound("scenario not found")

    async def list_scenarios(self, user_id: str | None = None) -> dict[str, Any]:
        builtins = [eidolon.scenario_public(key) for key in eidolon.SCENARIOS]
        custom = await self.store.list_custom_scenarios(user_id) if user_id else []
        return {
            "builtin": builtins,
            "custom": [self._custom_scenario_public(row) for row in custom],
        }

    async def _resolve_scenario(
        self, scenario_id: str, user_id: str | None = None
    ) -> dict[str, Any]:
        if scenario_id in eidolon.SCENARIOS:
            return eidolon.scenario_public(scenario_id)
        row = await self.store.get_custom_scenario(scenario_id)
        if row is None:
            raise PlatformInvalid(f"unknown scenario: {scenario_id}")
        if user_id is not None and row["user_id"] != user_id:
            raise PlatformForbidden("custom scenario belongs to a different pseudonym")
        return self._custom_scenario_public(row)

    @staticmethod
    def _custom_scenario_public(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "scenario_id": row["scenario_id"],
            "title": row["title"],
            "summary": row["summary"],
            "default_world": row["default_world"],
            "simulation_disclosure": (
                "A user-authored simulation, not a prediction of real events and not scientific evidence."
            ),
            "stages": row["stages"],
            "characters": row["characters"],
            "interaction_mode": "scripted",
            "source": "user_authored",
        }

    async def create_session(self, request: SessionCreate, *, now: datetime | None = None) -> dict[str, Any]:
        consent = request.consent
        if not (
            consent.local_processing
            and consent.non_clinical_acknowledgement
            and consent.stop_control_acknowledgement
        ):
            raise PlatformForbidden(
                "local processing, non-clinical, and stop-control consent are all required"
            )
        try:
            workflow = get_workflow(request.workflow_id)
        except KeyError as exc:
            raise PlatformInvalid(f"unknown workflow: {request.workflow_id}") from exc

        unknown_goals = [goal for goal in request.goal_dimensions if goal not in DIMENSIONS]
        if unknown_goals:
            raise PlatformInvalid(f"unknown goal dimension: {unknown_goals[0]}")
        ecosystem = {spec.engine.value for spec in workflow.phases}
        selected_goals = list(request.goal_dimensions) if "hyperion" in ecosystem else []
        effective_goals = selected_goals or list(workflow.goal_dimensions)

        created_at = now or utcnow()
        first = workflow.phases[0]
        world: dict[str, Any] | None = None
        protocol_id: str | None = None
        comfort_before: int | None = None
        scenario_id: str | None = None
        saved_world: dict[str, Any] | None = None
        saved_world_id = request.experience.get("saved_world_id")
        if saved_world_id:
            saved_world = await self.store.get_world(str(saved_world_id))
            if not saved_world or saved_world["user_id"] != request.user_id:
                raise PlatformInvalid("saved world not found for this pseudonym")
        effective_seed = int(saved_world["seed"]) if saved_world else request.seed
        for spec in workflow.phases:
            if spec.phase is SessionPhase.EXPERIENCE:
                requested_scenario = request.experience.get("scenario_id")
                scenario_id = str(requested_scenario or spec.config.get("scenario_id"))
                scenario = await self._resolve_scenario(scenario_id, request.user_id)
                if saved_world:
                    world = saved_world["world"]
                else:
                    template = str(
                        request.experience.get("world_template")
                        or spec.config.get("world_template")
                        or scenario["default_world"]
                    )
                    world_params: dict[str, Any] = {}
                    for key in ("time_of_day", "weather"):
                        value = request.experience.get(key)
                        if value:
                            world_params[key] = value
                    try:
                        world = eidolon.generate_world(template, effective_seed, world_params)
                    except ValueError as exc:
                        raise PlatformInvalid(str(exc)) from exc
            if spec.phase is SessionPhase.PREPARATION:
                protocol_id = str(
                    request.experience.get("protocol_id") or spec.config.get("protocol_id")
                )
                try:
                    hypnos.get_protocol(protocol_id, await self._authored_protocols())
                except KeyError as exc:
                    raise PlatformInvalid(f"unknown protocol: {protocol_id}") from exc
                except hypnos.ProtocolDisabled as exc:
                    raise CapabilityDisabled(exc.reason) from exc
                if not await self._preparation_authorized(protocol_id):
                    raise CapabilityDisabled(
                        "this protocol requires an expert authorization decision for its current content"
                    )
                requested_comfort = request.experience.get("comfort_before")
                if requested_comfort is not None:
                    if (
                        isinstance(requested_comfort, bool)
                        or not isinstance(requested_comfort, int)
                        or not 0 <= requested_comfort <= 10
                    ):
                        raise PlatformInvalid("comfort_before must be an integer from 0 to 10")
                    if requested_comfort < 4:
                        raise PlatformForbidden(
                            "comfort_before is below the guided-preparation threshold; "
                            "rest or choose a shorter session"
                        )
                    comfort_before = requested_comfort

        has_followup_phase = any(
            spec.phase is SessionPhase.FOLLOWUP for spec in workflow.phases
        )
        due = retention_due(workflow.followup_hours, created_at) if has_followup_phase else None
        rehearsal_difficulty = str(
            request.experience.get("rehearsal_difficulty", "standard")
        )
        if rehearsal_difficulty not in eidolon.REHEARSAL_DIFFICULTIES:
            raise PlatformInvalid(
                f"unknown rehearsal difficulty: {rehearsal_difficulty}"
            )
        session_id = f"ps_{uuid.uuid4().hex}"
        context = {
            "experience": dict(request.experience),
            "seed": effective_seed,
            "saved_world_id": saved_world["world_id"] if saved_world else None,
            "saved_world_content_digest": (
                saved_world["content_digest"] if saved_world else None
            ),
            "saved_world_updated_at": (
                saved_world["updated_at"] if saved_world else None
            ),
            "goal_dimensions": effective_goals,
            "user_goal_dimensions": selected_goals,
            "difficulty_cap": request.difficulty_cap,
            "rehearsal_difficulty": rehearsal_difficulty,
        }
        initial_trial: dict[str, Any] | None = None
        initial_trial_event: dict[str, Any] | None = None
        if first.phase is SessionPhase.BASELINE or first.phase is SessionPhase.TRAINING:
            provisional = {
                "session_id": session_id,
                "user_id": request.user_id,
                "workflow_id": workflow.workflow_id,
                "phase": first.phase.value,
                "status": SessionStatus.ACTIVE.value,
                "context": context,
            }
            initial_trial, initial_trial_event, _ = await self._prepare_trial(provisional, first)
        session = await self.store.create_session(
            user_id=request.user_id,
            workflow_id=workflow.workflow_id,
            goal=request.goal,
            phase=first.phase.value,
            consent=consent.model_dump(),
            context=context,
            world=world,
            protocol_id=protocol_id,
            scenario_id=scenario_id,
            followup_due_at=due,
            created_event={
                "type": "session.created",
                "phase": first.phase.value,
                "payload": {
                    "workflow_id": workflow.workflow_id,
                    "goal": request.goal,
                    "engines": sorted({spec.engine.value for spec in workflow.phases}),
                    "saved_world_id": saved_world["world_id"] if saved_world else None,
                    "saved_world_content_digest": (
                        saved_world["content_digest"] if saved_world else None
                    ),
                    "saved_world_updated_at": (
                        saved_world["updated_at"] if saved_world else None
                    ),
                },
            },
            session_id=session_id,
            initial_trial=initial_trial,
            initial_trial_event=initial_trial_event,
        )
        try:
            preparation_phase = next(
                (
                    spec.phase.value
                    for spec in workflow.phases
                    if spec.phase is SessionPhase.PREPARATION
                ),
                first.phase.value,
            )
            if comfort_before is not None:
                await self.store.add_observation(
                    session["session_id"],
                    preparation_phase,
                    kind=ObservationKind.SELF_REPORT.value,
                    modality=ObservationModality.SUBJECTIVE.value,
                    source="preparation.comfort_check",
                    quality=1.0,
                    authorization=Authorization.SELF_REPORT.value,
                    uncertainty=None,
                    value={"comfort": comfort_before, "timing": "before_preparation"},
                    provenance={"instrument": "comfort-single-item", "validated": False},
                    recorded_at=iso(created_at),
                )
        except Exception:
            try:
                await self.store.delete_session(session["session_id"])
            except Exception:
                pass
            raise
        return await self.snapshot(session["session_id"])

    async def snapshot(self, session_id: str) -> dict[str, Any]:
        session = await self._require_session(session_id)
        workflow = get_workflow(session["workflow_id"])
        spec = self._phase_spec(session["workflow_id"], session["phase"])
        trials = await self.store.list_trials(session_id)
        open_trial = await self.store.get_open_trial(session_id)
        events = await self.store.list_events(session_id)
        observations = await self.store.list_observations(session_id)
        completed_stages = [
            event["payload"].get("stage_id")
            for event in events
            if event["type"] == "experience.stage_completed"
        ]
        scenario = (
            await self._resolve_scenario(session["scenario_id"], session["user_id"])
            if session["scenario_id"]
            else None
        )
        character_turns = [
            {
                "stage_id": event["payload"].get("stage_id"),
                "decision": event["payload"].get("decision"),
                **event["payload"]["reaction"],
                "alternatives": (
                    eidolon.scripted_alternatives(
                        scenario,
                        str(event["payload"].get("stage_id")),
                        event["payload"].get("decision"),
                    )
                    if scenario
                    else []
                ),
                "at": event["created_at"],
            }
            for event in events
            if event["type"] == "experience.stage_completed"
            and isinstance(event["payload"].get("reaction"), dict)
        ]
        completed_steps = sorted(
            {
                int(event["payload"]["step_index"])
                for event in events
                if event["type"] == "preparation.step_completed"
            }
        )
        preparation = None
        if session["protocol_id"]:
            try:
                protocol = hypnos.get_protocol(
                    session["protocol_id"], await self._authored_protocols()
                )
                if protocol.get("requires_expert_authorization") and not await self._preparation_authorized(
                    session["protocol_id"]
                ):
                    preparation = {
                        "protocol": None,
                        "disabled": True,
                        "reason": "authorization is no longer valid for this protocol content",
                    }
                else:
                    preparation = {
                        "protocol": protocol,
                        "completed_steps": completed_steps,
                    }
            except hypnos.ProtocolDisabled:
                preparation = {"protocol": None, "disabled": True}
        rehearsal_difficulty = str(
            (session.get("context") or {}).get("rehearsal_difficulty", "standard")
        )
        return {
            "session": {
                **session,
                "workflow_title": workflow.title,
            },
            "workflow": workflow_public(workflow),
            "current_phase": (
                {
                    "phase": spec.phase.value,
                    "engine": spec.engine.value,
                    "title": spec.title,
                    "instructions": spec.instructions,
                    "config": spec.config,
                }
                if spec is not None
                else None
            ),
            "trials": trials,
            "open_trial": open_trial,
            "events": events,
            "observations": observations,
            "experience": {
                "world": session["world"],
                "scenario": scenario,
                "completed_stages": completed_stages,
                "character_turns": character_turns,
                "rehearsal_difficulty": rehearsal_difficulty,
                "scaffolding": eidolon.REHEARSAL_DIFFICULTIES.get(
                    rehearsal_difficulty, eidolon.REHEARSAL_DIFFICULTIES["standard"]
                ),
            },
            "preparation": preparation,
            "policy": {
                "version": adaptive.POLICY_VERSION,
                "composite": False,
                "goal_dimensions": list(
                    (session.get("context") or {}).get("goal_dimensions")
                    or workflow.goal_dimensions
                ),
                "selected_goal_dimensions": list(
                    (session.get("context") or {}).get("user_goal_dimensions") or []
                ),
                "difficulty_cap": (session.get("context") or {}).get("difficulty_cap"),
            },
            "claims": {
                "operating_ceiling": OPERATING_CEILING,
                "statement": CLAIM_STATEMENT,
            },
        }

    async def save_world(
        self,
        *,
        user_id: str,
        name: str,
        template_id: str,
        seed: int,
        time_of_day: str,
        weather: str,
        authored_props: list[Mapping[str, Any]] | None = None,
        expected_digest: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 80:
            raise PlatformInvalid("user_id must be a 1-80 character pseudonym")
        clean_name = name.strip() if isinstance(name, str) else ""
        if not clean_name or len(clean_name) > 80:
            raise PlatformInvalid("world name must be 1-80 characters")
        time_of_day = time_of_day.strip() if isinstance(time_of_day, str) else ""
        weather = weather.strip() if isinstance(weather, str) else ""
        if not 1 <= len(time_of_day) <= 32 or not 1 <= len(weather) <= 32:
            raise PlatformInvalid("time_of_day and weather must be 1-32 characters")
        try:
            world = eidolon.generate_world(
                template_id, seed, {"time_of_day": time_of_day, "weather": weather}
            )
            if authored_props:
                world = eidolon.with_authored_props(world, authored_props)
        except ValueError as exc:
            raise PlatformInvalid(str(exc)) from exc
        world["world_id"] = f"world-{uuid.uuid4().hex}"
        digest = _world_digest(clean_name, time_of_day, weather, world)
        if expected_digest is not None and digest != expected_digest:
            raise PlatformInvalid("world bundle content digest does not match its recipe")
        return await self.store.create_world(
            world_id=str(uuid.uuid4()),
            user_id=user_id,
            name=name.strip(),
            template_id=template_id,
            seed=seed,
            time_of_day=time_of_day,
            weather=weather,
            world=world,
        )

    async def get_saved_world(self, world_id: str, user_id: str) -> dict[str, Any]:
        world = await self.store.get_world(world_id)
        if world is None:
            raise PlatformNotFound("saved world not found")
        if world["user_id"] != user_id:
            raise PlatformForbidden("saved world belongs to another pseudonym")
        return world

    async def list_saved_worlds(self, user_id: str) -> dict[str, Any]:
        return {"user_id": user_id, "worlds": await self.store.list_saved_worlds(user_id)}

    async def export_saved_world(self, world_id: str, user_id: str) -> dict[str, Any]:
        world = await self.store.get_world(world_id)
        if world is None:
            raise PlatformNotFound("saved world not found")
        if world["user_id"] != user_id:
            raise PlatformForbidden("saved world belongs to another pseudonym")
        revisions = await self.store.list_world_revisions(world_id, limit=1)
        return {
            "schema_version": "imagina-world-bundle-v1",
            "exported_at": iso(utcnow()),
            "revision": revisions[0]["revision"] if revisions else None,
            "content_digest": world["content_digest"],
            "updated_at": world["updated_at"],
            "world": {
                "name": world["name"],
                "template_id": world["template_id"],
                "seed": world["seed"],
                "time_of_day": world["time_of_day"],
                "weather": world["weather"],
                "authored_props": eidolon.authored_props(world["world"]),
            },
            "provenance": {
                "generator": "procedural-local",
                "source": "saved-world",
                "note": (
                    "A deterministic world recipe. Import regenerates the world; no session data, "
                    "pseudonym, or measurement is included."
                ),
            },
        }

    async def import_saved_world(self, user_id: str, bundle: dict[str, Any]) -> dict[str, Any]:
        if not user_id.strip() or len(user_id) > 80:
            raise PlatformInvalid("user_id must be a 1-80 character pseudonym")
        if not isinstance(bundle, dict):
            raise PlatformInvalid("bundle must be an object")
        if bundle.get("schema_version") != "imagina-world-bundle-v1":
            raise PlatformInvalid("unsupported world bundle schema_version")
        world = bundle.get("world")
        if not isinstance(world, dict):
            raise PlatformInvalid("bundle.world must be an object")
        name = world.get("name")
        template_id = world.get("template_id")
        seed = world.get("seed")
        time_of_day = world.get("time_of_day")
        weather = world.get("weather")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
            raise PlatformInvalid("world name must be 1-80 characters")
        if not isinstance(template_id, str) or template_id not in eidolon.WORLD_TEMPLATES:
            raise PlatformInvalid("unknown world template")
        if isinstance(seed, bool) or not isinstance(seed, int) or not -(2**31) <= seed <= 2**31 - 1:
            raise PlatformInvalid("seed must be a 32-bit integer")
        if not isinstance(time_of_day, str) or not time_of_day.strip() or len(time_of_day) > 40:
            raise PlatformInvalid("time_of_day must be 1-40 characters")
        if not isinstance(weather, str) or not weather.strip() or len(weather) > 40:
            raise PlatformInvalid("weather must be 1-40 characters")
        authored = world.get("authored_props", [])
        if not isinstance(authored, list) or len(authored) > 8:
            raise PlatformInvalid("world.authored_props must be a list of at most 8 props")
        expected_digest = bundle.get("content_digest")
        if expected_digest is not None and (
            not isinstance(expected_digest, str) or len(expected_digest) != 64
        ):
            raise PlatformInvalid("world bundle content_digest must be a SHA-256 hex digest")
        return await self.save_world(
            user_id=user_id,
            name=name.strip(),
            template_id=template_id,
            seed=seed,
            time_of_day=time_of_day.strip(),
            weather=weather.strip(),
            authored_props=authored,
            expected_digest=expected_digest,
        )

    def protocol_templates(self) -> dict[str, Any]:
        return {
            "contrasts": protocols.contrast_options(),
            "dimensions": list(DIMENSIONS),
            "sessions_per_arm_range": [3, 10],
            "retention_days_range": [7, 30],
            "analysis_plan": protocols.ANALYSIS_PLAN,
            "stopping_rule": protocols.STOPPING_RULE,
            "boundary": (
                "A registered design is a plan, not a study. No sessions are attached, no outcome "
                "is computed, and no registration is evidence for or against an effect."
            ),
        }

    async def register_protocol(
        self,
        *,
        user_id: str,
        contrast: str,
        primary_dimension: str,
        sessions_per_arm: int,
        retention_days: int,
        seed: int,
    ) -> dict[str, Any]:
        record = protocols.registration_record(
            registration_id=f"n1_{uuid.uuid4().hex[:16]}",
            user_id=user_id,
            contrast=contrast,
            primary_dimension=primary_dimension,
            sessions_per_arm=sessions_per_arm,
            retention_days=retention_days,
            seed=seed,
        )
        return await self.store.create_protocol(record)

    async def list_protocols(self, user_id: str) -> dict[str, Any]:
        registrations = await self.store.list_protocols(user_id)
        for registration in registrations:
            links = await self.store.list_protocol_sessions(
                registration["registration_id"], user_id
            )
            registration["attached_sessions"] = len(links)
            registration["next_slot"] = (
                len(links) + 1
                if len(links) < registration["plan"]["total_sessions"]
                else None
            )
            registration["boundary"] = protocols.ATTACHMENT_BOUNDARY
        return {"user_id": user_id, "registrations": registrations}

    async def _protocol_detail(
        self, registration_id: str, user_id: str
    ) -> dict[str, Any]:
        registration = await self.store.get_protocol(registration_id, user_id)
        if registration is None:
            raise PlatformNotFound("registered protocol not found for this pseudonym")
        links = await self.store.list_protocol_sessions(registration_id, user_id)
        registration["attached_sessions"] = len(links)
        registration["next_slot"] = (
            len(links) + 1 if len(links) < registration["plan"]["total_sessions"] else None
        )
        registration["attachments"] = links
        registration["boundary"] = protocols.ATTACHMENT_BOUNDARY
        registration["analysis"] = protocols.paired_summary(
            registration["plan"], links
        )
        attached_ids = {link["session_id"] for link in links}
        eligible = []
        for session in await self.store.list_sessions(user_id, 100):
            if session["phase"] != "complete" or session["session_id"] in attached_ids:
                continue
            scores = [
                float(trial["score"])
                for trial in await self.store.list_trials(session["session_id"])
                if trial["phase"] == "training"
                and trial["dimension"] == registration["primary_dimension"]
                and trial["score"] is not None
            ]
            if scores:
                eligible.append(
                    {
                        "session_id": session["session_id"],
                        "goal": session["goal"],
                        "completed_at": session["completed_at"],
                        "score": round(sum(scores) / len(scores), 6),
                        "target_trials": len(scores),
                    }
                )
        registration["eligible_sessions"] = eligible
        return registration

    async def attach_protocol_session(
        self, registration_id: str, user_id: str, session_id: str
    ) -> dict[str, Any]:
        async with self._lock(session_id):
            return await self._attach_protocol_session(registration_id, user_id, session_id)

    async def _attach_protocol_session(
        self, registration_id: str, user_id: str, session_id: str
    ) -> dict[str, Any]:
        registration = await self.store.get_protocol(registration_id, user_id)
        if registration is None:
            raise PlatformNotFound("registered protocol not found for this pseudonym")
        links = await self.store.list_protocol_sessions(registration_id, user_id)
        slot_index = len(links) + 1
        schedule = registration["plan"]["schedule"]
        if slot_index > len(schedule):
            raise PlatformConflict("all planned sessions are already attached")
        slot = schedule[slot_index - 1]
        session = await self._require_session(session_id)
        if session["user_id"] != user_id:
            raise PlatformForbidden("session belongs to another pseudonym")
        if session["phase"] != "complete":
            raise PlatformConflict("only a completed session can be attached")
        trials = await self.store.list_trials(session_id)
        scores = [
            float(trial["score"])
            for trial in trials
            if trial["phase"] == "training"
            and trial["dimension"] == registration["primary_dimension"]
            and trial["score"] is not None
        ]
        if not scores:
            raise PlatformInvalid(
                "session has no answered training trials in the primary dimension"
            )
        record = {
            "registration_id": registration_id,
            "user_id": user_id,
            "slot_index": slot_index,
            "arm": slot["arm"],
            "session_id": session_id,
            "dimension": registration["primary_dimension"],
            "score": round(sum(scores) / len(scores), 6),
            "target_trials": len(scores),
            "linked_at": iso(utcnow()),
        }
        try:
            await self.store.attach_protocol_session(record)
        except ValueError as exc:
            raise PlatformConflict(str(exc)) from exc
        return await self._protocol_detail(registration_id, user_id)

    async def detach_protocol_session(
        self, registration_id: str, user_id: str
    ) -> dict[str, Any]:
        links = await self.store.list_protocol_sessions(registration_id, user_id)
        if not links:
            raise PlatformConflict("no attached session to detach")
        latest = max(int(link["slot_index"]) for link in links)
        if latest != len(links):
            raise PlatformConflict("attached slots are not contiguous")
        await self.store.delete_protocol_session(registration_id, user_id, latest)
        return await self._protocol_detail(registration_id, user_id)

    async def protocol_analysis(
        self, registration_id: str, user_id: str
    ) -> dict[str, Any]:
        return await self._protocol_detail(registration_id, user_id)

    async def withdraw_protocol(self, registration_id: str, user_id: str) -> dict[str, Any]:
        existing = await self.store.get_protocol(registration_id, user_id)
        if existing is None:
            raise PlatformNotFound("registered protocol not found for this pseudonym")
        deleted = await self.store.delete_protocol(registration_id, user_id)
        return {"withdrawn": deleted, "registration_id": registration_id}

    async def branch_world(
        self,
        world_id: str,
        *,
        user_id: str,
        name: str,
        time_of_day: str,
        weather: str,
    ) -> dict[str, Any]:
        parent = await self.store.get_world(world_id)
        if parent is None:
            raise PlatformNotFound("world not found")
        if parent["user_id"] != user_id:
            raise PlatformForbidden("world belongs to a different pseudonym")
        clean_name = name.strip() if isinstance(name, str) else ""
        if not clean_name or len(clean_name) > 80:
            raise PlatformInvalid("world name must be 1-80 characters")
        time_of_day = time_of_day.strip() if isinstance(time_of_day, str) else ""
        weather = weather.strip() if isinstance(weather, str) else ""
        if not 1 <= len(time_of_day) <= 32 or not 1 <= len(weather) <= 32:
            raise PlatformInvalid("time_of_day and weather must be 1-32 characters")
        try:
            world = eidolon.generate_world(
                parent["template_id"],
                parent["seed"],
                {"time_of_day": time_of_day, "weather": weather},
            )
            props = eidolon.authored_props(parent["world"])
            if props:
                world = eidolon.with_authored_props(world, props)
        except ValueError as exc:
            raise PlatformInvalid(str(exc)) from exc
        world["world_id"] = f"world-{uuid.uuid4().hex}"
        return await self.store.create_world(
            world_id=str(uuid.uuid4()),
            user_id=user_id,
            name=clean_name,
            template_id=parent["template_id"],
            seed=parent["seed"],
            time_of_day=time_of_day,
            weather=weather,
            world=world,
            parent_world_id=world_id,
        )

    async def world_revisions(
        self, world_id: str, user_id: str, limit: int = 50
    ) -> dict[str, Any]:
        world = await self.store.get_world(world_id)
        if world is None:
            raise PlatformNotFound("world not found")
        if world["user_id"] != user_id:
            raise PlatformForbidden("world belongs to a different pseudonym")
        revisions = await self.store.list_world_revisions(world_id, limit=limit)
        return {
            "world_id": world_id,
            "current": {
                "name": world["name"],
                "time_of_day": world["time_of_day"],
                "weather": world["weather"],
                "revision": revisions[0]["revision"] if revisions else None,
                "updated_at": world["updated_at"],
                "content_digest": world["content_digest"],
            },
            "revisions": revisions,
        }

    async def compare_world_revisions(
        self,
        *,
        user_id: str,
        from_world_id: str,
        from_revision: int,
        to_world_id: str,
        to_revision: int,
    ) -> dict[str, Any]:
        sources = []
        for world_id in {from_world_id, to_world_id}:
            world = await self.store.get_world(world_id)
            if world is None:
                raise PlatformNotFound("world not found")
            if world["user_id"] != user_id:
                raise PlatformForbidden("world belongs to a different pseudonym")
        for world_id, revision in (
            (from_world_id, from_revision),
            (to_world_id, to_revision),
        ):
            snapshot = await self.store.get_world_revision(world_id, revision)
            if snapshot is None:
                raise PlatformNotFound("world revision not found")
            sources.append(snapshot)
        before, after = sources
        return {
            "from": {
                "world_id": from_world_id,
                "revision": before["revision"],
                "name": before["name"],
                "time_of_day": before["time_of_day"],
                "weather": before["weather"],
                "source": before["source"],
                "content_digest": before["content_digest"],
            },
            "to": {
                "world_id": to_world_id,
                "revision": after["revision"],
                "name": after["name"],
                "time_of_day": after["time_of_day"],
                "weather": after["weather"],
                "source": after["source"],
                "content_digest": after["content_digest"],
            },
            "diff": world_diff.compare_world_specs(
                before.get("world"),
                after.get("world"),
                before_meta=before,
                after_meta=after,
            ),
            "cross_world": from_world_id != to_world_id,
        }
    async def _update_world_checked(self, *args: Any, **kwargs: Any) -> dict[str, Any] | None:
        try:
            return await self.store.update_world(*args, **kwargs)
        except WorldRevisionConflict as exc:
            raise PlatformConflict(str(exc)) from exc

    async def restore_world_revision(
        self,
        world_id: str,
        *,
        user_id: str,
        revision: int,
        expected_updated_at: str | None = None,
    ) -> dict[str, Any]:
        world = await self.store.get_world(world_id)
        if world is None:
            raise PlatformNotFound("world not found")
        if world["user_id"] != user_id:
            raise PlatformForbidden("world belongs to a different pseudonym")
        snapshot = await self.store.get_world_revision(world_id, revision)
        if snapshot is None:
            raise PlatformNotFound("world revision not found")
        if expected_updated_at is None:
            latest = await self.store.list_world_revisions(world_id, limit=1)
            if latest and latest[0]["revision"] != revision:
                raise PlatformConflict(
                    "restoring an older revision requires expected_updated_at"
                )
            expected_updated_at = world["updated_at"]
        if world["updated_at"] != expected_updated_at:
            raise PlatformConflict("saved world changed after it was read; reload before editing")
        spec = snapshot.get("world")
        if not isinstance(spec, dict):
            raise PlatformInvalid("stored revision has no usable world specification")
        updated = await self._update_world_checked(
            world_id,
            time_of_day=snapshot["time_of_day"],
            weather=snapshot["weather"],
            world=spec,
            updated_at=iso(utcnow()),
            source=f"restored:{revision}",
            expected_updated_at=expected_updated_at,
            restored_from_revision=revision,
            restored_from_digest=snapshot["content_digest"],
        )
        if updated is None:
            raise PlatformNotFound("world not found")
        return {
            "world": updated,
            "restored_from_revision": revision,
            "restored_from_digest": snapshot["content_digest"],
        }

    async def update_world_atmosphere(
        self,
        world_id: str,
        *,
        user_id: str,
        time_of_day: str,
        weather: str,
        expected_updated_at: str | None = None,
    ) -> dict[str, Any]:
        world = await self.store.get_world(world_id)
        if world is None:
            raise PlatformNotFound("world not found")
        if world["user_id"] != user_id:
            raise PlatformForbidden("world belongs to a different pseudonym")
        if expected_updated_at is not None and world["updated_at"] != expected_updated_at:
            raise PlatformConflict("saved world changed after it was read; reload before editing")
        try:
            spec = eidolon.generate_world(
                world["template_id"],
                world["seed"],
                {"time_of_day": time_of_day, "weather": weather},
            )
            props = eidolon.authored_props(world["world"])
            if props:
                spec = eidolon.with_authored_props(spec, props)
            spec["world_id"] = world["world"].get("world_id", spec["world_id"])
        except ValueError as exc:
            raise PlatformInvalid(str(exc)) from exc
        updated = await self._update_world_checked(
            world_id,
            time_of_day=time_of_day,
            weather=weather,
            world=spec,
            updated_at=iso(utcnow()),
            expected_updated_at=expected_updated_at,
        )
        if updated is None:
            raise PlatformNotFound("world not found")
        return updated

    async def update_world_props(
        self,
        world_id: str,
        *,
        user_id: str,
        authored_props: list[dict[str, Any]],
        expected_updated_at: str | None = None,
    ) -> dict[str, Any]:
        world = await self.store.get_world(world_id)
        if world is None:
            raise PlatformNotFound("world not found")
        if world["user_id"] != user_id:
            raise PlatformForbidden("world belongs to a different pseudonym")
        if expected_updated_at is not None and world["updated_at"] != expected_updated_at:
            raise PlatformConflict("saved world changed after it was read; reload before editing")
        try:
            spec = eidolon.generate_world(
                world["template_id"],
                world["seed"],
                {"time_of_day": world["time_of_day"], "weather": world["weather"]},
            )
            if authored_props:
                spec = eidolon.with_authored_props(spec, authored_props)
            spec["world_id"] = world["world"].get("world_id", spec["world_id"])
        except ValueError as exc:
            raise PlatformInvalid(str(exc)) from exc
        updated = await self._update_world_checked(
            world_id,
            time_of_day=world["time_of_day"],
            weather=world["weather"],
            world=spec,
            updated_at=iso(utcnow()),
            expected_updated_at=expected_updated_at,
        )
        if updated is None:
            raise PlatformNotFound("world not found")
        return updated

    async def rename_world(
        self,
        world_id: str,
        user_id: str,
        name: str,
        expected_updated_at: str | None = None,
    ) -> dict[str, Any]:
        world = await self.store.get_world(world_id)
        if world is None:
            raise PlatformNotFound("world not found")
        if world["user_id"] != user_id:
            raise PlatformForbidden("world belongs to a different pseudonym")
        if expected_updated_at is not None and world["updated_at"] != expected_updated_at:
            raise PlatformConflict("saved world changed after it was read; reload before editing")
        clean_name = name.strip() if isinstance(name, str) else ""
        if not clean_name or len(clean_name) > 80:
            raise PlatformInvalid("world name must be 1-80 characters")
        try:
            updated = await self.store.rename_world(
                world_id,
                clean_name,
                iso(utcnow()),
                expected_updated_at=expected_updated_at,
            )
        except WorldRevisionConflict as exc:
            raise PlatformConflict(str(exc)) from exc
        if updated is None:
            raise PlatformNotFound("world not found")
        return updated

    async def delete_world(self, world_id: str, user_id: str) -> None:
        world = await self.store.get_world(world_id)
        if world is None:
            raise PlatformNotFound("world not found")
        if world["user_id"] != user_id:
            raise PlatformForbidden("world belongs to a different pseudonym")
        if not await self.store.delete_world(world_id):
            raise PlatformNotFound("world not found")

    async def world_library(self, user_id: str) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "worlds": await self.store.list_world_sessions(user_id),
        }

    async def list_sessions(
        self, user_id: str, limit: int = 20, offset: int = 0
    ) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "limit": limit,
            "offset": offset,
            "sessions": await self.store.list_sessions(user_id, limit, offset),
            "followups_due": await self.store.due_followups(user_id),
        }

    async def next_trial(self, session_id: str) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            if session["status"] != SessionStatus.ACTIVE.value:
                raise PlatformConflict("session is not active")
            if session["phase"] not in _OPEN_TRIAL_PHASES:
                raise PlatformConflict("no trials are available in this phase")
            open_trial = await self.store.get_open_trial(session_id)
            if open_trial is not None:
                if open_trial["phase"] != session["phase"]:
                    raise PlatformConflict("an open trial belongs to a different phase")
                return open_trial
            spec = self._phase_spec(session["workflow_id"], session["phase"])
            config = spec.config if spec is not None else {}
            target = int(config.get("trials", 1))
            answered = [
                trial
                for trial in await self.store.list_trials(session_id)
                if trial["status"] == "answered" and trial["phase"] == session["phase"]
            ]
            if len(answered) >= target:
                raise PlatformConflict("the trial target for this phase is complete; advance the phase")
            return await self._assign_trial(session, spec)

    async def answer_trial(self, session_id: str, request: TrainingAnswer) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            if session["status"] != SessionStatus.ACTIVE.value:
                raise PlatformConflict("session is not active")
            if session["phase"] not in _OPEN_TRIAL_PHASES:
                raise PlatformConflict("this phase does not accept training answers")
            trial = await self.store.get_trial(request.trial_id)
            if trial is None or trial["session_id"] != session_id:
                raise PlatformNotFound("unknown trial for this session")
            if trial["phase"] != session["phase"]:
                raise PlatformConflict("trial belongs to a different session phase")
            if trial["status"] != "assigned":
                raise PlatformConflict("trial was already answered")
            score, correct, feedback = score_item(
                trial["exercise_id"], trial["answer"], request.answer
            )
            answered_at = iso(utcnow())
            spec = self._phase_spec(session["workflow_id"], session["phase"])
            config = spec.config if spec is not None else {}
            target = int(config.get("trials", 1))
            answered = [
                item
                for item in await self.store.list_trials(session_id)
                if item["status"] == "answered" and item["phase"] == session["phase"]
            ]
            next_trial_record = None
            assignment_event = None
            policy = None
            if len(answered) + 1 < target:
                stats = await self._stats(session["user_id"])
                base = stats.get(trial["dimension"], adaptive.DimensionStat(trial["dimension"]))
                projected = {
                    **stats,
                    trial["dimension"]: _project_stat(
                        base,
                        score=score,
                        correct=correct,
                        confidence=request.confidence,
                    ),
                }
                next_trial_record, assignment_event, policy = await self._prepare_trial(
                    session, spec, stats=projected
                )
            observation = {
                "observation_id": f"obs_{uuid.uuid4().hex}",
                "session_id": session_id,
                "phase": session["phase"],
                "kind": ObservationKind.TASK_RESPONSE.value,
                "modality": ObservationModality.BEHAVIOURAL.value,
                "source": "hyperion.scoring",
                "quality": 1.0,
                "authorization": Authorization.BEHAVIOURAL.value,
                "uncertainty": None,
                "value": {
                    "trial_id": trial["trial_id"],
                    "exercise_id": trial["exercise_id"],
                    "dimension": trial["dimension"],
                    "difficulty": trial["difficulty"],
                    "score": score,
                    "correct": correct,
                    "confidence": request.confidence,
                    "latency_ms": request.latency_ms,
                },
                "provenance": {"scorer": "hyperion-v1", "policy": adaptive.POLICY_VERSION},
                "recorded_at": answered_at,
            }
            events = [
                {
                    "session_id": session_id,
                    "type": "training.answered",
                    "phase": session["phase"],
                    "payload": {
                        "trial_id": trial["trial_id"],
                        "exercise_id": trial["exercise_id"],
                        "dimension": trial["dimension"],
                        "score": score,
                        "correct": correct,
                    },
                }
            ]
            if assignment_event is not None:
                events.append({"session_id": session_id, **assignment_event})
            try:
                await self.store.answer_trial_atomic(
                    trial["trial_id"],
                    response=request.answer,
                    correct=correct,
                    score=score,
                    confidence=request.confidence,
                    latency_ms=request.latency_ms,
                    answered_at=answered_at,
                    observation=observation,
                    events=events,
                    next_trial=next_trial_record,
                )
            except ValueError as exc:
                raise PlatformConflict("trial was already answered") from exc
            updated = await self.store.get_trial(trial["trial_id"])
            if updated is None:
                raise PlatformConflict("answered trial could not be read back")
            stats = await self._stats(session["user_id"])
            stat = stats.get(trial["dimension"], adaptive.DimensionStat(trial["dimension"]))
            public_next = _public_trial_record(next_trial_record)
            return {
                "trial": _public_trial_record(updated),
                "feedback": feedback,
                "score": score,
                "correct": correct,
                "confidence": request.confidence,
                "next_difficulty": (
                    float(next_trial_record["difficulty"])
                    if next_trial_record is not None
                    else adaptive.next_difficulty(stat)
                ),
                "next_trial": (
                    {**public_next, "policy": policy}
                    if public_next is not None
                    else None
                ),
                "phase_complete": len(answered) + 1 >= target,
            }
    def _reflection_observation(
        self, session: dict[str, Any], reflection: ReflectionIn
    ) -> dict[str, Any]:
        return {
            "observation_id": f"obs_{uuid.uuid4().hex}",
            "session_id": session["session_id"],
            "phase": session["phase"],
            "kind": ObservationKind.SELF_REPORT.value,
            "modality": ObservationModality.SUBJECTIVE.value,
            "source": "reflection.form",
            "quality": 1.0,
            "authorization": Authorization.SELF_REPORT.value,
            "uncertainty": None,
            "value": reflection.model_dump(),
            "provenance": {"instrument": "imagina-reflection-v1", "validated": False},
            "recorded_at": iso(utcnow()),
        }

    async def record_reflection(self, session_id: str, reflection: ReflectionIn) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            self._require_active(session, "record a reflection")
            if session["phase"] != SessionPhase.REFLECTION.value:
                raise PlatformConflict("reflection can only be recorded in the reflection phase")
            pending = self._reflection_observation(session, reflection)
            try:
                observation = await self.store.add_observation_with_event(
                    pending,
                    event_type="reflection.recorded",
                    event_payload={
                        "vividness": reflection.vividness,
                        "comfort": reflection.comfort,
                    },
                    once_event_type=True,
                )
            except DuplicateEventConflict as exc:
                raise PlatformConflict("reflection was already recorded") from exc
            return {"observation": observation}
    async def record_observation(self, session_id: str, payload: ObservationIn) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            self._require_active(session, "record an observation")
            self._require_sensor_consent(session, payload.modality)
            self._validate_observation(payload)
            recorded_at = payload.recorded_at or utcnow()
            pending = {
                "observation_id": f"obs_{uuid.uuid4().hex}",
                "session_id": session_id,
                "phase": session["phase"],
                "kind": payload.kind.value,
                "modality": payload.modality.value,
                "source": payload.source,
                "quality": payload.quality,
                "authorization": payload.authorization.value,
                "uncertainty": payload.uncertainty,
                "value": payload.value,
                "provenance": payload.provenance,
                "recorded_at": iso(recorded_at),
            }
            observation = await self.store.add_observation_with_event(
                pending,
                event_type="observation.recorded",
                event_payload={
                    "observation_id": pending["observation_id"],
                    "kind": pending["kind"],
                    "authorization": pending["authorization"],
                },
            )
            return {"observation": observation}

    @staticmethod
    def _require_sensor_consent(
        session: dict[str, Any], modality: ObservationModality
    ) -> None:
        if modality in SENSITIVE_MODALITIES and not (session.get("consent") or {}).get(
            "optional_sensors"
        ):
            raise PlatformForbidden(
                "sensor data requires optional_sensors consent for this session"
            )

    def _validate_observation(self, payload: ObservationIn) -> None:
        required = _KIND_AUTH.get(payload.kind)
        if required is not None and payload.authorization is not required:
            raise PlatformInvalid(
                f"{payload.kind.value} observations require authorization={required.value}"
            )
        if required is None and payload.authorization is Authorization.BEHAVIOURAL:
            raise PlatformInvalid("non-behavioural observations cannot claim behavioural authorization")
        if payload.kind is ObservationKind.NEURAL and payload.modality not in {
            ObservationModality.ELECTROPHYSIOLOGY,
            ObservationModality.HAEMODYNAMIC,
        }:
            raise PlatformInvalid("neural observations require an electrophysiology or haemodynamic modality")
        if payload.modality in SENSITIVE_MODALITIES and payload.authorization is Authorization.SELF_REPORT:
            raise PlatformInvalid("sensitive sensor modalities cannot carry self-report authorization")
        if "simulated" in payload.source.lower() and payload.authorization is not Authorization.SIMULATED:
            raise PlatformInvalid("simulated sources must use authorization=simulated")

    async def record_sensor_replay(
        self, session_id: str, payload: SensorReplayIn
    ) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            self._require_active(session, "record a sensor replay")
            self._require_sensor_consent(session, payload.modality)
            if payload.authorization not in {
                Authorization.RESEARCH_LOCAL,
                Authorization.SIMULATED,
            }:
                raise PlatformInvalid(
                    "sensor replay requires authorization=research_local or authorization=simulated"
                )
            if "simulated" in payload.source.lower() and payload.authorization is not Authorization.SIMULATED:
                raise PlatformInvalid("simulated sources must use authorization=simulated")
            kind = _REPLAY_KINDS.get(payload.modality)
            if kind is None:
                raise PlatformInvalid(
                    "sensor replay supports oculomotor, cardiac, respiratory, electrophysiology, "
                    "or haemodynamic modalities"
                )
            for index, window in enumerate(payload.windows):
                if not all(math.isfinite(value) for value in window.features.values()):
                    raise PlatformInvalid(f"window {index} contains a non-finite feature")
            quality_report = assess_replay_windows(
                [
                    {
                        "start_s": window.start_s,
                        "end_s": window.end_s,
                        "quality": window.quality,
                        "features": window.features,
                    }
                    for window in payload.windows
                ]
            )
            recorded_at = iso(utcnow())
            observations = [
                {
                    "observation_id": f"obs_{uuid.uuid4().hex}",
                    "session_id": session_id,
                    "phase": session["phase"],
                    "kind": kind.value,
                    "modality": payload.modality.value,
                    "source": payload.source,
                    "quality": window.quality,
                    "authorization": payload.authorization.value,
                    "uncertainty": payload.uncertainty,
                    "value": {
                        "features": window.features,
                        "window_start_s": window.start_s,
                        "window_end_s": window.end_s,
                    },
                    "provenance": {
                        **payload.provenance,
                        "replay_schema": payload.schema_version,
                        "sample_rate_hz": payload.sample_rate_hz,
                        "units": payload.units,
                        "window_index": index,
                    },
                    "recorded_at": recorded_at,
                }
                for index, window in enumerate(payload.windows)
            ]
            await self.store.add_observations_with_event(
                observations,
                event_type="observation.replay_recorded",
                event_payload={
                    "kind": kind.value,
                    "modality": payload.modality.value,
                    "source": payload.source,
                    "authorization": payload.authorization.value,
                    "windows": len(payload.windows),
                },
            )
            qualities = [window.quality for window in payload.windows]
            return {
                "session_id": session_id,
                "recorded": len(payload.windows),
                "kind": kind.value,
                "modality": payload.modality.value,
                "authorization": payload.authorization.value,
                "mean_quality": round(sum(qualities) / len(qualities), 4),
                "window_start_s": payload.windows[0].start_s,
                "window_end_s": payload.windows[-1].end_s,
                "quality_report": quality_report,
                "note": (
                    "Offline replay windows recorded for local research inspection. They are not "
                    "live device data, are not validated neural measures, and do not alter progress."
                ),
            }

    async def observations(self, session_id: str) -> dict[str, Any]:
        await self._require_session(session_id)
        rows = await self.store.list_observations(session_id)
        return {
            "session_id": session_id,
            "count": len(rows),
            "observations": rows,
            "note": (
                "Observations retain their source, modality, quality, and authorization labels. "
                "Only self-report and behavioural observations feed progress."
            ),
        }

    async def record_experience_stage(
        self,
        session_id: str,
        stage_id: str,
        decision: str | None,
        note: str,
        elapsed_seconds: int | None = None,
    ) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            self._require_active(session, "complete an experience stage")
            if session["phase"] != SessionPhase.EXPERIENCE.value:
                raise PlatformConflict("the session is not in the experience phase")
            if not session["scenario_id"]:
                raise PlatformInvalid("session has no scenario")
            completed = await self._completed_stages(session_id)
            scenario = await self._resolve_scenario(
                session["scenario_id"], session["user_id"]
            )
            order = [stage["stage_id"] for stage in scenario["stages"]]
            if stage_id not in order:
                raise PlatformInvalid(f"unknown stage: {stage_id}")
            if stage_id in completed:
                raise PlatformConflict("stage already completed")
            expected = order[len(completed)]
            if stage_id != expected:
                raise PlatformConflict(f"next stage is {expected}")
            stage = scenario["stages"][order.index(stage_id)]
            reaction = eidolon.scripted_reaction(scenario, stage_id, decision)
            if decision is not None:
                allowed = {
                    option
                    for point in stage["decision_points"]
                    for option in point["options"]
                }
                if not allowed:
                    raise PlatformInvalid("this stage has no decision points")
                if decision not in allowed:
                    raise PlatformInvalid("decision is not an option for this stage")
            try:
                await self.store.append_event_once(
                    session_id,
                    "experience.stage_completed",
                    session["phase"],
                    {
                        "stage_id": stage_id,
                        "decision": decision,
                        "reaction": reaction,
                        "note": note[:500],
                        "elapsed_seconds": elapsed_seconds,
                    },
                    unique_key="stage_id",
                    unique_value=stage_id,
                )
            except DuplicateEventConflict as exc:
                raise PlatformConflict("stage already completed") from exc
            progress = eidolon.validate_scenario_progress(
                session["scenario_id"], scenario, completed + [stage_id]
            )
            progress["character_turn"] = reaction
            return progress

    async def record_preparation_step(
        self, session_id: str, step_index: int, comfort: int | None
    ) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            self._require_active(session, "complete a preparation step")
            if session["phase"] != SessionPhase.PREPARATION.value:
                raise PlatformConflict("the session is not in the preparation phase")
            if not session["protocol_id"]:
                raise PlatformInvalid("session has no preparation protocol")
            try:
                protocol = hypnos.get_protocol(
                    session["protocol_id"], await self._authored_protocols()
                )
            except hypnos.ProtocolDisabled as exc:
                raise CapabilityDisabled(exc.reason) from exc
            if not await self._preparation_authorized(session["protocol_id"]):
                raise CapabilityDisabled(
                    "this protocol requires an expert authorization decision for its current content"
                )
            steps = [step["index"] for step in protocol["steps"]]
            completed = await self._completed_steps(session_id)
            if step_index not in steps:
                raise PlatformInvalid(f"unknown step: {step_index}")
            if step_index in completed:
                raise PlatformConflict("step already completed")
            expected = steps[len(completed)]
            if step_index != expected:
                raise PlatformConflict(f"next step is {expected}")
            try:
                await self.store.append_event_once(
                    session_id,
                    "preparation.step_completed",
                    session["phase"],
                    {"step_index": step_index, "comfort": comfort},
                    unique_key="step_index",
                    unique_value=step_index,
                )
            except DuplicateEventConflict as exc:
                raise PlatformConflict("step already completed") from exc
            return {
                "protocol_id": session["protocol_id"],
                "completed_steps": completed + [step_index],
                "next_step": steps[len(completed) + 1] if len(completed) + 1 < len(steps) else None,
                "complete": len(completed) + 1 == len(steps),
            }

    async def advance(self, session_id: str, request: PhaseAdvance) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            request_digest = None
            if request.request_id:
                request_digest = hashlib.sha256(
                    json.dumps(
                        {"notes": request.notes, "payload": request.payload},
                        sort_keys=True,
                        separators=(",", ":"),
                        default=str,
                    ).encode("utf-8")
                ).hexdigest()
                for event in await self.store.list_events(session_id):
                    if (
                        event["type"] == "session.phase_changed"
                        and event["payload"].get("request_id") == request.request_id
                    ):
                        recorded = event["payload"].get("request_digest")
                        if recorded is not None and recorded != request_digest:
                            raise PlatformConflict(
                                "request_id was already used for a different transition"
                            )
                        return await self.snapshot(session_id)
            if session["status"] != SessionStatus.ACTIVE.value:
                raise PlatformConflict("session is not active")
            if request.from_phase is not None and request.from_phase != session["phase"]:
                raise PlatformConflict(
                    "session phase changed concurrently; refresh before advancing"
                )
            workflow = get_workflow(session["workflow_id"])
            index = next(
                (i for i, spec in enumerate(workflow.phases) if spec.phase.value == session["phase"]),
                None,
            )
            if index is None:
                raise PlatformConflict("the session has no current workflow phase")
            spec = workflow.phases[index]
            extra_events, observation = await self._check_phase_complete(session, spec, request)

            events: list[dict[str, Any]] = [
                *[{"session_id": session_id, **event} for event in extra_events],
                {
                    "type": "phase.completed",
                    "phase": session["phase"],
                    "payload": {"notes": request.notes[:500]},
                }
            ]
            trial: dict[str, Any] | None = None
            if index + 1 >= len(workflow.phases):
                target_phase = SessionPhase.COMPLETE.value
                target_status = SessionStatus.COMPLETED.value
                completed_at = iso(utcnow())
            else:
                next_spec = workflow.phases[index + 1]
                target_phase = next_spec.phase.value
                target_status = SessionStatus.ACTIVE.value
                completed_at = None
                if next_spec.phase in {SessionPhase.BASELINE, SessionPhase.TRAINING}:
                    trial, assignment_event, _ = await self._prepare_trial(
                        {**session, "phase": target_phase}, next_spec
                    )
                    events.append(assignment_event)
            events.append(
                {
                    "type": "session.phase_changed",
                    "phase": target_phase,
                    "payload": {
                        "from": spec.phase.value,
                        "to": target_phase,
                        **(
                            {
                                "request_id": request.request_id,
                                "request_digest": request_digest,
                            }
                            if request.request_id
                            else {}
                        ),
                    },
                }
            )
            try:
                await self.store.transition_session(
                    session_id,
                    phase=target_phase,
                    status=target_status,
                    completed_at=completed_at,
                    events=events,
                    trial=trial,
                    observation=observation,
                    expected_phase=spec.phase.value,
                )
            except SessionPhaseConflict as exc:
                raise PlatformConflict(
                    "session phase changed concurrently; reload and retry"
                ) from exc
            return await self.snapshot(session_id)

    async def _check_phase_complete(
        self, session: dict[str, Any], spec: Any, request: PhaseAdvance
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        phase = spec.phase
        payload = request.payload
        if phase is SessionPhase.BASELINE or phase is SessionPhase.TRAINING:
            answered = [
                trial
                for trial in await self.store.list_trials(session["session_id"])
                if trial["status"] == "answered" and trial["phase"] == session["phase"]
            ]
            target = int(spec.config.get("trials", 1))
            if len(answered) < target:
                raise PlatformConflict(
                    f"complete {target} trial(s) before advancing; "
                    f"{len(answered)} answered in this phase"
                )
            return [], None
        if phase is SessionPhase.PREPARATION:
            if payload.get("skipped"):
                reason = str(payload.get("reason", "")).strip()
                if not reason:
                    raise PlatformInvalid("skipping preparation requires a reason")
                return [
                    {
                        "type": "preparation.skipped",
                        "phase": phase.value,
                        "payload": {"reason": reason[:300]},
                    }
                ], None
            if payload.get("stopped"):
                return [
                    {
                        "type": "preparation.stopped",
                        "phase": phase.value,
                        "payload": {"by": "participant"},
                    }
                ], None
            if not session["protocol_id"]:
                raise PlatformInvalid("session has no preparation protocol")
            try:
                protocol = hypnos.get_protocol(
                    session["protocol_id"], await self._authored_protocols()
                )
            except hypnos.ProtocolDisabled as exc:
                raise CapabilityDisabled(exc.reason) from exc
            if not await self._preparation_authorized(session["protocol_id"]):
                raise CapabilityDisabled(
                    "this protocol requires an expert authorization decision for its current content"
                )
            completed = await self._completed_steps(session["session_id"])
            result = hypnos.verify_playback_complete(protocol, completed)
            if not result["complete"]:
                raise PlatformConflict("complete or stop the preparation before advancing")
            comfort_after = payload.get("comfort_after")
            if comfort_after is not None:
                if (
                    isinstance(comfort_after, bool)
                    or not isinstance(comfort_after, int)
                    or not 0 <= comfort_after <= 10
                ):
                    raise PlatformInvalid("comfort_after must be an integer from 0 to 10")
                observation = self._comfort_observation(session, comfort_after)
            else:
                observation = None
            return [], observation
        if phase is SessionPhase.EXPERIENCE:
            completed = await self._completed_stages(session["session_id"])
            if payload.get("skipped"):
                reason = str(payload.get("reason", "")).strip()
                if not reason:
                    raise PlatformInvalid("skipping the experience requires a reason")
                return [
                    {
                        "type": "experience.skipped",
                        "phase": phase.value,
                        "payload": {"reason": reason[:300]},
                    }
                ], None
            scenario = await self._resolve_scenario(
                str(session["scenario_id"]), session["user_id"]
            )
            result = eidolon.validate_scenario_progress(
                str(session["scenario_id"]), scenario, completed
            )
            if not result["complete"]:
                raise PlatformConflict("complete or skip the scenario before advancing")
            return [], None
        if phase is SessionPhase.REFLECTION:
            if payload.get("reflection"):
                try:
                    reflection = ReflectionIn.model_validate(payload["reflection"])
                except Exception as exc:  # pydantic error is translated, never leaked raw
                    raise PlatformInvalid("reflection payload is invalid") from exc
                return [
                    {
                        "type": "reflection.recorded",
                        "phase": phase.value,
                        "payload": {
                            "vividness": reflection.vividness,
                            "comfort": reflection.comfort,
                        },
                    }
                ], self._reflection_observation(session, reflection)
            observations = await self.store.list_observations(
                session["session_id"], SessionPhase.REFLECTION.value
            )
            if not any(item["source"] == "reflection.form" for item in observations):
                raise PlatformConflict("record a reflection before advancing")
            return [], None
        if phase is SessionPhase.FOLLOWUP:
            followups = await self.store.list_followups(session["session_id"])
            if any(item["status"] == "scheduled" for item in followups):
                raise PlatformConflict("complete the scheduled follow-up before closing the session")
            return [], None
        return [], None

    def _comfort_observation(self, session: dict[str, Any], comfort: int) -> dict[str, Any]:
        return {
            "observation_id": f"obs_{uuid.uuid4().hex}",
            "session_id": session["session_id"],
            "phase": session["phase"],
            "kind": ObservationKind.SELF_REPORT.value,
            "modality": ObservationModality.SUBJECTIVE.value,
            "source": "preparation.comfort_check",
            "quality": 1.0,
            "authorization": Authorization.SELF_REPORT.value,
            "uncertainty": None,
            "value": {"comfort": comfort, "timing": "after_preparation"},
            "provenance": {"instrument": "comfort-single-item", "validated": False},
            "recorded_at": iso(utcnow()),
        }
    async def set_status(self, session_id: str, action: str) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            if action == "pause":
                if session["status"] != SessionStatus.ACTIVE.value:
                    raise PlatformConflict("only an active session can be paused")
                target_status = SessionStatus.PAUSED.value
            elif action == "resume":
                if session["status"] != SessionStatus.PAUSED.value:
                    raise PlatformConflict("only a paused session can be resumed")
                target_status = SessionStatus.ACTIVE.value
            elif action == "cancel":
                if session["status"] in {SessionStatus.COMPLETED.value, SessionStatus.CANCELLED.value}:
                    raise PlatformConflict("session is already terminal")
                target_status = SessionStatus.CANCELLED.value
            else:
                raise PlatformInvalid(f"unknown action: {action}")
            try:
                await self.store.set_session_status(
                    session_id,
                    status=target_status,
                    event_type=f"session.{action}",
                    phase=session["phase"],
                    payload={"from": session["status"], "to": target_status},
                    expected_status=session["status"],
                )
            except SessionStatusConflict as exc:
                raise PlatformConflict(
                    "session status changed concurrently; reload and retry"
                ) from exc
            return await self.snapshot(session_id)

    async def retention_task(
        self, session_id: str, followup_id: str, form: int = 1
    ) -> dict[str, Any]:
        if form not in (1, 2):
            raise PlatformInvalid("retention form must be 1 or 2")
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            self._require_active(session, "start a retention check")
            if session["phase"] != SessionPhase.FOLLOWUP.value:
                raise PlatformConflict("retention checks are only available in the follow-up phase")
            followups = await self.store.list_followups(session_id)
            followup = next((item for item in followups if item["followup_id"] == followup_id), None)
            if followup is None:
                raise PlatformNotFound("unknown follow-up for this session")
            if followup["status"] == "completed":
                raise PlatformConflict("follow-up already completed")
            existing = [
                item
                for item in await self.store.list_trials(session_id)
                if item["phase"] == SessionPhase.FOLLOWUP.value
                and item["trial_index"] == 9_999 + form
            ]
            if existing:
                trial = await self.store.get_trial(existing[-1]["trial_id"])
                if trial is None:
                    raise PlatformNotFound("retention trial not found")
                return {
                    "trial_id": trial["trial_id"],
                    "exercise_id": trial["exercise_id"],
                    "dimension": trial["dimension"],
                    "status": trial["status"],
                    "task": trial["item"],
                    "instructions": EXERCISES_BY_ID["scene-recall-v1"].instructions,
                    "score": trial["score"],
                    "form": form,
                    "form_count": 2,
                }
            difficulty = 0.6
            seed_label = "retention" if form == 1 else "retention-parallel"
            public_item, answer = generate_item(
                "scene-recall-v1",
                difficulty,
                _seed_for(session_id, 9_999 + form, seed_label),
            )
            try:
                trial = await self.store.assign_trial(
                    session_id,
                    phase=SessionPhase.FOLLOWUP.value,
                    exercise_id="scene-recall-v1",
                    dimension="scene_reconstruction",
                    difficulty=difficulty,
                    trial_index=9_999 + form,
                    item=public_item,
                    answer=answer,
                    assigned_at=iso(utcnow()),
                )
            except sqlite3.IntegrityError as exc:
                existing = [
                    item
                    for item in await self.store.list_trials(session_id)
                    if item["phase"] == SessionPhase.FOLLOWUP.value
                    and item["trial_index"] == 9_999 + form
                ]
                if not existing:
                    raise PlatformConflict("retention trial changed concurrently") from exc
                trial = await self.store.get_trial(existing[-1]["trial_id"])
                if trial is None:
                    raise PlatformNotFound("retention trial not found") from exc
                return {
                    "trial_id": trial["trial_id"],
                    "exercise_id": trial["exercise_id"],
                    "dimension": trial["dimension"],
                    "status": trial["status"],
                    "task": trial["item"],
                    "instructions": EXERCISES_BY_ID["scene-recall-v1"].instructions,
                    "score": trial["score"],
                    "form": form,
                    "form_count": 2,
                }
            await self.store.append_event(
                session_id,
                "followup.retention_assigned",
                SessionPhase.FOLLOWUP.value,
                {
                    "followup_id": followup_id,
                    "trial_id": trial["trial_id"],
                    "exercise_id": "scene-recall-v1",
                    "form": form,
                },
            )
            return {
                "trial_id": trial["trial_id"],
                "exercise_id": "scene-recall-v1",
                "dimension": "scene_reconstruction",
                "status": "assigned",
                "task": public_item,
                "instructions": EXERCISES_BY_ID["scene-recall-v1"].instructions,
                "score": None,
                "form": form,
                "form_count": 2,
            }

    async def answer_retention(
        self, session_id: str, followup_id: str, request: TrainingAnswer
    ) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            self._require_active(session, "answer a retention check")
            if session["phase"] != SessionPhase.FOLLOWUP.value:
                raise PlatformConflict("retention checks are only available in the follow-up phase")
            followups = await self.store.list_followups(session_id)
            followup = next((item for item in followups if item["followup_id"] == followup_id), None)
            if followup is None:
                raise PlatformNotFound("unknown follow-up for this session")
            if followup["status"] == "completed":
                raise PlatformConflict("follow-up already completed")
            trial = await self.store.get_trial(request.trial_id)
            if (
                trial is None
                or trial["session_id"] != session_id
                or trial["phase"] != SessionPhase.FOLLOWUP.value
            ):
                raise PlatformNotFound("unknown retention trial for this session")
            if trial["status"] != "assigned":
                raise PlatformConflict("retention trial was already answered")
            score, correct, feedback = score_item(
                trial["exercise_id"], trial["answer"], request.answer
            )
            answered_at = iso(utcnow())
            early = _followup_is_early(followup, utcnow())
            form_scores: dict[str, float] = {}
            for item in await self.store.list_trials(session_id):
                if (
                    item["phase"] == SessionPhase.FOLLOWUP.value
                    and 10_000 <= item["trial_index"] <= 10_001
                    and item["status"] == "answered"
                    and item["score"] is not None
                ):
                    form_scores[str(item["trial_index"] - 9_999)] = float(item["score"])
            if 10_000 <= trial["trial_index"] <= 10_001:
                form_scores[str(trial["trial_index"] - 9_999)] = score
            payload: dict[str, Any] = {
                "objective_scores": form_scores,
                "objective_exercise": trial["exercise_id"],
                "objective_dimension": trial["dimension"],
                "early": early,
                "due_at": followup["due_at"],
            }
            if "1" in form_scores:
                payload["objective_score"] = form_scores["1"]
            else:
                payload["objective_score"] = score
            if len(form_scores) == 2:
                values = list(form_scores.values())
                payload["parallel_form"] = {
                    "form_scores": form_scores,
                    "mean": round(sum(values) / 2, 4),
                    "absolute_difference": round(abs(values[0] - values[1]), 4),
                    "n_forms": 2,
                    "label": "parallel-form difference (descriptive)",
                    "note": (
                        "Two different fixed-difficulty held-out forms at one occasion. This is not "
                        "test-retest reliability, an intraclass correlation, or evidence of transfer."
                    ),
                }
            observation = {
                "observation_id": f"obs_{uuid.uuid4().hex}",
                "session_id": session_id,
                "phase": SessionPhase.FOLLOWUP.value,
                "kind": ObservationKind.TASK_RESPONSE.value,
                "modality": ObservationModality.BEHAVIOURAL.value,
                "source": "hyperion.retention",
                "quality": 1.0,
                "authorization": Authorization.BEHAVIOURAL.value,
                "uncertainty": None,
                "value": {
                    "trial_id": trial["trial_id"],
                    "exercise_id": trial["exercise_id"],
                    "dimension": trial["dimension"],
                    "difficulty": trial["difficulty"],
                    "score": score,
                    "correct": correct,
                    "confidence": request.confidence,
                    "latency_ms": request.latency_ms,
                    "followup_id": followup_id,
                    "held_out": True,
                    "form": trial["trial_index"] - 9_999,
                    "early": early,
                    "due_at": followup["due_at"],
                },
                "provenance": {
                    "scorer": "hyperion-v1",
                    "occasion": "delayed_retention",
                    "timing": "early" if early else "due",
                },
                "recorded_at": answered_at,
            }
            try:
                await self.store.answer_trial_atomic(
                    trial["trial_id"],
                    response=request.answer,
                    correct=correct,
                    score=score,
                    confidence=request.confidence,
                    latency_ms=request.latency_ms,
                    answered_at=answered_at,
                    observation=observation,
                    events=[
                        {
                            "session_id": session_id,
                            "type": "followup.retention_answered",
                            "phase": SessionPhase.FOLLOWUP.value,
                            "payload": {
                                "followup_id": followup_id,
                                "trial_id": trial["trial_id"],
                                "score": score,
                                "correct": correct,
                                "form": trial["trial_index"] - 9_999,
                                "early": early,
                            },
                        }
                    ],
                    followup_update={"followup_id": followup_id, "payload": payload},
                )
            except ValueError as exc:
                raise PlatformConflict("retention trial was already answered") from exc
            return {
                "trial_id": trial["trial_id"],
                "score": score,
                "correct": correct,
                "feedback": feedback,
                "held_out": True,
                "form": trial["trial_index"] - 9_999,
                "early": early,
                "parallel_form": payload.get("parallel_form"),
            }

    async def complete_followup(
        self, session_id: str, followup_id: str, reflection: ReflectionIn
    ) -> dict[str, Any]:
        async with self._lock(session_id):
            session = await self._require_session(session_id)
            self._require_active(session, "complete a follow-up")
            if session["phase"] != SessionPhase.FOLLOWUP.value:
                raise PlatformConflict("follow-ups can only be completed in the follow-up phase")
            followups = await self.store.list_followups(session_id)
            followup = next((item for item in followups if item["followup_id"] == followup_id), None)
            if followup is None:
                raise PlatformNotFound("unknown follow-up for this session")
            if followup["status"] == "completed":
                raise PlatformConflict("follow-up already completed")
            completed_at = iso(utcnow())
            early = _followup_is_early(followup, utcnow())
            observation = {
                "observation_id": f"obs_{uuid.uuid4().hex}",
                "session_id": session_id,
                "phase": SessionPhase.FOLLOWUP.value,
                "kind": ObservationKind.SELF_REPORT.value,
                "modality": ObservationModality.SUBJECTIVE.value,
                "source": "followup.retention",
                "quality": 1.0,
                "authorization": Authorization.SELF_REPORT.value,
                "uncertainty": None,
                "value": {
                    **reflection.model_dump(),
                    "followup_id": followup_id,
                    "early": early,
                    "due_at": followup["due_at"],
                },
                "provenance": {
                    "instrument": "imagina-reflection-v1",
                    "occasion": "retention",
                    "timing": "early" if early else "due",
                },
                "recorded_at": completed_at,
            }
            try:
                await self.store.complete_followup_atomic(
                    followup_id,
                    session_id,
                    payload={
                        "vividness": reflection.vividness,
                        "control": reflection.control,
                        "early": early,
                        "due_at": followup["due_at"],
                    },
                    completed_at=completed_at,
                    observation=observation,
                    event={
                        "type": "followup.completed",
                        "phase": SessionPhase.COMPLETE.value,
                        "payload": {
                            "followup_id": followup_id,
                            "early": early,
                            "due_at": followup["due_at"],
                        },
                    },
                )
            except ValueError as exc:
                raise PlatformConflict("follow-up already completed") from exc
            return await self.snapshot(session_id)

    def signing_key_info(self) -> dict[str, Any]:
        return signing.key_info()

    def create_signing_key(self, replace_existing: bool = False) -> dict[str, Any]:
        try:
            return signing.create_key(replace_existing)
        except OSError as exc:
            raise PlatformConflict(f"could not write the signing key: {exc}") from exc

    async def sign_apit_manifest(self, experiment_id: str | None = None) -> dict[str, Any]:
        manifest = await apit.ApitService(self.store).export_manifest(experiment_id)
        try:
            return signing.sign_manifest(manifest)
        except FileNotFoundError as exc:
            raise PlatformConflict(
                "no signing key exists; create one before requesting a signed manifest"
            ) from exc

    async def preview_protocol(
        self, protocol_id: str, consent: ConsentIn, comfort_before: int
    ) -> dict[str, Any]:
        if not await self._preparation_authorized(protocol_id):
            raise CapabilityDisabled(
                "this protocol requires an expert authorization decision for its current content"
            )
        try:
            return hypnos.prepare_session(
                protocol_id, consent, comfort_before, await self._authored_protocols()
            )
        except KeyError as exc:
            raise PlatformInvalid(f"unknown protocol: {protocol_id}") from exc
        except hypnos.ProtocolDisabled as exc:
            raise CapabilityDisabled(exc.reason) from exc
        except PermissionError as exc:
            raise PlatformForbidden(str(exc)) from exc

    async def export_session(self, session_id: str) -> dict[str, Any]:
        """Local, schema-versioned export with no server answer keys."""
        session = await self._require_session(session_id)
        workflow = get_workflow(session["workflow_id"])
        trials = await self.store.list_trial_records(session_id)
        return _with_integrity({
            "schema_version": "imagina-platform-export-v2",
            "exported_at": iso(utcnow()),
            "claim_ceiling": OPERATING_CEILING,
            "claim_statement": CLAIM_STATEMENT,
            "prohibited_claims": list(PROHIBITED_CLAIMS),
            "session": session,
            "workflow": {
                "workflow_id": workflow.workflow_id,
                "title": workflow.title,
                "summary": workflow.summary,
                "phases": [
                    {
                        "phase": spec.phase.value,
                        "engine": spec.engine.value,
                        "title": spec.title,
                        "config": spec.config,
                    }
                    for spec in workflow.phases
                ],
            },
            "events": await self.store.list_events(session_id),
            "trials": trials,
            "phase_analysis": phase_contrast.phase_contrast(trials),
            "observations": await self.store.list_observations(session_id),
            "followups": await self.store.list_followups(session_id),
            "export_notes": (
                "Server answer keys are intentionally omitted so an exported session cannot be "
                "replayed as an answer sheet. Scores were computed before export. Phase analysis "
                "is descriptive only: phases run in a fixed order, use different items, and do not "
                "support a causal, efficacy, or transfer claim."
            ),
        })

    async def export_signed_session(self, session_id: str) -> dict[str, Any]:
        bundle = await self.export_session(session_id)
        if not signing.key_info()["exists"]:
            raise PlatformConflict("no signing key exists")
        return signing.sign_manifest(bundle)
    async def delete_session(self, session_id: str) -> dict[str, Any]:
        async with self._lock(session_id):
            await self._require_session(session_id)
            deleted = await self.store.delete_session(session_id)
            if not deleted:
                raise PlatformNotFound(f"session {session_id} was not deleted")
            return {"deleted": True, "session_id": session_id}

    async def data_summary(self) -> dict[str, Any]:
        return {
            "storage": "local_sqlite",
            "network_sync": False,
            "telemetry": False,
            "counts": await self.store.data_counts(),
            "claim_ceiling": OPERATING_CEILING,
        }

    async def export_trials_csv(self, user_id: str) -> dict[str, Any]:
        rows = await self.store.trial_export_rows(user_id)
        columns = (
            "user_id",
            "session_id",
            "workflow_id",
            "goal",
            "trial_id",
            "phase",
            "exercise_id",
            "dimension",
            "difficulty",
            "trial_index",
            "status",
            "score",
            "correct",
            "confidence",
            "latency_ms",
            "assigned_at",
            "answered_at",
            "response_json",
        )

        def cell(value: Any) -> Any:
            if value is None:
                return ""
            if isinstance(value, str) and value[:1] in {"=", "+", "-", "@", "\t", "\r"}:
                return "'" + value
            return value

        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(columns)
        for row in rows:
            writer.writerow(
                [
                    cell(row["user_id"]),
                    cell(row["session_id"]),
                    cell(row["workflow_id"]),
                    cell(row["goal"]),
                    cell(row["trial_id"]),
                    cell(row["phase"]),
                    cell(row["exercise_id"]),
                    cell(row["dimension"]),
                    cell(row["difficulty"]),
                    cell(row["trial_index"]),
                    cell(row["status"]),
                    cell(row["score"]),
                    "" if row["correct"] is None else int(row["correct"]),
                    cell(row["confidence"]),
                    cell(row["latency_ms"]),
                    cell(row["assigned_at"]),
                    cell(row["answered_at"]),
                    cell(row["response_json"]),
                ]
            )
        return {
            "user_id": user_id,
            "row_count": len(rows),
            "filename": f"imagina-trials-{iso(utcnow())[:10]}.csv",
            "content": buffer.getvalue(),
        }

    async def export_session_phases_csv(self, session_id: str) -> dict[str, Any]:
        """Descriptive phase summary for one session; not an effect estimate."""
        await self._require_session(session_id)
        trials = await self.store.list_trial_records(session_id)
        summary = phase_contrast.summarize_phases(trials)
        columns = (
            "phase",
            "answered_trials",
            "sessions",
            "mean_score",
            "accuracy",
            "mean_confidence",
            "mean_latency_ms",
            "status",
            "interpretation",
        )
        interpretation = (
            "Descriptive only; phases are fixed-order with different items. "
            "Not an efficacy, learning, ability, or transfer estimate."
        )
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(columns)
        for row in summary["phases"]:
            writer.writerow(
                [
                    row["phase"],
                    row["answered_trials"],
                    row["sessions"],
                    "" if row["mean_score"] is None else row["mean_score"],
                    "" if row["accuracy"] is None else row["accuracy"],
                    "" if row["mean_confidence"] is None else row["mean_confidence"],
                    "" if row["mean_latency_ms"] is None else row["mean_latency_ms"],
                    row["status"],
                    interpretation,
                ]
            )
        return {
            "session_id": session_id,
            "row_count": len(summary["phases"]),
            "filename": f"imagina-session-{session_id}-phases.csv",
            "content": buffer.getvalue(),
            "note": interpretation,
        }

    async def data_integrity(self) -> dict[str, Any]:
        report = await self.store.data_integrity()
        issues: list[dict[str, Any]] = report["issues"]
        authored = await self.store.list_authored_preparation_protocols()
        bad_protocols: list[str] = []
        for row in authored:
            try:
                protocol = json.loads(row["protocol_json"])
                digest = hypnos.protocol_digest(row["protocol_id"], {row["protocol_id"]: protocol})
            except (ValueError, TypeError, KeyError):
                bad_protocols.append(row["protocol_id"])
                continue
            if protocol.get("protocol_id") != row["protocol_id"] or digest != row["digest"]:
                bad_protocols.append(row["protocol_id"])
        if bad_protocols:
            issues.append(
                {
                    "code": "authored_protocol_digest",
                    "label": "Authored protocols whose stored content does not match the digest",
                    "count": len(bad_protocols),
                    "sample_ids": bad_protocols[:10],
                }
            )
        registrations = await self.store.list_apit_registrations()
        bad_registrations: list[str] = []
        for registration in registrations:
            if registration["protocol_version"] != apit.PROTOCOL_VERSION:
                continue
            if apit.protocol_digest() != registration["protocol_digest"]:
                bad_registrations.append(registration["experiment_id"])
        if bad_registrations:
            issues.append(
                {
                    "code": "registration_protocol_digest",
                    "label": "APIT registrations bound to a different current protocol digest",
                    "count": len(bad_registrations),
                    "sample_ids": bad_registrations[:10],
                }
            )
        return {
            **report,
            "ok": report["ok"] and not issues,
            "checked_at": iso(utcnow()),
            "note": (
                "Read-only local integrity check. It reports orphaned rows, foreign-key "
                "violations, invalid phases, and content-digest mismatches. It never repairs or "
                "deletes data."
            ),
        }

    async def export_all_data(self) -> dict[str, Any]:
        session_ids = await self.store.list_all_session_ids()
        sessions = [await self.export_session(session_id) for session_id in session_ids]
        apit_export = await apit.ApitService(self.store).export()
        scenarios = await self.store.list_all_custom_scenarios()
        saved_worlds = await self.store.list_all_saved_worlds()
        world_revisions = await self.store.list_all_world_revisions()
        registered_protocols = await self.store.list_all_protocols()
        protocol_sessions = await self.store.list_all_protocol_sessions()
        protocol_reviews = await self.store.list_protocol_reviews()
        authored_protocols = await self.store.list_authored_preparation_protocols()
        preparation_authorizations = await self.store.list_preparation_authorizations()
        return _with_integrity(
            {
                "schema_version": "imagina-local-export-v1",
                "exported_at": iso(utcnow()),
                "claim_ceiling": OPERATING_CEILING,
                "storage": "local_sqlite",
                "scope": _LOCAL_EXPORT_SCOPE,
                "counts": await self.store.data_counts(),
                "sessions": sessions,
                "apit": apit_export,
                "custom_scenarios": scenarios,
                "saved_worlds": saved_worlds,
                "world_revisions": world_revisions,
                "registered_protocols": registered_protocols,
                "protocol_sessions": protocol_sessions,
                "protocol_reviews": protocol_reviews,
                "authored_protocols": authored_protocols,
                "preparation_authorizations": preparation_authorizations,
            }
        )

    async def export_all_data_to_path(self, path: str | Path) -> dict[str, Any]:
        """Write the local export as a stream-friendly file with bounded per-section memory.

        The JSON is semantically identical to ``export_all_data`` and carries the same integrity
        digest. Sessions are serialized one at a time so peak memory does not scale with the whole
        database; the canonical digest is computed incrementally over the same values.
        """
        target = Path(path)
        work = target.with_name(f"{target.name}.sections")
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        try:
            session_ids = await self.store.list_all_session_ids()
            exported_at = iso(utcnow())
            values: dict[str, Any] = {
                "schema_version": "imagina-local-export-v1",
                "exported_at": exported_at,
                "claim_ceiling": OPERATING_CEILING,
                "storage": "local_sqlite",
                "scope": _LOCAL_EXPORT_SCOPE,
                "counts": await self.store.data_counts(),
                "apit": await apit.ApitService(self.store).export(),
                "custom_scenarios": await self.store.list_all_custom_scenarios(),
                "saved_worlds": await self.store.list_all_saved_worlds(),
                "world_revisions": await self.store.list_all_world_revisions(),
                "registered_protocols": await self.store.list_all_protocols(),
                "protocol_sessions": await self.store.list_all_protocol_sessions(),
                "protocol_reviews": await self.store.list_protocol_reviews(),
                "authored_protocols": await self.store.list_authored_preparation_protocols(),
                "preparation_authorizations": await self.store.list_preparation_authorizations(),
            }
            keys = sorted([*values, "sessions"])
            hasher = hashlib.sha256()
            hasher.update(b"{")
            first = True
            for key in keys:
                if not first:
                    hasher.update(b",")
                first = False
                hasher.update(json.dumps(key).encode("utf-8"))
                hasher.update(b":")
                out_path = work / f"{key}.json"
                if key == "sessions":
                    with out_path.open("wb") as handle:
                        handle.write(b"[")
                        hasher.update(b"[")
                        for index, session_id in enumerate(session_ids):
                            item = await self.export_session(session_id)
                            raw = json.dumps(
                                item, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                            ).encode("utf-8")
                            canonical = json.dumps(
                                _canonical_value(item),
                                sort_keys=True,
                                separators=(",", ":"),
                                ensure_ascii=False,
                            ).encode("utf-8")
                            if index:
                                handle.write(b",")
                                hasher.update(b",")
                            handle.write(raw)
                            hasher.update(canonical)
                        handle.write(b"]")
                        hasher.update(b"]")
                else:
                    value = values[key]
                    raw = json.dumps(
                        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                    ).encode("utf-8")
                    out_path.write_bytes(raw)
                    hasher.update(
                        json.dumps(
                            _canonical_value(value),
                            sort_keys=True,
                            separators=(",", ":"),
                            ensure_ascii=False,
                        ).encode("utf-8")
                    )
            hasher.update(b"}")
            digest = hasher.hexdigest()
            integrity = {
                "algorithm": "sha256",
                "digest": digest,
                "scope": "every field except integrity; numbers normalized before hashing",
                "verification": "python scripts/verify_export.py <export.json>",
                "note": "A checksum for corruption detection, not a signature or trusted timestamp.",
            }
            with target.open("wb") as out:
                out.write(b"{")
                for index, key in enumerate(keys):
                    if index:
                        out.write(b",")
                    out.write(json.dumps(key).encode("utf-8"))
                    out.write(b":")
                    with (work / f"{key}.json").open("rb") as section:
                        shutil.copyfileobj(section, out, length=1024 * 1024)
                out.write(b',"integrity":')
                out.write(
                    json.dumps(
                        integrity, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                    ).encode("utf-8")
                )
                out.write(b"}")
            return {"path": str(target), "digest": digest, "session_count": len(session_ids)}
        finally:
            shutil.rmtree(work, ignore_errors=True)

    async def delete_user_data(self, user_id: str, confirmation: str) -> dict[str, Any]:
        if confirmation != "ERASE USER":
            raise PlatformInvalid("type ERASE USER exactly to erase one pseudonym")
        if not user_id.strip():
            raise PlatformInvalid("user_id is required")
        counts = await self.store.delete_user_data(user_id)
        return {
            "deleted": True,
            "user_id": user_id,
            "counts": counts,
            "scope": (
                "platform sessions and their events, observations, trials, and follow-ups; "
                "saved worlds; authored scenarios; registered N-of-1 designs and their session "
                "attachments; protocol reviews and preparation authorization decisions recorded "
                "under this pseudonym; saved-world revision history. "
                "APIT enrolments use a separate participant identifier and are not removed by this action."
            ),
        }

    async def delete_all_data(self, confirmation: str) -> dict[str, Any]:
        if confirmation != "DELETE LOCAL DATA":
            raise PlatformInvalid(
                "type DELETE LOCAL DATA exactly to erase all local platform records"
            )
        deleted = await self.store.delete_all_data()
        return {
            "deleted": True,
            "counts": deleted,
            "scope": (
                "all platform sessions, events, observations, trials, follow-ups, saved worlds "
                "and revisions, scenarios, registered N-of-1 designs and attachments, registered "
                "preparation protocols, authored preparation protocols, protocol reviews, "
                "preparation authorizations, and APIT records. Legacy ANIMUS Studio and research "
                "tables outside the platform schema are not included."
            ),
        }

    async def session_audit(self, session_id: str) -> dict[str, Any]:
        session = await self._require_session(session_id)
        events = await self.store.list_events(session_id)
        canonical = json.dumps(events, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        sequences = [event["seq"] for event in events]
        return {
            "session_id": session_id,
            "session_status": session["status"],
            "event_count": len(events),
            "first_seq": sequences[0] if sequences else None,
            "last_seq": sequences[-1] if sequences else None,
            "contiguous": sequences == list(range(1, len(events) + 1)),
            "digest_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            "digest_note": (
                "SHA-256 over the local event rows, ordered by sequence. "
                "A checksum, not a signature or a trusted timestamp."
            ),
            "events": events,
        }

    async def session_replay(self, session_id: str) -> dict[str, Any]:
        audit = await self.session_audit(session_id)
        steps: list[dict[str, Any]] = []
        unrecognized: list[str] = []
        for event in audit["events"]:
            summary = _summarize_replay_event(event["type"], event.get("payload") or {})
            if summary is None:
                unrecognized.append(event["type"])
                continue
            steps.append(
                {
                    "seq": event["seq"],
                    "at": event["created_at"],
                    "type": event["type"],
                    "phase": event["phase"],
                    "summary": summary,
                }
            )
        return {
            "session_id": session_id,
            "session_status": audit["session_status"],
            "event_count": audit["event_count"],
            "contiguous": audit["contiguous"],
            "digest_sha256": audit["digest_sha256"],
            "digest_note": audit["digest_note"],
            "steps": steps,
            "unrecognized_types": sorted(set(unrecognized)),
            "deterministic": True,
            "replay_note": (
                "Reconstructed from the append-only event log. This is a state timeline, "
                "not a recording of audiovisual output."
            ),
        }

    async def progress(self, user_id: str) -> dict[str, Any]:
        trials = await self.store.user_trials(user_id)
        adaptive_trials = [
            trial for trial in trials if trial.get("phase") in _OPEN_TRIAL_PHASES
        ]
        stats = adaptive.stats_from_trials(adaptive_trials)
        report = adaptive.progress_report(stats, OPERATING_CEILING)
        sessions = await self.store.list_sessions(user_id, 50)
        due = await self.store.due_followups(user_id)
        answered = [trial for trial in trials if trial.get("answered_at")]
        report.update(
            {
                "user_id": user_id,
                "sessions": sessions,
                "followups_due": due,
                "practice_plan": adaptive.practice_plan(adaptive_trials, sessions),
                "phase_contrast": phase_contrast.phase_contrast(trials),
                "retention": await self.store.completed_followups(user_id),
                "first_trial_at": answered[-1]["answered_at"] if answered else None,
                "last_trial_at": answered[0]["answered_at"] if answered else None,
                "interpretation": (
                    "Descriptive task performance only. Improvements on practised tasks are not "
                    "evidence of generalized imagery enhancement."
                ),
            }
        )
        return report


platform_service = PlatformService()
