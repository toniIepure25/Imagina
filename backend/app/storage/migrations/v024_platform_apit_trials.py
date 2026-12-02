"""v024: server-scored APIT stage trials.

Trials are generated server-side and scored before an assessment is recorded. The answer key stays
local; the participant response and score are exportable.
"""
from __future__ import annotations

VERSION = 24
DESCRIPTION = "APIT server-scored stage trials"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_apit_trials (
        trial_id TEXT PRIMARY KEY,
        participant_id TEXT NOT NULL REFERENCES platform_apit_enrollments(participant_id)
            ON DELETE CASCADE,
        stage TEXT NOT NULL,
        exercise_id TEXT NOT NULL,
        dimension TEXT NOT NULL,
        trial_index INTEGER NOT NULL,
        item_json TEXT NOT NULL,
        answer_json TEXT NOT NULL,
        response_json TEXT,
        correct INTEGER,
        score REAL,
        confidence REAL,
        status TEXT NOT NULL DEFAULT 'assigned',
        assigned_at TEXT NOT NULL,
        answered_at TEXT,
        UNIQUE(participant_id, stage, trial_index)
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_apit_trials_participant
        ON platform_apit_trials(participant_id, stage, trial_index)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
