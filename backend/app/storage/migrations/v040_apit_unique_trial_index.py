"""v040: prevent duplicate APIT trial indices.

One participant can have only one trial at a given stage and index. The service serialises
starts in one process; this database constraint also protects against a second process or a
manual insert creating a duplicate.
"""
from __future__ import annotations

VERSION = 40
DESCRIPTION = "APIT unique trial index"

STATEMENTS = [
    """CREATE UNIQUE INDEX IF NOT EXISTS idx_platform_apit_trials_unique_slot
        ON platform_apit_trials(participant_id, stage, trial_index)""",
]


async def upgrade(db) -> None:
    cursor = await db.execute(
        """SELECT participant_id, stage, trial_index, COUNT(*) AS n
           FROM platform_apit_trials
           GROUP BY participant_id, stage, trial_index
           HAVING n > 1
           LIMIT 1"""
    )
    duplicate = await cursor.fetchone()
    if duplicate is not None:
        raise RuntimeError(
            "duplicate APIT trial slots exist; resolve them before applying v040: "
            f"{duplicate['participant_id']} {duplicate['stage']} {duplicate['trial_index']}"
        )
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
