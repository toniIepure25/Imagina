"""v022: IMAGINA platform sessions spanning HYPERION, EIDOLON, and HYPNOS.

Additive and non-destructive. The legacy ``sessions``/``events`` tables and the ANIMUS Studio
tables are untouched. Platform sessions store one orchestrated lifecycle, an append-only event
log, typed observations, server-scored training trials, and follow-up assessments. Neural and
physiological observations are stored with an explicit authorization label; they never become
evidence for a claim without a registry gate.
"""
from __future__ import annotations

VERSION = 22
DESCRIPTION = "IMAGINA unified platform sessions, observations, trials, and follow-ups"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_sessions (
        session_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        workflow_id TEXT NOT NULL,
        goal TEXT NOT NULL,
        phase TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        consent_json TEXT NOT NULL DEFAULT '{}',
        context_json TEXT NOT NULL DEFAULT '{}',
        world_json TEXT,
        protocol_id TEXT,
        scenario_id TEXT,
        last_seq INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        completed_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS platform_events (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL REFERENCES platform_sessions(session_id) ON DELETE CASCADE,
        seq INTEGER NOT NULL,
        type TEXT NOT NULL,
        phase TEXT NOT NULL,
        payload_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE(session_id, seq)
    )""",
    """CREATE TABLE IF NOT EXISTS platform_observations (
        observation_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL REFERENCES platform_sessions(session_id) ON DELETE CASCADE,
        phase TEXT NOT NULL,
        kind TEXT NOT NULL,
        modality TEXT NOT NULL,
        source TEXT NOT NULL,
        quality REAL NOT NULL,
        authorization TEXT NOT NULL,
        uncertainty REAL,
        value_json TEXT NOT NULL,
        provenance_json TEXT NOT NULL DEFAULT '{}',
        recorded_at TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    """CREATE TABLE IF NOT EXISTS platform_trials (
        trial_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL REFERENCES platform_sessions(session_id) ON DELETE CASCADE,
        phase TEXT NOT NULL,
        exercise_id TEXT NOT NULL,
        dimension TEXT NOT NULL,
        difficulty REAL NOT NULL,
        trial_index INTEGER NOT NULL,
        item_json TEXT NOT NULL,
        answer_json TEXT NOT NULL,
        response_json TEXT,
        correct INTEGER,
        score REAL,
        confidence REAL,
        latency_ms INTEGER,
        status TEXT NOT NULL DEFAULT 'assigned',
        assigned_at TEXT NOT NULL,
        answered_at TEXT,
        UNIQUE(session_id, trial_index)
    )""",
    """CREATE TABLE IF NOT EXISTS platform_followups (
        followup_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL REFERENCES platform_sessions(session_id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        due_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'scheduled',
        payload_json TEXT NOT NULL DEFAULT '{}',
        completed_at TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE(session_id, kind)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_platform_sessions_user "
    "ON platform_sessions(user_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_platform_events_session "
    "ON platform_events(session_id, seq)",
    "CREATE INDEX IF NOT EXISTS idx_platform_observations_session "
    "ON platform_observations(session_id, phase, kind)",
    "CREATE INDEX IF NOT EXISTS idx_platform_trials_session "
    "ON platform_trials(session_id, trial_index)",
    "CREATE INDEX IF NOT EXISTS idx_platform_trials_dimension "
    "ON platform_trials(exercise_id, dimension, answered_at)",
    "CREATE INDEX IF NOT EXISTS idx_platform_followups_due "
    "ON platform_followups(status, due_at)",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
