"""v023: APIT research infrastructure.

Additive tables for balanced condition assignment and analysis-ready assessment records.
The tables contain local pseudonyms only; no names, contact details, or neural data.
"""
from __future__ import annotations

VERSION = 23
DESCRIPTION = "APIT enrollment randomization and assessment outcomes"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_apit_enrollments (
        participant_id TEXT PRIMARY KEY,
        experiment_id TEXT NOT NULL,
        protocol_version TEXT NOT NULL,
        condition TEXT NOT NULL,
        block_index INTEGER NOT NULL,
        block_position INTEGER NOT NULL,
        consented_at TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE(experiment_id, participant_id)
    )""",
    """CREATE TABLE IF NOT EXISTS platform_apit_assessments (
        assessment_id TEXT PRIMARY KEY,
        participant_id TEXT NOT NULL REFERENCES platform_apit_enrollments(participant_id)
            ON DELETE CASCADE,
        stage TEXT NOT NULL,
        exercise_id TEXT NOT NULL,
        dimension TEXT NOT NULL,
        score REAL NOT NULL,
        confidence REAL,
        session_id TEXT,
        metadata_json TEXT NOT NULL DEFAULT '{}',
        recorded_at TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_apit_assessments_participant
        ON platform_apit_assessments(participant_id, stage, recorded_at)""",
    """CREATE INDEX IF NOT EXISTS idx_platform_apit_enrollments_experiment
        ON platform_apit_enrollments(experiment_id, condition)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
