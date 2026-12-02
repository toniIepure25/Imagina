"""v037: attach completed sessions to a registered N-of-1 design.

Links are user-selected in the fixed planned order. They record one target-dimension mean per
session; they do not randomise the session content, verify adherence, or turn the plan into evidence.
"""
from __future__ import annotations

VERSION = 37
DESCRIPTION = "N-of-1 session attachments"


async def upgrade(db) -> None:
    await db.execute(
        """CREATE TABLE IF NOT EXISTS platform_protocol_sessions (
               registration_id TEXT NOT NULL,
               user_id TEXT NOT NULL,
               slot_index INTEGER NOT NULL,
               arm TEXT NOT NULL,
               session_id TEXT NOT NULL UNIQUE,
               dimension TEXT NOT NULL,
               score REAL NOT NULL,
               target_trials INTEGER NOT NULL,
               linked_at TEXT NOT NULL,
               PRIMARY KEY (registration_id, slot_index)
           )"""
    )
    await db.execute(
        """CREATE INDEX IF NOT EXISTS idx_platform_protocol_sessions_user
           ON platform_protocol_sessions(user_id, registration_id)"""
    )
    await db.commit()
