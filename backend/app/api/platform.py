"""Unified IMAGINA platform API: HYPERION, EIDOLON, and HYPNOS in one session lifecycle."""
from __future__ import annotations

import logging
import shutil
import sqlite3
import tempfile
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask

from app.core.platform import eidolon
from app.core.platform.apit import ApitConsent, ApitService, protocol_public, simulate_recovery
from app.core.platform.contracts import (
    ConsentIn,
    ObservationIn,
    PhaseAdvance,
    ReflectionIn,
    SensorReplayIn,
    SessionCreate,
    TrainingAnswer,
)
from app.core.platform.errors import PlatformInvalid
from app.core.platform.service import platform_service
from app.schemas.platform import (
    ApitAssessmentRequest,
    ApitEnrollRequest,
    ApitRegistrationRequest,
    ApitTrialAnswerRequest,
    ApitTrialStartRequest,
    AuthoredPreparationProtocolRequest,
    BranchWorldRequest,
    CustomScenarioRequest,
    EditWorldAtmosphereRequest,
    EditWorldPropsRequest,
    ImportWorldRequest,
    PreparationAuthorizationRequest,
    PreparationStepRequest,
    ProtocolAttachRequest,
    ProtocolRegisterRequest,
    ProtocolReviewRequest,
    RenameWorldRequest,
    RestoreWorldRevisionRequest,
    SaveWorldRequest,
    SigningKeyRequest,
    StageCompleteRequest,
    WorldPreviewRequest,
)

router = APIRouter(prefix="/api/platform", tags=["platform"])

logger = logging.getLogger(__name__)

ResourceId = Annotated[
    str, Path(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")
]


async def storage_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.warning(
        "platform storage failure at %s (%s)", request.url.path, type(exc).__name__
    )
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "storage_unavailable",
                "message": "Local storage could not complete the request.",
            },
            "path": request.url.path,
        },
        headers={"Cache-Control": "no-store"},
    )


app_exception_handlers = {sqlite3.Error: storage_error_handler}


@router.get("/capabilities")
async def capabilities():
    return platform_service.capabilities()


@router.get("/preparation/protocols")
async def preparation_protocols():
    return await platform_service.preparation_protocols()


@router.post("/preparation/protocols", status_code=201)
async def create_authored_preparation_protocol(
    request: AuthoredPreparationProtocolRequest,
):
    return await platform_service.create_authored_preparation_protocol(request.model_dump())


@router.get("/preparation/history")
async def preparation_history(
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await platform_service.preparation_history(user_id, limit)


@router.get("/preparation/reviews")
async def preparation_reviews(protocol_id: str | None = Query(default=None, max_length=60)):
    reviews = await platform_service.store.list_protocol_reviews(protocol_id)
    return {
        "reviews": reviews,
        "authorization_note": (
            "Local attestations only. Recording a review never enables a protocol or changes its "
            "authorization state."
        ),
    }


@router.get("/preparation/protocols/{protocol_id}/authorization")
async def preparation_authorization(protocol_id: str):
    return await platform_service.preparation_authorization(protocol_id)


@router.post("/preparation/protocols/{protocol_id}/authorization", status_code=201)
async def decide_preparation_authorization(
    protocol_id: str, request: PreparationAuthorizationRequest
):
    return await platform_service.decide_preparation_authorization(
        protocol_id, request.model_dump()
    )

@router.post("/preparation/protocols/{protocol_id}/reviews")
async def record_preparation_review(protocol_id: str, request: ProtocolReviewRequest):
    return await platform_service.record_protocol_review(protocol_id, request.model_dump())


@router.get("/data/summary")
async def data_summary():
    return await platform_service.data_summary()


@router.get("/data/integrity")
async def data_integrity():
    return await platform_service.data_integrity()


@router.get("/data/export/trials.csv")
async def export_trials_csv(user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")):
    result = await platform_service.export_trials_csv(user_id)
    return Response(
        content=result["content"],
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{result["filename"]}"',
            "X-Row-Count": str(result["row_count"]),
            "Cache-Control": "no-store",
        },
    )


@router.get("/data/export")
async def data_export():
    directory = tempfile.mkdtemp(prefix="imagina-export-")
    target = FilePath(directory) / "imagina-local-export.json"
    try:
        await platform_service.export_all_data_to_path(target)
    except Exception:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return FileResponse(
        target,
        media_type="application/json",
        filename="imagina-local-export.json",
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(shutil.rmtree, directory, ignore_errors=True),
    )


@router.delete("/data")
async def delete_all_data(
    confirmation: str = Query(min_length=1, max_length=40)
):
    return await platform_service.delete_all_data(confirmation)


@router.delete("/data/users/{user_id}")
async def delete_user_data(
    user_id: str,
    confirmation: str = Query(min_length=1, max_length=40),
):
    return await platform_service.delete_user_data(user_id, confirmation)


@router.get("/catalog")
async def catalog():
    return platform_service.catalog()


@router.get("/scenarios")
async def scenarios(
    user_id: str | None = Query(
        default=None, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"
    )
):
    return await platform_service.list_scenarios(user_id)


@router.post("/scenarios/custom", status_code=201)
async def create_custom_scenario(request: CustomScenarioRequest, response: Response):
    created = await platform_service.create_custom_scenario(
        user_id=request.user_id,
        title=request.title,
        summary=request.summary,
        default_world=request.default_world,
        character_name=request.character_name,
        stages=[stage.model_dump() for stage in request.stages],
    )
    response.headers["Location"] = f"/api/platform/scenarios/custom/{created['scenario_id']}"
    return created


@router.get("/scenarios/custom/{scenario_id}")
async def get_custom_scenario(
    scenario_id: ResourceId,
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
):
    return await platform_service.get_custom_scenario(scenario_id, user_id)


@router.delete("/scenarios/custom/{scenario_id}", status_code=204)
async def delete_custom_scenario(
    scenario_id: ResourceId, user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
):
    await platform_service.delete_custom_scenario(scenario_id, user_id)
    return Response(status_code=204)


@router.get("/protocols")
async def list_protocols():
    return {"protocols": await platform_service.protocol_catalogue()}


@router.post("/protocols/{protocol_id}/preview")
async def preview_protocol(protocol_id: str, consent: ConsentIn, comfort_before: int = Query(6, ge=0, le=10)):
    return await platform_service.preview_protocol(protocol_id, consent, comfort_before)


@router.get("/worlds")
async def list_worlds():
    return {
        "templates": [
            {"template_id": key, "title": value["title"], "summary": value["summary"]}
            for key, value in eidolon.WORLD_TEMPLATES.items()
        ]
    }


@router.get("/worlds/library")
async def world_library(user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")):
    return await platform_service.world_library(user_id)


@router.get("/worlds/saved")
async def saved_worlds(user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")):
    return await platform_service.list_saved_worlds(user_id)


@router.post("/worlds/saved", status_code=201)
async def save_world(request: SaveWorldRequest, response: Response):
    saved = await platform_service.save_world(
        user_id=request.user_id,
        name=request.name,
        template_id=request.template_id,
        seed=request.seed,
        time_of_day=request.time_of_day,
        weather=request.weather,
        authored_props=[prop.model_dump() for prop in request.authored_props],
    )
    response.headers["Location"] = f"/api/platform/worlds/saved/{saved['world_id']}"
    return saved


@router.post("/worlds/import", status_code=201)
async def import_world(request: ImportWorldRequest, response: Response):
    saved = await platform_service.import_saved_world(
        request.user_id, request.bundle.model_dump()
    )
    response.headers["Location"] = f"/api/platform/worlds/saved/{saved['world_id']}"
    return saved


@router.get("/worlds/saved/{world_id}/export")
async def export_world(
    world_id: ResourceId, user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
):
    return await platform_service.export_saved_world(world_id, user_id)


@router.get("/worlds/saved/compare")
async def compare_world_revisions(
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
    from_world_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
    from_revision: int = Query(ge=1),
    to_world_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
    to_revision: int = Query(ge=1),
):
    return await platform_service.compare_world_revisions(
        user_id=user_id,
        from_world_id=from_world_id,
        from_revision=from_revision,
        to_world_id=to_world_id,
        to_revision=to_revision,
    )

@router.get("/worlds/saved/{world_id}/revisions")
async def world_revisions(
    world_id: ResourceId,
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
    limit: int = Query(default=50, ge=1, le=50),
):
    return await platform_service.world_revisions(world_id, user_id, limit=limit)


@router.post("/worlds/saved/{world_id}/restore")
async def restore_world_revision(
    world_id: ResourceId, request: RestoreWorldRevisionRequest
):
    return await platform_service.restore_world_revision(
        world_id,
        user_id=request.user_id,
        revision=request.revision,
        expected_updated_at=request.expected_updated_at,
    )


@router.post("/worlds/saved/{world_id}/branch", status_code=201)
async def branch_world(world_id: ResourceId, request: BranchWorldRequest, response: Response):
    created = await platform_service.branch_world(
        world_id,
        user_id=request.user_id,
        name=request.name,
        time_of_day=request.time_of_day,
        weather=request.weather,
    )
    response.headers["Location"] = f"/api/platform/worlds/saved/{created['world_id']}"
    return created


@router.get("/worlds/saved/{world_id}")
async def get_saved_world(
    world_id: ResourceId,
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
):
    return await platform_service.get_saved_world(world_id, user_id)


@router.post("/worlds/saved/{world_id}/atmosphere")
async def update_world_atmosphere(world_id: ResourceId, request: EditWorldAtmosphereRequest):
    return await platform_service.update_world_atmosphere(
        world_id,
        user_id=request.user_id,
        time_of_day=request.time_of_day,
        weather=request.weather,
        expected_updated_at=request.expected_updated_at,
    )


@router.post("/worlds/saved/{world_id}/props")
async def update_world_props(world_id: ResourceId, request: EditWorldPropsRequest):
    return await platform_service.update_world_props(
        world_id,
        user_id=request.user_id,
        authored_props=[prop.model_dump() for prop in request.authored_props],
        expected_updated_at=request.expected_updated_at,
    )


@router.patch("/worlds/saved/{world_id}")
async def rename_world(
    world_id: ResourceId,
    request: RenameWorldRequest,
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
):
    return await platform_service.rename_world(
        world_id,
        user_id,
        request.name,
        expected_updated_at=request.expected_updated_at,
    )


@router.delete("/worlds/saved/{world_id}", status_code=204)
async def delete_world(
    world_id: ResourceId,
    user_id: str = Query(
        min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"
    ),
):
    await platform_service.delete_world(world_id, user_id)
    return Response(status_code=204)


@router.post("/worlds/preview")
async def preview_world(request: WorldPreviewRequest):
    params = {
        key: value
        for key, value in {"time_of_day": request.time_of_day, "weather": request.weather}.items()
        if value
    }
    try:
        return eidolon.generate_world(request.template_id, request.seed, params)
    except ValueError as exc:
        raise PlatformInvalid(str(exc)) from exc


@router.post("/sessions", status_code=201)
async def create_session(request: SessionCreate, response: Response):
    created = await platform_service.create_session(request)
    response.headers["Location"] = (
        f"/api/platform/sessions/{created['session']['session_id']}"
    )
    return created


@router.get("/sessions")
async def list_sessions(
    user_id: str = Query(
        min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"
    ),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10_000),
):
    return await platform_service.list_sessions(user_id, limit, offset)


@router.get("/sessions/{session_id}")
async def get_session(session_id: ResourceId):
    return await platform_service.snapshot(session_id)


@router.get("/sessions/{session_id}/replay")
async def session_replay(session_id: ResourceId):
    return await platform_service.session_replay(session_id)


@router.get("/sessions/{session_id}/audit")
async def session_audit(session_id: ResourceId):
    return await platform_service.session_audit(session_id)


@router.get("/sessions/{session_id}/export/signed")
async def export_signed_session(session_id: ResourceId):
    result = await platform_service.export_signed_session(session_id)
    return JSONResponse(
        content=result,
        headers={
            "Content-Disposition": f'attachment; filename="imagina-session-{session_id}-signed.json"',
            "Cache-Control": "no-store",
        },
    )

@router.get("/sessions/{session_id}/export/phases.csv")
async def export_session_phases_csv(session_id: ResourceId):
    result = await platform_service.export_session_phases_csv(session_id)
    return Response(
        content=result["content"],
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{result["filename"]}"',
            "X-Row-Count": str(result["row_count"]),
            "X-Export-Note": result["note"],
            "Cache-Control": "no-store",
        },
    )


@router.get("/sessions/{session_id}/export")
async def export_session(session_id: ResourceId, response: Response):
    bundle = await platform_service.export_session(session_id)
    response.headers["Content-Disposition"] = (
        f'attachment; filename="imagina-session-{session_id}.json"'
    )
    return bundle


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(session_id: ResourceId):
    await platform_service.delete_session(session_id)
    return Response(status_code=204)


@router.post("/sessions/{session_id}/advance")
async def advance(session_id: ResourceId, request: PhaseAdvance = PhaseAdvance()):
    return await platform_service.advance(session_id, request)


@router.post("/sessions/{session_id}/pause")
async def pause(session_id: ResourceId):
    return await platform_service.set_status(session_id, "pause")


@router.post("/sessions/{session_id}/resume")
async def resume(session_id: ResourceId):
    return await platform_service.set_status(session_id, "resume")


@router.post("/sessions/{session_id}/cancel")
async def cancel(session_id: ResourceId):
    return await platform_service.set_status(session_id, "cancel")


@router.post("/sessions/{session_id}/trials/next")
async def next_trial(session_id: ResourceId):
    return await platform_service.next_trial(session_id)


@router.post("/sessions/{session_id}/trials/answer")
async def answer_trial(session_id: ResourceId, request: TrainingAnswer):
    return await platform_service.answer_trial(session_id, request)


@router.post("/sessions/{session_id}/reflection")
async def record_reflection(session_id: ResourceId, request: ReflectionIn):
    return await platform_service.record_reflection(session_id, request)


@router.post("/sessions/{session_id}/observations")
async def record_observation(session_id: ResourceId, request: ObservationIn):
    return await platform_service.record_observation(session_id, request)


@router.get("/sessions/{session_id}/observations")
async def list_observations(session_id: ResourceId):
    return await platform_service.observations(session_id)


@router.post("/sessions/{session_id}/observations/replay")
async def record_sensor_replay(session_id: ResourceId, request: SensorReplayIn):
    return await platform_service.record_sensor_replay(session_id, request)


@router.post("/sessions/{session_id}/experience/stages")
async def complete_stage(session_id: ResourceId, request: StageCompleteRequest):
    return await platform_service.record_experience_stage(
        session_id,
        request.stage_id,
        request.decision,
        request.note,
        request.elapsed_seconds,
    )


@router.post("/sessions/{session_id}/preparation/steps")
async def complete_step(session_id: ResourceId, request: PreparationStepRequest):
    return await platform_service.record_preparation_step(
        session_id, request.step_index, request.comfort
    )


@router.get("/sessions/{session_id}/followups/{followup_id}/task")
async def retention_task(
    session_id: ResourceId, followup_id: ResourceId, form: int = Query(default=1, ge=1, le=2)
):
    return await platform_service.retention_task(session_id, followup_id, form=form)


@router.post("/sessions/{session_id}/followups/{followup_id}/answer")
async def answer_retention(session_id: ResourceId, followup_id: ResourceId, request: TrainingAnswer):
    return await platform_service.answer_retention(session_id, followup_id, request)


@router.post("/sessions/{session_id}/followups/{followup_id}/complete")
async def complete_followup(session_id: ResourceId, followup_id: ResourceId, request: ReflectionIn):
    return await platform_service.complete_followup(session_id, followup_id, reflection=request)


@router.get("/progress/{user_id}")
async def progress(
    user_id: str = Path(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
):
    return await platform_service.progress(user_id)


# --------------------------------------------------------------------------- APIT research
def _apit() -> ApitService:
    return ApitService(platform_service.store)


@router.get("/research/protocols/templates")
async def protocol_templates():
    return platform_service.protocol_templates()


@router.get("/research/protocols")
async def list_registered_protocols(user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")):
    return await platform_service.list_protocols(user_id)


@router.post("/research/protocols", status_code=201)
async def register_protocol(body: ProtocolRegisterRequest):
    return await platform_service.register_protocol(
        user_id=body.user_id,
        contrast=body.contrast,
        primary_dimension=body.primary_dimension,
        sessions_per_arm=body.sessions_per_arm,
        retention_days=body.retention_days,
        seed=body.seed,
    )


@router.post("/research/protocols/{registration_id}/sessions", status_code=201)
async def attach_protocol_session(registration_id: str, body: ProtocolAttachRequest):
    return await platform_service.attach_protocol_session(
        registration_id, body.user_id, body.session_id
    )


@router.delete("/research/protocols/{registration_id}/sessions/latest")
async def detach_protocol_session(
    registration_id: str,
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
):
    return await platform_service.detach_protocol_session(registration_id, user_id)


@router.get("/research/protocols/{registration_id}/analysis")
async def protocol_analysis(
    registration_id: str,
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
):
    return await platform_service.protocol_analysis(registration_id, user_id)


@router.delete("/research/protocols/{registration_id}")
async def withdraw_protocol(
    registration_id: str,
    user_id: str = Query(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$"),
):
    return await platform_service.withdraw_protocol(registration_id, user_id)


@router.get("/apit/protocol")
async def apit_protocol():
    return protocol_public()


@router.get("/apit/registrations")
async def apit_registrations():
    return await _apit().registrations()


@router.post("/apit/registrations", status_code=201)
async def apit_register_analysis(request: ApitRegistrationRequest):
    return await _apit().register_analysis(
        request.analysis_plan.model_dump(),
        request.note,
        request.protocol_version,
        request.protocol_digest,
    )


@router.post("/apit/enroll")
async def apit_enroll(request: ApitEnrollRequest):
    consent = ApitConsent(**request.consent.model_dump())
    return await _apit().enroll(
        request.participant_id,
        consent,
        request.experiment_id,
        request.expectation,
    )


@router.post("/apit/participants/{participant_id}/trials")
async def apit_start_trial(participant_id: ResourceId, request: ApitTrialStartRequest):
    return await _apit().start_trial(participant_id, request.stage, request.session_id)


@router.post("/apit/participants/{participant_id}/trials/{trial_id}/answer")
async def apit_answer_trial(
    participant_id: ResourceId, trial_id: ResourceId, request: ApitTrialAnswerRequest
):
    return await _apit().answer_trial(
        participant_id, trial_id, request.response, request.confidence
    )


@router.post("/apit/participants/{participant_id}/stages/{stage}/complete")
async def apit_complete_stage(participant_id: ResourceId, stage: str):
    return await _apit().complete_stage(participant_id, stage)


@router.post("/apit/participants/{participant_id}/assessments")
async def apit_assessment(participant_id: ResourceId, request: ApitAssessmentRequest):
    return await _apit().record_assessment(
        participant_id,
        stage=request.stage,
        exercise_id=request.exercise_id,
        score=request.score,
        confidence=request.confidence,
        session_id=request.session_id,
        metadata=request.metadata,
    )


@router.delete("/apit/participants/{participant_id}")
async def apit_withdraw(
    participant_id: ResourceId,
    confirmation: str = Query(min_length=1, max_length=100),
):
    return await _apit().withdraw(participant_id, confirmation)


@router.get("/apit/participants/{participant_id}")
async def apit_participant(participant_id: ResourceId):
    return await _apit().participant_summary(participant_id)


@router.get("/apit/analysis")
async def apit_analysis(
    protocol_version: str | None = Query(default=None, max_length=40),
):
    return await _apit().analysis(protocol_version)


@router.get("/apit/model-recovery")
async def apit_model_recovery(
    effect: float = Query(default=0.0, ge=0.0, le=1.0),
    n_per_arm: int = Query(default=8, ge=3, le=30),
    replicates: int = Query(default=50, ge=10, le=200),
    seed: int = Query(default=20261127, ge=0, le=2_147_483_647),
):
    return simulate_recovery(effect, n_per_arm, replicates, seed)


@router.get("/signing/key")
async def signing_key():
    return platform_service.signing_key_info()


@router.post("/signing/key")
async def create_signing_key(request: SigningKeyRequest, response: Response):
    result = platform_service.create_signing_key(request.replace_existing)
    response.status_code = 201 if result.get("created") else 200
    return result


@router.get("/apit/export/manifest/signed")
async def apit_export_signed_manifest(
    experiment_id: str | None = Query(default=None, max_length=100),
):
    return await platform_service.sign_apit_manifest(experiment_id)


@router.get("/apit/export/manifest")
async def apit_export_manifest(experiment_id: str | None = Query(default=None, max_length=100)):
    return await _apit().export_manifest(experiment_id)


@router.get("/apit/export/trials.csv")
async def apit_export_trials_csv(
    experiment_id: str | None = Query(default=None, max_length=100),
):
    result = await _apit().export_trials_csv(experiment_id)
    return Response(
        content=result["content"],
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{result["filename"]}"',
            "X-Row-Count": str(result["row_count"]),
            "X-Export-Note": result["note"],
            "Cache-Control": "no-store",
        },
    )


@router.get("/apit/export")
async def apit_export(experiment_id: str | None = Query(default=None, max_length=100)):
    return await _apit().export(experiment_id)
