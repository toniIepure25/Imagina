"""Typed contracts for the unified IMAGINA platform.

The platform is deliberately narrower than the marketing vision: it orchestrates behavioural
practice, procedural worlds, and non-clinical guided preparation. Every observation carries its
source, modality, quality, and authorization label so that a downstream surface cannot silently
promote a simulation or a self-report into scientific evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.platform.json_bounds import bounded_json_mapping


class SessionPhase(str, Enum):
    INTAKE = "intake"
    BASELINE = "baseline"
    PREPARATION = "preparation"
    EXPERIENCE = "experience"
    TRAINING = "training"
    REFLECTION = "reflection"
    FOLLOWUP = "followup"
    COMPLETE = "complete"


PHASE_ORDER: tuple[SessionPhase, ...] = (
    SessionPhase.INTAKE,
    SessionPhase.BASELINE,
    SessionPhase.PREPARATION,
    SessionPhase.EXPERIENCE,
    SessionPhase.TRAINING,
    SessionPhase.REFLECTION,
    SessionPhase.FOLLOWUP,
    SessionPhase.COMPLETE,
)


class SessionStatus(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class EngineId(str, Enum):
    HYPERION = "hyperion"
    EIDOLON = "eidolon"
    HYPNOS = "hypnos"
    CORE = "core"


class ObservationKind(str, Enum):
    SELF_REPORT = "self_report"
    TASK_RESPONSE = "task_response"
    CONFIDENCE = "confidence"
    REACTION_TIME = "reaction_time"
    SCENE_GRAPH = "scene_graph"
    SESSION_CONTEXT = "session_context"
    EYE_TRACKING = "eye_tracking"
    PHYSIOLOGY = "physiology"
    NEURAL = "neural"


class ObservationModality(str, Enum):
    BEHAVIOURAL = "behavioural"
    SUBJECTIVE = "subjective"
    VISUAL = "visual"
    AUDITORY = "auditory"
    SOMATIC = "somatic"
    OCULOMOTOR = "oculomotor"
    CARDIAC = "cardiac"
    RESPIRATORY = "respiratory"
    ELECTROPHYSIOLOGY = "electrophysiology"
    HAEMODYNAMIC = "haemodynamic"


class Authorization(str, Enum):
    """What an observation is allowed to support.

    ``UNAUTHORIZED`` data remains storable for local inspection but cannot feed a progress
    estimate. ``RESEARCH_LOCAL`` is raw research data that has no claim authorization yet.
    ``SIMULATED`` is synthetic and must never be described as a participant measurement.
    """

    SIMULATED = "simulated"
    SELF_REPORT = "self_report"
    BEHAVIOURAL = "behavioural"
    RESEARCH_LOCAL = "research_local"
    UNAUTHORIZED = "unauthorized"


AUTHORIZED_PROGRESS: frozenset[Authorization] = frozenset(
    {Authorization.SELF_REPORT, Authorization.BEHAVIOURAL}
)

SENSITIVE_MODALITIES: frozenset[ObservationModality] = frozenset(
    {
        ObservationModality.OCULOMOTOR,
        ObservationModality.CARDIAC,
        ObservationModality.RESPIRATORY,
        ObservationModality.ELECTROPHYSIOLOGY,
        ObservationModality.HAEMODYNAMIC,
    }
)


class PlatformModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ObservationIn(PlatformModel):
    kind: ObservationKind
    modality: ObservationModality
    value: dict[str, Any] = Field(min_length=1, max_length=64)
    source: str = Field(min_length=2, max_length=80)
    quality: float = Field(default=1.0, ge=0.0, le=1.0)
    uncertainty: float | None = Field(default=None, ge=0.0, le=1.0)
    authorization: Authorization
    provenance: dict[str, Any] = Field(default_factory=dict)
    recorded_at: datetime | None = None

    @field_validator("value", "provenance")
    @classmethod
    def _bounded_payload(cls, value: dict[str, Any], info) -> dict[str, Any]:
        return bounded_json_mapping(value, info.field_name)


class SensorReplayWindow(PlatformModel):
    start_s: float = Field(ge=0.0, le=86400.0)
    end_s: float = Field(gt=0.0, le=86400.0)
    quality: float = Field(default=1.0, ge=0.0, le=1.0)
    features: dict[str, float] = Field(min_length=1, max_length=16)


class SensorReplayIn(PlatformModel):
    schema_version: Literal["imagina-sensor-replay-v1"]
    modality: ObservationModality
    source: str = Field(min_length=2, max_length=80)
    authorization: Authorization
    sample_rate_hz: float = Field(ge=1.0, le=10000.0)
    units: str = Field(min_length=1, max_length=24)
    uncertainty: float | None = Field(default=None, ge=0.0, le=1.0)
    provenance: dict[str, Any] = Field(default_factory=dict)
    windows: list[SensorReplayWindow] = Field(min_length=1, max_length=300)

    @field_validator("provenance")
    @classmethod
    def _bounded_provenance(cls, value: dict[str, Any]) -> dict[str, Any]:
        return bounded_json_mapping(value, "provenance")

    @model_validator(mode="after")
    def windows_are_ordered(self) -> "SensorReplayIn":
        previous_end = -1.0
        for index, window in enumerate(self.windows):
            if window.end_s <= window.start_s:
                raise ValueError(f"window {index} must end after it starts")
            if window.start_s < previous_end:
                raise ValueError(f"window {index} overlaps or precedes the previous window")
            previous_end = window.end_s
        return self


class Observation(ObservationIn):
    observation_id: str
    session_id: str
    phase: SessionPhase
    recorded_at: datetime


class ObservationView(PlatformModel):
    observation_id: str
    session_id: str
    phase: SessionPhase
    kind: ObservationKind
    modality: ObservationModality
    source: str
    quality: float
    uncertainty: float | None
    authorization: Authorization
    value: dict[str, Any]
    provenance: dict[str, Any]
    recorded_at: datetime


class ReflectionIn(PlatformModel):
    vividness: int = Field(ge=0, le=10)
    control: int = Field(ge=0, le=10)
    comfort: int = Field(ge=0, le=10)
    agency: int = Field(ge=0, le=10)
    note: str = Field(default="", max_length=2000)


class ConsentIn(PlatformModel):
    local_processing: bool
    non_clinical_acknowledgement: bool
    stop_control_acknowledgement: bool
    optional_sensors: bool = False


class SessionCreate(PlatformModel):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    workflow_id: str = Field(min_length=2, max_length=64)
    goal: str = Field(min_length=3, max_length=300)
    consent: ConsentIn
    experience: dict[str, Any] = Field(default_factory=dict)
    goal_dimensions: list[str] = Field(default_factory=list, max_length=5)
    difficulty_cap: float | None = Field(default=None, ge=0.2, le=1.0)
    seed: int = Field(default=20261125, ge=-(2**31), le=2**31 - 1, strict=True)

    @field_validator("experience")
    @classmethod
    def _bounded_experience(cls, value: dict[str, Any]) -> dict[str, Any]:
        return bounded_json_mapping(value, "experience")


class PhaseAdvance(PlatformModel):
    notes: str = Field(default="", max_length=1000)
    payload: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = Field(default=None, min_length=8, max_length=80)
    from_phase: str | None = Field(default=None, min_length=1, max_length=40)

    @field_validator("payload")
    @classmethod
    def _bounded_payload(cls, value: dict[str, Any]) -> dict[str, Any]:
        return bounded_json_mapping(value, "payload")


class TrainingAnswer(PlatformModel):
    trial_id: str = Field(min_length=6, max_length=80)
    answer: dict[str, Any]
    confidence: int = Field(ge=0, le=10, strict=True)
    latency_ms: int = Field(default=0, ge=0, le=600000, strict=True)

    @field_validator("answer")
    @classmethod
    def _bounded_answer(cls, value: dict[str, Any]) -> dict[str, Any]:
        return bounded_json_mapping(value, "answer")


class FollowupComplete(PlatformModel):
    vividness: int = Field(ge=0, le=10)
    control: int = Field(ge=0, le=10)
    comfort: int = Field(ge=0, le=10)
    agency: int = Field(ge=0, le=10)
    note: str = Field(default="", max_length=2000)


@dataclass(frozen=True)
class WorkflowPhase:
    phase: SessionPhase
    engine: EngineId
    title: str
    instructions: str
    config: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Workflow:
    workflow_id: str
    title: str
    summary: str
    phases: tuple[WorkflowPhase, ...]
    goal_dimensions: tuple[str, ...]
    flagship: bool = False
    followup_hours: int = 48


@dataclass(frozen=True)
class ExerciseFamily:
    exercise_id: str
    dimension: str
    title: str
    instructions: str
    difficulty_min: float = 0.0
    difficulty_max: float = 1.0


@dataclass
class PolicyDecision:
    exercise_id: str
    dimension: str
    difficulty: float
    rationale: str
    evidence_count: int
    uncertainty: float
    coverage: dict[str, int] = field(default_factory=dict)
    binary_coverage: dict[str, int] = field(default_factory=dict)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


WorkflowT = Literal["imagination_training", "public_speaking_rehearsal", "guided_preparation", "world_exploration"]
