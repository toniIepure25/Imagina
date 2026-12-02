"""v036: local Ed25519 signatures for preparation authorization decisions.

A signature proves the stored decision fields are byte-identical to what this installation signed.
It does not verify reviewer identity, authorize clinical use, or add a trusted timestamp.
"""
from __future__ import annotations

VERSION = 36
DESCRIPTION = "Preparation authorization signatures"


async def upgrade(db) -> None:
    cursor = await db.execute("PRAGMA table_info(platform_preparation_authorizations)")
    columns = {row[1] for row in await cursor.fetchall()}
    if "signature_json" not in columns:
        await db.execute(
            "ALTER TABLE platform_preparation_authorizations ADD COLUMN signature_json TEXT"
        )
    if "signature_status" not in columns:
        await db.execute(
            "ALTER TABLE platform_preparation_authorizations "
            "ADD COLUMN signature_status TEXT NOT NULL DEFAULT 'unsigned_legacy'"
        )
    await db.commit()
