"""IMAGINA unified cognitive engine (HYPERION + EIDOLON + HYPNOS).

Import-light by design: the API imports this package, and the package must not pull in heavy
scientific extras. Persistence lives in ``store``; pure scoring and policy logic live in
``tasks`` and ``adaptive`` so they can be tested without a database.
"""
from __future__ import annotations

from app.core.platform.contracts import (
    Authorization,
    EngineId,
    Observation,
    ObservationIn,
    SessionPhase,
    SessionStatus,
)

__all__ = [
    "Authorization",
    "EngineId",
    "Observation",
    "ObservationIn",
    "SessionPhase",
    "SessionStatus",
]
