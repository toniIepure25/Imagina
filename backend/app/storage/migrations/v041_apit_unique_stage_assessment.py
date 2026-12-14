"""v041: enforce one APIT stage assessment per participant.

The service already refuses a second assessment for the same stage. This unique index makes the
same invariant hold for manual writes and future code paths.
"""
from __future__ import annotations

VERSION = 41
DESCRIPTION = "APIT unique stage assessment"

STATEMENTS = [
    """CREATE UNIQUE INDEX IF NOT EXISTS idx_platform_apit_assessments_unique_stage
        ON platform_apit_assessments(participant_id, stage)""",
]


async def upgrade(db) -> None:
    cursor = await db.execute(
        """SELECT participant_id, stage, COUNT(*) AS n
           FROM platform_apit_assessments
           GROUP BY participant_id, stage
           HAVING n > 1
           LIMIT 1"""
    )
    duplicate = await cursor.fetchone()
    if duplicate is not None:
        raise RuntimeError(
            "duplicate APIT stage assessments exist; resolve them before applying v041: "
            f"{duplicate['participant_id']} {duplicate['stage']}"
        )
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
