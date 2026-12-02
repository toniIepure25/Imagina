"""v029: pre-assignment expectancy rating for APIT enrollments.

Expectancy is captured before the condition is revealed so analyses can check whether groups differ
in expected benefit. It is a self-report covariate, not an outcome or a prediction.
"""
from __future__ import annotations

VERSION = 29
DESCRIPTION = "APIT pre-assignment expectancy rating"

STATEMENTS = [
    "ALTER TABLE platform_apit_enrollments ADD COLUMN expectancy INTEGER",
    "ALTER TABLE platform_apit_enrollments ADD COLUMN expectancy_prompt_version TEXT",
    """CREATE INDEX IF NOT EXISTS idx_platform_apit_expectancy
        ON platform_apit_enrollments(experiment_id, expectancy)""",
]


async def upgrade(db) -> None:
    for statement in STATEMENTS:
        await db.execute(statement)
    await db.commit()
