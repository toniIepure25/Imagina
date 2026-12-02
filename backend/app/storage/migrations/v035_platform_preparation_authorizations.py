"""v035: append-only expert authorization decisions for preparation protocols.

A decision is bound to the exact protocol version and content digest. It records a local
attestation; it is not an ethics approval, a clinical authorization, or an identity verification.
"""
from __future__ import annotations

VERSION = 35
DESCRIPTION = "Preparation protocol authorization decisions"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_preparation_authorizations (
        authorization_id TEXT PRIMARY KEY,
        protocol_id TEXT NOT NULL,
        protocol_version TEXT NOT NULL,
        protocol_digest TEXT NOT NULL,
        decision TEXT NOT NULL,
        scope TEXT NOT NULL,
        rationale TEXT NOT NULL,
        authorized_by TEXT NOT NULL,
        review_ids_json TEXT NOT NULL,
        attestation INTEGER NOT NULL,
        decided_at TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_preparation_authorizations_protocol
        ON platform_preparation_authorizations(protocol_id, recorded_at DESC)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
