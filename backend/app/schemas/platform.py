"""Request models for the unified IMAGINA platform API."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.platform.json_bounds import bounded_json_mapping


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class StageCompleteRequest(_Strict):
    stage_id: str = Field(min_length=2, max_length=60)
    decision: str | None = Field(default=None, max_length=80)
    note: str = Field(default="", max_length=500)
    elapsed_seconds: int | None = Field(default=None, ge=0, le=86400, strict=True)


class PreparationStepRequest(_Strict):
    step_index: int = Field(ge=0, le=50)
    comfort: int | None = Field(default=None, ge=0, le=10, strict=True)


class WorldPreviewRequest(_Strict):
    template_id: str = Field(min_length=2, max_length=60)
    seed: int = Field(default=20261125, ge=-(2**31), le=2**31 - 1, strict=True)
    time_of_day: str | None = Field(default=None, max_length=40)
    weather: str | None = Field(default=None, max_length=40)


class ApitWithdrawRequest(_Strict):
    confirmation: str = Field(min_length=1, max_length=100)


class BranchWorldRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    name: str = Field(min_length=1, max_length=80)
    time_of_day: str = Field(min_length=1, max_length=32)
    weather: str = Field(min_length=1, max_length=32)


class AuthoredWorldProp(_Strict):
    object_id: str | None = Field(default=None, pattern=r"^authored-\d{2}$")
    kind: Literal[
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
    ]
    label: str = Field(min_length=1, max_length=40)
    x: float = Field(default=0.0, ge=-8.0, le=8.0)
    y: float = Field(default=0.0, ge=-8.0, le=8.0)
    z: float = Field(default=0.0, ge=-8.0, le=8.0)
    rotation_deg: float = Field(default=0.0, ge=-180.0, le=180.0)
    scale: float = Field(default=1.0, ge=0.5, le=2.5)
    interaction: str = Field(default="", max_length=160)


class SaveWorldRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    name: str = Field(min_length=1, max_length=80)
    template_id: str = Field(min_length=2, max_length=60)
    seed: int = Field(default=20261125, ge=-(2**31), le=2**31 - 1)
    time_of_day: str = Field(default="evening", min_length=1, max_length=32)
    weather: str = Field(default="clear", min_length=1, max_length=32)
    authored_props: list[AuthoredWorldProp] = Field(default_factory=list, max_length=8)


class WorldBundleWorld(_Strict):
    name: str = Field(min_length=1, max_length=80)
    template_id: str = Field(min_length=2, max_length=60)
    seed: int = Field(ge=-(2**31), le=2**31 - 1, strict=True)
    time_of_day: str = Field(min_length=1, max_length=32)
    weather: str = Field(min_length=1, max_length=32)
    authored_props: list[AuthoredWorldProp] = Field(default_factory=list, max_length=8)


class WorldBundle(_Strict):
    schema_version: Literal["imagina-world-bundle-v1"]
    world: WorldBundleWorld
    exported_at: str | None = Field(default=None, max_length=40)
    revision: int | None = Field(default=None, ge=1, strict=True)
    content_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    updated_at: str | None = Field(default=None, max_length=40)
    provenance: dict[str, Any] | None = None

    @field_validator("provenance")
    @classmethod
    def _bounded_provenance(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if value is None else bounded_json_mapping(value, "provenance")


class ImportWorldRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    bundle: WorldBundle


class RenameWorldRequest(_Strict):
    name: str = Field(min_length=1, max_length=80)
    expected_updated_at: str | None = Field(default=None, max_length=40)


class RestoreWorldRevisionRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    revision: int = Field(ge=1, le=10_000, strict=True)
    expected_updated_at: str | None = Field(default=None, max_length=40)


class EditWorldAtmosphereRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    time_of_day: str = Field(min_length=1, max_length=32)
    weather: str = Field(min_length=1, max_length=32)
    expected_updated_at: str | None = Field(default=None, max_length=40)


class EditWorldPropsRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    authored_props: list[AuthoredWorldProp] = Field(default_factory=list, max_length=8)
    expected_updated_at: str | None = Field(default=None, max_length=40)


class ProtocolPreviewRequest(_Strict):
    consent: dict[str, Any]
    comfort_before: int = Field(default=6, ge=0, le=10, strict=True)


class ApitConsentIn(_Strict):
    voluntary_participation: bool
    local_data_processing: bool
    withdrawal_acknowledged: bool


class ApitEnrollRequest(_Strict):
    participant_id: str = Field(min_length=1, max_length=100)
    experiment_id: str = Field(default="apit-pilot-v1", min_length=1, max_length=100)
    expectation: int = Field(
        ge=1,
        le=7,
        strict=True,
        description="Pre-assignment expected improvement, 1 none to 7 a great deal.",
    )
    consent: ApitConsentIn


class ApitAssessmentRequest(_Strict):
    stage: str = Field(min_length=2, max_length=40)
    exercise_id: str = Field(min_length=2, max_length=60)
    score: float = Field(ge=0.0, le=1.0, strict=True)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0, strict=True)
    session_id: str | None = Field(default=None, max_length=80)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("metadata")
    @classmethod
    def _bounded_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        return bounded_json_mapping(value, "metadata")


class ApitTrialStartRequest(_Strict):
    stage: str = Field(min_length=2, max_length=40)
    session_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    )


class ApitTrialAnswerRequest(_Strict):
    response: dict[str, Any]
    confidence: float | None = Field(default=None, ge=0.0, le=1.0, strict=True)

    @field_validator("response")
    @classmethod
    def _bounded_response(cls, value: dict[str, Any]) -> dict[str, Any]:
        return bounded_json_mapping(value, "response")


class ApitAnalysisPlan(_Strict):
    primary_contrast: str = Field(min_length=2, max_length=120)
    primary_stage: str = Field(min_length=2, max_length=40)
    secondary_outcomes: list[str] = Field(min_length=1, max_length=5)
    missing_data: str = Field(min_length=2, max_length=1000)
    multiplicity: str = Field(min_length=2, max_length=1000)
    exclusions: str = Field(min_length=2, max_length=1000)
    planned_sample_per_arm: int | None = Field(default=None, ge=3, le=500, strict=True)
    interim_looks: list[Annotated[int, Field(strict=True)]] = Field(
        default_factory=list, max_length=5
    )

    @model_validator(mode="after")
    def _validate_interim_plan(self) -> "ApitAnalysisPlan":
        if self.interim_looks:
            if self.planned_sample_per_arm is None:
                raise ValueError("interim looks require a planned sample per arm")
            if self.interim_looks != sorted(set(self.interim_looks)):
                raise ValueError("interim looks must be strictly increasing")
            if any(
                look >= self.planned_sample_per_arm or look < 1
                for look in self.interim_looks
            ):
                raise ValueError("each interim look must be below the planned sample per arm")
        return self


class ApitRegistrationRequest(_Strict):
    protocol_version: str = Field(min_length=2, max_length=40)
    protocol_digest: str = Field(min_length=64, max_length=64)
    analysis_plan: ApitAnalysisPlan
    note: str = Field(default="", max_length=1000)


class DataDeleteRequest(_Strict):
    confirmation: str = Field(min_length=1, max_length=40)


class UserEraseRequest(_Strict):
    confirmation: str = Field(min_length=1, max_length=40)


class ProtocolRegisterRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    contrast: str = Field(min_length=2, max_length=60)
    primary_dimension: str = Field(min_length=2, max_length=60)
    sessions_per_arm: int = Field(ge=3, le=10, strict=True)
    retention_days: int = Field(ge=7, le=30, strict=True)
    seed: int = Field(default=20261126, ge=-(2**31), le=2**31 - 1, strict=True)


class ProtocolAttachRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    session_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")


class ProtocolReviewRequest(_Strict):
    reviewer_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    reviewer_role: Literal[
        "clinical_psychologist",
        "research_scientist",
        "safety_reviewer",
        "other_qualified_reviewer",
    ]
    decision: Literal["approved_with_scope", "rejected", "needs_changes"]
    protocol_version: str = Field(min_length=1, max_length=40)
    protocol_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    scope: str = Field(min_length=10, max_length=1000)
    conditions: str = Field(default="", max_length=1000)
    conflicts: str = Field(default="", max_length=1000)
    reviewed_at: str = Field(min_length=10, max_length=40)
    attestation: bool


class AuthoredPreparationStep(_Strict):
    title: str = Field(min_length=3, max_length=60)
    narration: str = Field(min_length=20, max_length=600)
    duration_seconds: int = Field(ge=10, le=120, strict=True)


class AuthoredPreparationProtocolRequest(_Strict):
    title: str = Field(min_length=3, max_length=80)
    purpose: str = Field(min_length=10, max_length=300)
    eligibility: str = Field(min_length=10, max_length=300)
    limitations: str = Field(min_length=20, max_length=400)
    content_class: Literal[
        "general_relaxation", "guided_imagery", "mental_rehearsal"
    ]
    steps: list[AuthoredPreparationStep] = Field(min_length=1, max_length=6)
    requires_expert_authorization: bool = False


class PreparationAuthorizationRequest(_Strict):
    authorized_by: str = Field(min_length=1, max_length=80)
    decision: Literal["authorized", "denied", "revoked"]
    scope: str = Field(min_length=3, max_length=300)
    rationale: str = Field(min_length=10, max_length=1000)
    attestation: bool


class SigningKeyRequest(_Strict):
    replace_existing: bool = False


class CustomScenarioStage(_Strict):
    title: str = Field(min_length=1, max_length=80)
    objective: str = Field(min_length=1, max_length=300)
    prompt: str = Field(min_length=1, max_length=300)
    decision_prompt: str = Field(default="", max_length=200)
    options: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        default_factory=list, max_length=2
    )
    reaction_one: str = Field(default="", max_length=160)
    reaction_two: str = Field(default="", max_length=160)


class CustomScenarioRequest(_Strict):
    user_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    title: str = Field(min_length=3, max_length=100)
    summary: str = Field(min_length=3, max_length=300)
    default_world: str = Field(min_length=2, max_length=60)
    character_name: str = Field(default="", max_length=40)
    stages: list[CustomScenarioStage] = Field(min_length=2, max_length=6)
