"""v030: immutable expert-review attestations for HYPNOS protocols.

A review record documents an external review against an exact protocol content digest. It never
changes a protocol's authorization or enables playback; authorization remains a code-level gate.
"""
from __future__ import annotations

VERSION = 30
DESCRIPTION = "HYPNOS protocol review attestations"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_protocol_reviews (
        review_id TEXT PRIMARY KEY,
        protocol_id TEXT NOT NULL,
        protocol_version TEXT NOT NULL,
        protocol_digest TEXT NOT NULL,
        reviewer_id TEXT NOT NULL,
        reviewer_role TEXT NOT NULL,
        decision TEXT NOT NULL,
        scope TEXT NOT NULL,
        conditions TEXT NOT NULL DEFAULT '',
        conflicts TEXT NOT NULL DEFAULT '',
        reviewed_at TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_protocol_reviews_protocol
        ON platform_protocol_reviews(protocol_id, recorded_at)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
