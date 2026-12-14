import pytest

from app.schemas.calibration import CalibrationCompleteInput
from app.schemas.session import SessionCreate
from app.services import calibration_service, session_service
from app.storage.database import init_db


@pytest.fixture(autouse=True)
async def setup_db(tmp_path, monkeypatch):
    monkeypatch.setattr("app.storage.database.DB_PATH", str(tmp_path / "test.db"))
    await init_db()


async def test_good_calibration_profile_quality_range():
    session = await session_service.create_session(SessionCreate())
    profile = await calibration_service.complete_calibration(
        session.session_id,
        session.user_id,
        CalibrationCompleteInput(focus=7, relaxation=7, vividness=6, fatigue=2, duration_seconds=30),
    )
    assert 0 <= profile.calibration_quality_score <= 1
    assert profile.normalization_params


async def test_low_quality_calibration_warns():
    session = await session_service.create_session(SessionCreate())
    profile = await calibration_service.complete_calibration(
        session.session_id,
        session.user_id,
        CalibrationCompleteInput(focus=1, relaxation=9, vividness=5, fatigue=9, duration_seconds=5),
    )
    assert "baseline_too_short" in profile.warnings
    assert "high_baseline_fatigue" in profile.warnings


async def test_calibration_rejects_non_simulated_provider():
    session = await session_service.create_session(
        SessionCreate(task_id="corridor_simple", signal_provider_id="lsl.real")
    )
    with pytest.raises(Exception, match="only available for simulated.default"):
        await calibration_service.complete_calibration(
            session.session_id,
            session.user_id,
            CalibrationCompleteInput(focus=5, relaxation=5, vividness=5, fatigue=3),
        )


async def test_calibration_rejects_completed_session():
    session = await session_service.create_session(
        SessionCreate(task_id="corridor_simple", safety_disclaimer_acknowledged=True)
    )
    await session_service.store_baseline(
        session.session_id, {"focus": 6, "relaxation": 5, "vividness": 5, "fatigue": 3}
    )
    await session_service.start_session(session.session_id)
    await session_service.stop_session(session.session_id)

    with pytest.raises(Exception, match="Cannot calibrate session in status completed"):
        await calibration_service.complete_calibration(
            session.session_id,
            session.user_id,
            CalibrationCompleteInput(focus=5, relaxation=5, vividness=5, fatigue=3),
        )


async def test_calibration_rejects_mismatched_mode():
    session = await session_service.create_session(SessionCreate(task_id="corridor_simple"))
    with pytest.raises(Exception, match="does not match simulated.default"):
        await calibration_service.complete_calibration(
            session.session_id,
            session.user_id,
            CalibrationCompleteInput(mode="manual", focus=5, relaxation=5, vividness=5, fatigue=3),
        )
