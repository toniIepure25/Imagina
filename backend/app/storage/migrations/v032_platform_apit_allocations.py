"""v032: sealed APIT block allocations and recorded allocation method.

The previous block order was derivable from the experiment id, protocol version, and block index.
That made allocation predictable. New blocks are shuffled once with a system-random source and the
resulting order is persisted, so assignment cannot be precomputed from public metadata and the
realized order remains auditable.
"""
from __future__ import annotations

VERSION = 32
DESCRIPTION = "sealed APIT block allocations"

STATEMENTS = [
    """ALTER TABLE platform_apit_enrollments
        ADD COLUMN allocation_method TEXT NOT NULL DEFAULT 'derived_block_v1'""",
    """CREATE TABLE IF NOT EXISTS platform_apit_block_allocations (
        experiment_id TEXT NOT NULL,
        protocol_version TEXT NOT NULL,
        block_index INTEGER NOT NULL,
        order_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (experiment_id, protocol_version, block_index)
    )""",
]


async def upgrade(db) -> None:
    cursor = await db.execute("PRAGMA table_info(platform_apit_enrollments)")
    columns = {row[1] for row in await cursor.fetchall()}
    if "allocation_method" not in columns:
        await db.execute(
            """ALTER TABLE platform_apit_enrollments
               ADD COLUMN allocation_method TEXT NOT NULL DEFAULT 'derived_block_v1'"""
        )
    await db.execute(
        """CREATE TABLE IF NOT EXISTS platform_apit_block_allocations (
            experiment_id TEXT NOT NULL,
            protocol_version TEXT NOT NULL,
            block_index INTEGER NOT NULL,
            order_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (experiment_id, protocol_version, block_index)
        )"""
    )
    await db.commit()
