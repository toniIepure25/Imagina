"""v038: optional platform-session provenance on APIT trials.

A trial may name the platform session in which it was run. The link records provenance only; it does
not join the platform session's condition, outcomes, or observations into APIT scoring.
"""
from __future__ import annotations

VERSION = 38
DESCRIPTION = "APIT trial session provenance"


async def upgrade(db) -> None:
    cursor = await db.execute("PRAGMA table_info(platform_apit_trials)")
    columns = {row[1] for row in await cursor.fetchall()}
    if "session_id" not in columns:
        await db.execute(
            "ALTER TABLE platform_apit_trials ADD COLUMN session_id TEXT"
        )
    await db.execute(
        """CREATE INDEX IF NOT EXISTS idx_platform_apit_trials_session
           ON platform_apit_trials(session_id)"""
    )
    await db.commit()
