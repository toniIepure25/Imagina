"""v031: immutable local APIT pre-analysis registrations.

A registration binds a structured analysis plan to the exact protocol content digest before data
collection. It is a local audit record, not external preregistration and not an ethics approval.
"""
from __future__ import annotations

VERSION = 31
DESCRIPTION = "APIT pre-analysis registrations"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_apit_registrations (
        registration_id TEXT PRIMARY KEY,
        experiment_id TEXT NOT NULL,
        protocol_version TEXT NOT NULL,
        protocol_digest TEXT NOT NULL,
        plan_version TEXT NOT NULL,
        plan_json TEXT NOT NULL,
        plan_digest TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )""",
    """CREATE UNIQUE INDEX IF NOT EXISTS idx_platform_apit_registrations_experiment
        ON platform_apit_registrations(experiment_id, protocol_version)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
