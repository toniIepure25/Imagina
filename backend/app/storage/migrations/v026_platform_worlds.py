"""v026: saved EIDOLON world specifications.

Additive local table for worlds a user explicitly saves and names. These are procedural scene
specifications, not generated imagery, and they never become scientific evidence.
"""
from __future__ import annotations

VERSION = 26
DESCRIPTION = "Saved EIDOLON world specifications"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_worlds (
        world_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        template_id TEXT NOT NULL,
        seed INTEGER NOT NULL,
        time_of_day TEXT NOT NULL,
        weather TEXT NOT NULL,
        world_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_worlds_user
        ON platform_worlds(user_id, updated_at)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
