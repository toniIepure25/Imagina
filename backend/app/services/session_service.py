import logging
import uuid

from app.core.errors import SessionNotFoundError, SessionStateError
from app.core.time import utcnow
from app.schemas.session import Session, SessionCreate
from app.services.signal_simulator import SCENARIOS
from app.storage import event_store, repository


async def create_session(data: SessionCreate) -> Session:
    if data.scenario is not None and data.scenario not in SCENARIOS:
        raise SessionStateError(f"Unknown scenario: {data.scenario}")
    session = Session(
        session_id=str(uuid.uuid4()),
        user_id=data.user_id or str(uuid.uuid4()),
        display_name=data.display_name,
        mode=data.mode,
        status="created",
        task_id=data.task_id,
        signal_provider_id=data.signal_provider_id,
        scenario=data.scenario,
        experiment_run_id=data.experiment_run_id,
        created_at=utcnow(),
        safety_disclaimer_acknowledged=data.safety_disclaimer_acknowledged,
    )
    await repository.create_session(session)
    await event_store.append_event(
        session.session_id, "session_created", session.model_dump(mode="json")
    )
    return session


async def get_session(session_id: str) -> Session:
    session = await repository.get_session(session_id)
    if not session:
        raise SessionNotFoundError(session_id)
    return session


async def start_session(session_id: str) -> Session:
    session = await get_session(session_id)
    if session.status not in ("created", "calibrating"):
        raise SessionStateError(f"Cannot start session in status {session.status}")
    if not session.safety_disclaimer_acknowledged:
        raise SessionStateError("Safety disclaimer must be acknowledged before starting session")
    if not await get_baseline(session_id):
        raise SessionStateError("Baseline is required before starting session")
    from app.signals import get_provider
    provider_id = session.signal_provider_id or "simulated.default"
    provider = get_provider(provider_id)
    if provider is None:
        raise SessionStateError(f"Signal provider {provider_id} is not registered.")
    meta = provider.metadata()
    if meta.get("window_collection_implemented") is False:
        raise SessionStateError(
            f"Provider {provider_id} does not support window collection."
        )
    if meta.get("session_start_allowed") is False:
        raise SessionStateError(
            meta.get("disabled_reason", f"Provider {provider_id} cannot run live sessions.")
        )
    health = provider.health()
    if health.get("session_start_allowed") is False:
        raise SessionStateError(
            health.get("disabled_reason", f"Provider {provider_id} is not currently available.")
        )
    now = utcnow()
    updated = await repository.update_session_status(
        session_id, "running", started_at=now, expected_status=("created", "calibrating")
    )
    if not updated:
        raise SessionStateError("Session start conflicted with a concurrent transition")
    await event_store.append_event(session_id, "session_started", {"started_at": now.isoformat()})
    session.status = "running"
    session.started_at = now
    return session


async def stop_session(session_id: str) -> Session:
    return await complete_session(session_id)


async def complete_session(session_id: str, reason: str = "user_stop") -> Session:
    session = await get_session(session_id)
    if session.status not in ("running", "paused", "calibrating"):
        raise SessionStateError(f"Cannot stop session in status {session.status}")
    now = utcnow()
    updated = await repository.update_session_status(
        session_id, "completed", ended_at=now,
        expected_status=("running", "paused", "calibrating"),
    )
    if not updated:
        raise SessionStateError("Session stop conflicted with a concurrent transition")
    await event_store.append_event(session_id, "session_stopped", {"ended_at": now.isoformat(), "reason": reason})
    session.status = "completed"
    session.ended_at = now
    try:
        from app.services.personalization_service import update_profile_after_summary
        from app.services.report_service import generate_summary

        summary = await generate_summary(session_id)
        await update_profile_after_summary(session.user_id, summary)
        if session.experiment_run_id:
            from app.services.experiment_service import attach_session

            await attach_session(session.experiment_run_id, session_id, completed=True)
    except Exception:
        logging.getLogger(__name__).warning(
            "Profile/experiment update failed for session %s", session_id, exc_info=True
        )
        pass
    return session


async def store_baseline(session_id: str, baseline: dict) -> None:
    session = await get_session(session_id)
    if session.status not in ("created", "calibrating"):
        raise SessionStateError(f"Cannot set baseline in status {session.status}")
    await repository.set_baseline(session_id, baseline)
    updated = await repository.update_session_status(
        session_id, "calibrating", expected_status=("created", "calibrating")
    )
    if not updated:
        raise SessionStateError("Baseline write conflicted with a concurrent transition")
    await event_store.append_event(session_id, "baseline_set", baseline)


async def store_self_report(session_id: str, report: dict) -> None:
    session = await get_session(session_id)
    if session.status not in ("calibrating", "running", "paused"):
        raise SessionStateError(f"Cannot submit self-report in status {session.status}")
    await event_store.append_event(session_id, "self_report", report)


async def get_baseline(session_id: str) -> dict | None:
    return await repository.get_baseline(session_id)
