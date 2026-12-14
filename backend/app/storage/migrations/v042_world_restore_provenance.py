"""v042: persist the source revision and digest of a restored saved world.

A restore appends a new revision but keeps the current name, so the new revision digest cannot equal
the source digest. These columns record which revision and digest were restored, making the provenance
claim verifiable without changing stored content.
"""
from __future__ import annotations

VERSION = 42
DESCRIPTION = "Saved world restore provenance"


async def upgrade(db) -> None:
    cursor = await db.execute("PRAGMA table_info(platform_world_revisions)")
    columns = {row[1] for row in await cursor.fetchall()}
    if "restored_from_revision" not in columns:
        await db.execute(
            "ALTER TABLE platform_world_revisions ADD COLUMN restored_from_revision INTEGER"
        )
    if "restored_from_digest" not in columns:
        await db.execute(
            "ALTER TABLE platform_world_revisions ADD COLUMN restored_from_digest TEXT"
        )
    await db.commit()
