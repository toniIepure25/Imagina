"""v027: variant lineage for saved EIDOLON worlds.

A branch stores the world it was derived from. The parent remains an independent, unmodified
record; deleting it does not delete or rewrite the variant.
"""
from __future__ import annotations

VERSION = 27
DESCRIPTION = "Saved world variant lineage"

STATEMENTS = [
    "ALTER TABLE platform_worlds ADD COLUMN parent_world_id TEXT",
    """CREATE INDEX IF NOT EXISTS idx_platform_worlds_parent
        ON platform_worlds(parent_world_id)""",
]


async def upgrade(db) -> None:
    cursor = await db.execute("PRAGMA table_info(platform_worlds)")
    columns = {row[1] for row in await cursor.fetchall()}
    if "parent_world_id" not in columns:
        await db.execute("ALTER TABLE platform_worlds ADD COLUMN parent_world_id TEXT")
    await db.execute(
        """CREATE INDEX IF NOT EXISTS idx_platform_worlds_parent
           ON platform_worlds(parent_world_id)"""
    )
    await db.commit()
