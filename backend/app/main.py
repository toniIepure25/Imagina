import asyncio
import math
import re
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.api.animus import router as animus_router
from app.api.animus_studio import router as animus_studio_router
from app.api.animus_studio_ws import router as animus_studio_ws_router
from app.api.calibration import router as calibration_router
from app.api.experiments import router as experiments_router
from app.api.exports import router as exports_router
from app.api.feedback import router as feedback_router
from app.api.health import router as health_router
from app.api.imagina.routes import router as imagina_router
from app.api.imagine import router as imagine_router
from app.api.multimodal import router as multimodal_router
from app.api.platform import router as platform_router
from app.api.platform import storage_error_handler
from app.api.replay import router as replay_router
from app.api.reports import router as reports_router
from app.api.research_protocol import router as research_protocol_router
from app.api.research_science import router as research_science_router
from app.api.routes_datasets import router as datasets_router
from app.api.routes_research import router as research_router
from app.api.sessions import router as sessions_router
from app.api.signals import router as signals_router
from app.api.state import router as state_router
from app.api.synthetic_runtime import router as synthetic_runtime_router
from app.api.tasks import router as tasks_router
from app.api.users import router as users_router
from app.core.body_limit import BodySizeLimitMiddleware
from app.core.config import settings
from app.core.errors import SessionNotFoundError
from app.core.platform.db_security import enforce_database_encryption_policy
from app.core.platform.errors import PlatformError
from app.services import replay_service, session_service
from app.services.signal_simulator import SCENARIOS
from app.storage.database import init_db
from app.websocket.manager import ws_manager
from app.websocket.session_stream import (
    is_session_loop_running,
    run_session_loop,
    set_self_report,
    stop_session_loop,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    enforce_database_encryption_policy()
    await init_db()
    from app.api.synthetic_runtime import recover_interrupted_runs
    await recover_interrupted_runs()
    from app.api.multimodal import mark_interrupted_on_startup
    mark_interrupted_on_startup()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Dream Corridor Scene Stabilizer — closed-loop mental imagery training research prototype. "
        "Estimates proxy metrics (PID/IQI) from simulated signals and self-report. "
        "Does not decode thoughts or dreams. All default signals are simulated."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Studio-Error-Code"],
)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[host.strip() for host in settings.allowed_hosts.split(",") if host.strip()],
)
app.add_middleware(BodySizeLimitMiddleware, max_bytes=2_000_000)


@app.middleware("http")
async def reject_unsafe_resource_paths(request, call_next):
    path = request.url.path
    unsafe = "\x00" in path or "\\" in path
    if not unsafe:
        for segment in path.split("/"):
            if segment in {".", ".."} or re.match(r"^[A-Za-z]:", segment):
                unsafe = True
                break
    if unsafe:
        return JSONResponse({"detail": "unsafe resource path"}, status_code=400)
    return await call_next(request)


@app.middleware("http")
async def local_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.middleware("http")
async def studio_response_headers(request, call_next):
    """Keep local scene responses out of browser caches and MIME-sniffing paths."""
    response = await call_next(request)
    if request.url.path.startswith("/animus/studio") or request.url.path.startswith("/animus/imagine"):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response

app.include_router(calibration_router)
app.include_router(datasets_router)
app.include_router(experiments_router)
app.include_router(exports_router)
app.include_router(health_router)
app.include_router(sessions_router)
app.include_router(signals_router)
app.include_router(tasks_router)
app.include_router(users_router)
app.include_router(imagina_router)
app.include_router(imagine_router)
app.include_router(state_router)
app.include_router(feedback_router)
app.include_router(replay_router)
app.include_router(reports_router)
app.include_router(research_router)
app.include_router(research_protocol_router)
app.include_router(synthetic_runtime_router)
app.include_router(research_science_router)
app.include_router(animus_router)
app.include_router(animus_studio_router)
app.include_router(animus_studio_ws_router)
app.include_router(multimodal_router)
app.include_router(platform_router)


app.add_exception_handler(sqlite3.Error, storage_error_handler)


def _finite_error_value(value):
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: _finite_error_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite_error_value(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": _finite_error_value(exc.errors())})


@app.exception_handler(PlatformError)
async def platform_error_handler(request: Request, exc: PlatformError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": {"code": exc.code, "message": exc.message}, "path": request.url.path},
    )


@app.websocket("/ws/sessions/{session_id}")
async def websocket_session(ws: WebSocket, session_id: str):
    allowed_origins = {
        origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()
    }
    origin = ws.headers.get("origin")
    if origin is not None and origin not in allowed_origins:
        await ws.close(code=1008)
        return
    await ws_manager.connect(session_id, ws)
    loop_task: asyncio.Task | None = None
    try:
        while True:
            data = await ws.receive_json()
            msg_type = data.get("type", "")

            if msg_type == "start_session":
                if is_session_loop_running(session_id):
                    await ws_manager.send(
                        session_id,
                        "session_error",
                        {"message": "Session loop is already running"},
                    )
                    continue
                if replay_service.is_replay_running(session_id):
                    await ws_manager.send(
                        session_id,
                        "session_error",
                        {"message": "Replay is already running"},
                    )
                    continue
                try:
                    session = await session_service.get_session(session_id)
                except SessionNotFoundError:
                    await ws_manager.send(
                        session_id,
                        "session_error",
                        {"message": "Session not found"},
                    )
                    continue
                scenario = data.get("scenario") or session.scenario or "improving_user"
                if not isinstance(scenario, str) or scenario not in SCENARIOS:
                    await ws_manager.send(
                        session_id,
                        "session_error",
                        {"message": f"Unknown scenario: {scenario}"},
                    )
                    continue
                seed = data.get("seed", 42)
                if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2_147_483_647:
                    await ws_manager.send(
                        session_id,
                        "session_error",
                        {"message": "seed must be an integer between 0 and 2147483647"},
                    )
                    continue
                loop_task = asyncio.create_task(
                    run_session_loop(session_id, scenario, seed)
                )

            elif msg_type == "self_report":
                set_self_report(session_id, data.get("payload", {}))

            elif msg_type == "stop_session":
                stop_session_loop(session_id)

            elif msg_type == "start_replay":
                if is_session_loop_running(session_id) or replay_service.is_replay_running(session_id):
                    await ws_manager.send(
                        session_id,
                        "session_error",
                        {"message": "A session or replay is already running"},
                    )
                    continue
                speed = data.get("speed", 1.0)
                if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not 0.1 <= float(speed) <= 10:
                    await ws_manager.send(
                        session_id,
                        "session_error",
                        {"message": "speed must be a number between 0.1 and 10"},
                    )
                    continue
                loop_task = asyncio.create_task(
                    replay_service.replay_to_websocket(session_id, float(speed))
                )

            elif msg_type == "pause_replay":
                replay_service.pause_replay(session_id)

            elif msg_type == "resume_replay":
                replay_service.resume_replay(session_id)

            elif msg_type == "stop_replay":
                replay_service.stop_replay(session_id)

            else:
                await ws_manager.send(
                    session_id,
                    "session_error",
                    {"message": f"Unknown WebSocket message type: {msg_type}"},
                )

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if ws_manager.is_current(session_id, ws):
            stop_session_loop(session_id, reason="disconnect")
            replay_service.stop_replay(session_id)
        ws_manager.disconnect(session_id, ws)
        if loop_task and not loop_task.done():
            loop_task.cancel()
