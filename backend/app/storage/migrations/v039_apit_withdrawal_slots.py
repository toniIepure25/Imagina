"""v039: keep withdrawn APIT allocation slots from being reused.

Withdrawal deletes enrollment rows for data minimisation. A small tombstone records which block
slot was consumed so a later enrollment cannot duplicate another participant's arm.
"""
from __future__ import annotations

VERSION = 39
DESCRIPTION = "APIT withdrawn allocation slots"

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS platform_apit_withdrawals (
        withdrawal_id TEXT PRIMARY KEY,
        experiment_id TEXT NOT NULL,
        protocol_version TEXT NOT NULL,
        block_index INTEGER NOT NULL,
        block_position INTEGER NOT NULL,
        withdrawn_at TEXT NOT NULL
    )""",
    """CREATE INDEX IF NOT EXISTS idx_platform_apit_withdrawals_experiment
        ON platform_apit_withdrawals(experiment_id)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
