"""v034: append-only revision history for saved EIDOLON worlds.

Each saved world starts at revision 1. Atmosphere, prop, and name edits append a revision and
restores append a new revision instead of rewriting history. A revision is a deterministic world
recipe plus its metadata, never generated imagery or scientific evidence.
"""
from __future__ import annotations

VERSION = 34
DESCRIPTION = "Saved world revision history"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_world_revisions (
        revision_id TEXT PRIMARY KEY,
        world_id TEXT NOT NULL,
        revision INTEGER NOT NULL,
        name TEXT NOT NULL,
        time_of_day TEXT NOT NULL,
        weather TEXT NOT NULL,
        world_json TEXT NOT NULL,
        source TEXT NOT NULL,
        content_digest TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(world_id, revision)
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_world_revisions_world
        ON platform_world_revisions(world_id, revision DESC)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
