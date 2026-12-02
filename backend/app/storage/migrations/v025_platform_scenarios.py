"""v025: user-authored rehearsal scenarios.

Additive local table for scenarios a user writes. They are simulations, not predictions, and never
become scientific evidence. Built-in scenarios stay in code unchanged.
"""
from __future__ import annotations

VERSION = 25
DESCRIPTION = "User-authored EIDOLON rehearsal scenarios"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_custom_scenarios (
        scenario_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        summary TEXT NOT NULL,
        default_world TEXT NOT NULL,
        stages_json TEXT NOT NULL,
        characters_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_custom_scenarios_user
        ON platform_custom_scenarios(user_id, created_at)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
