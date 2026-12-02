"""v033: immutable, locally authored non-clinical preparation protocols.

Authored protocols are content-addressed and versioned by digest. They are stored as a complete
snapshot so a session that references one remains interpretable even if the built-in catalogue
changes. Clinical and hypnosis classes are rejected before storage.
"""
from __future__ import annotations

VERSION = 33
DESCRIPTION = "authored preparation protocols"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_authored_preparation_protocols (
        protocol_id TEXT PRIMARY KEY,
        digest TEXT NOT NULL,
        content_class TEXT NOT NULL,
        title TEXT NOT NULL,
        protocol_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
