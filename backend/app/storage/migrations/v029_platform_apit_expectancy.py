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
    cursor = await db.execute("PRAGMA table_info(platform_apit_enrollments)")
    columns = {row[1] for row in await cursor.fetchall()}
    if "expectancy" not in columns:
        await db.execute("ALTER TABLE platform_apit_enrollments ADD COLUMN expectancy INTEGER")
    if "expectancy_prompt_version" not in columns:
        await db.execute(
            "ALTER TABLE platform_apit_enrollments ADD COLUMN expectancy_prompt_version TEXT"
        )
    await db.execute(
        """CREATE INDEX IF NOT EXISTS idx_platform_apit_expectancy
           ON platform_apit_enrollments(experiment_id, expectancy)"""
    )
    await db.commit()
