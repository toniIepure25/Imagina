"""v028: registered N-of-1 design templates.

A registration stores a user-authored plan and its content digest. It is a design record, not
evidence: no sessions are attached, no outcome is computed, and no result is implied.
"""
from __future__ import annotations

VERSION = 28
DESCRIPTION = "Registered N-of-1 design templates"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_protocols (
        registration_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        contrast TEXT NOT NULL,
        primary_dimension TEXT NOT NULL,
        sessions_per_arm INTEGER NOT NULL,
        retention_days INTEGER NOT NULL,
        seed INTEGER NOT NULL,
        plan_json TEXT NOT NULL,
        content_digest TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_protocols_user
        ON platform_protocols(user_id, created_at)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
