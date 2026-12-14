"""Sequential versioned migration runner for local SQLite.

Each migration is a module in app.storage.migrations with:
  VERSION: int
  DESCRIPTION: str
  async def upgrade(db: aiosqlite.Connection) -> None

Migrations are applied in VERSION order. The schema_version table
tracks which versions have been applied. A migration that fails
does not advance the version, and schema objects it newly created are
removed so the migration can be retried; altered or dropped existing
objects raise MigrationRollbackError because they cannot be reconstructed
safely.

Before a non-empty database is upgraded, a consistent copy is written
with VACUUM INTO under <db_dir>/backups/. If that copy fails, the
runner refuses to migrate rather than risk an unrecoverable upgrade.

Usage:
    from app.storage.migration_runner import run_migrations
    await run_migrations(db)
"""
from __future__ import annotations

import importlib
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import aiosqlite

logger = logging.getLogger(__name__)

_MIGRATION_MODULES = [
    "app.storage.migrations.v001_legacy_schema",
    "app.storage.migrations.v002_research_governance",
    "app.storage.migrations.v003_persistent_synthetic_runtime",
    "app.storage.migrations.v004_runtime_lifecycle",
    "app.storage.migrations.v005_completion_seals_and_replay",
    "app.storage.migrations.v006_export_runs_status",
    "app.storage.migrations.v007_objective_measurement",
    "app.storage.migrations.v008_provenance_persistence",
    "app.storage.migrations.v009_objective_audit_tables",
    "app.storage.migrations.v010_science_worker",
    "app.storage.migrations.v011_simulation_checkpoints",
    "app.storage.migrations.v012_replay_content_hash_match",
    "app.storage.migrations.v013_multimodal_sessions",
    "app.storage.migrations.v014_animus_studio",
    "app.storage.migrations.v015_animus_studio_branch_scope",
    "app.storage.migrations.v016_animus_studio_integrity",
    "app.storage.migrations.v017_animus_studio_branch_redo",
    "app.storage.migrations.v018_animus_studio_measurement",
    "app.storage.migrations.v019_animus_studio_reconstruction",
    "app.storage.migrations.v020_animus_epistemic_interview",
    "app.storage.migrations.v021_animus_contrast_observatory",
    "app.storage.migrations.v022_platform_sessions",
    "app.storage.migrations.v023_platform_apit",
    "app.storage.migrations.v024_platform_apit_trials",
    "app.storage.migrations.v025_platform_scenarios",
    "app.storage.migrations.v026_platform_worlds",
    "app.storage.migrations.v027_platform_world_parent",
    "app.storage.migrations.v028_platform_protocols",
    "app.storage.migrations.v029_platform_apit_expectancy",
    "app.storage.migrations.v030_platform_protocol_reviews",
    "app.storage.migrations.v031_platform_apit_registrations",
    "app.storage.migrations.v032_platform_apit_allocations",
    "app.storage.migrations.v033_platform_authored_protocols",
    "app.storage.migrations.v034_platform_world_revisions",
    "app.storage.migrations.v035_platform_preparation_authorizations",
    "app.storage.migrations.v036_platform_authorization_signatures",
    "app.storage.migrations.v037_platform_protocol_sessions",
    "app.storage.migrations.v038_apit_trial_session",
    "app.storage.migrations.v039_apit_withdrawal_slots",
    "app.storage.migrations.v040_apit_unique_trial_index",
    "app.storage.migrations.v041_apit_unique_stage_assessment",
    "app.storage.migrations.v042_world_restore_provenance",
]

class MigrationRollbackError(RuntimeError):
    """Raised when a failed migration left schema changes that could not be undone."""


def _quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


async def _schema_objects(db: aiosqlite.Connection) -> dict[tuple[str, str], str]:
    cursor = await db.execute(
        """SELECT type, name, COALESCE(sql, '') FROM sqlite_master
           WHERE name NOT LIKE 'sqlite_%'"""
    )
    try:
        rows = await cursor.fetchall()
    finally:
        await cursor.close()
    return {(str(row[0]), str(row[1])): str(row[2]) for row in rows}


async def _undo_created_schema(
    db: aiosqlite.Connection, before: dict[tuple[str, str], str]
) -> None:
    """Drop objects created by a failed migration so it can be retried.

    SQLite DDL is not reliably transactional under the legacy isolation mode used by
    aiosqlite; a migration that fails after ``CREATE TABLE`` can leave the object behind
    even after ``rollback()``. Newly created objects are safe to drop because the
    migration never committed its version. Existing objects that were dropped or altered
    cannot be reconstructed here, so the caller fails closed instead of silently retrying.
    """
    after = await _schema_objects(db)
    created = sorted(set(after) - set(before), key=lambda item: (item[0], item[1]))
    order = {"trigger": 0, "index": 1, "view": 2, "table": 3}
    for object_type, name in sorted(created, key=lambda item: order.get(item[0], 4)):
        await db.execute(f"DROP {object_type.upper()} IF EXISTS {_quote_identifier(name)}")
    await db.commit()

    remaining = await _schema_objects(db)
    lost = sorted(set(before) - set(remaining))
    changed = sorted(key for key in set(before) & set(remaining) if before[key] != remaining[key])
    still_created = sorted(set(remaining) - set(before))
    if lost or changed or still_created:
        raise MigrationRollbackError(
            "failed migration left schema changes that could not be undone: "
            f"missing={lost} altered={changed} extra={still_created}"
        )


_VERSION_TABLE = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


async def _ensure_version_table(db: aiosqlite.Connection) -> None:
    await db.execute(_VERSION_TABLE)
    await db.commit()


async def _current_version(db: aiosqlite.Connection) -> int:
    cursor = await db.execute(
        "SELECT COALESCE(MAX(version), 0) FROM schema_version"
    )
    try:
        row = await cursor.fetchone()
    finally:
        await cursor.close()
    return row[0] if row else 0


async def current_version(db: aiosqlite.Connection) -> int:
    await _ensure_version_table(db)
    return await _current_version(db)


@lru_cache(maxsize=1)
def latest_version() -> int:
    """Return the newest migration version declared by the ordered module list."""
    return max(importlib.import_module(path).VERSION for path in _MIGRATION_MODULES)


async def _has_user_tables(db: aiosqlite.Connection) -> bool:
    cursor = await db.execute(
        """SELECT COUNT(*) FROM sqlite_master
           WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name != 'schema_version'"""
    )
    try:
        row = await cursor.fetchone()
    finally:
        await cursor.close()
    return bool(row and row[0])


def _sql_string_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


async def backup_before_migration(
    db: aiosqlite.Connection, *, current: int, target: int
) -> str | None:
    """Create a consistent copy before a migration can change existing data.

    ``VACUUM INTO`` is used instead of copying the main database file because WAL content may not
    have been checkpointed. A backup failure is fatal: refusing to migrate is safer than risking an
    unrecoverable half-upgrade.
    """
    cursor = await db.execute("PRAGMA database_list")
    try:
        row = await cursor.fetchone()
    finally:
        await cursor.close()
    file_path = str(row[2]) if row and row[2] else ""
    if not file_path or file_path == ":memory:":
        return None

    source = Path(file_path).resolve()
    backup_dir = source.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = backup_dir / f"pre-migration-v{current:03d}-to-v{target:03d}-{stamp}.db"

    try:
        vacuum = await db.execute(f"VACUUM INTO {_sql_string_literal(str(destination))}")
        await vacuum.close()
        verification = await aiosqlite.connect(destination)
        try:
            check = await verification.execute("PRAGMA quick_check")
            try:
                result = await check.fetchone()
            finally:
                await check.close()
        finally:
            await verification.close()
        if not result or str(result[0]).lower() != "ok":
            raise RuntimeError("pre-migration backup failed integrity check")
    except Exception as exc:  # noqa: BLE001 - startup must fail closed on backup failure
        try:
            destination.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove failed migration backup %s", destination)
        logger.exception(
            "Pre-migration backup failed: current=v%03d target=v%03d path=%s",
            current, target, destination,
        )
        raise RuntimeError("pre-migration backup failed; refusing to migrate") from exc

    logger.info(
        "Pre-migration backup created: current=v%03d target=v%03d path=%s",
        current, target, destination,
    )
    for stale in sorted(
        backup_dir.glob("pre-migration-v*-to-v*.db"), key=lambda path: path.name, reverse=True
    )[5:]:
        try:
            stale.unlink()
        except OSError:
            logger.warning("Could not prune old migration backup %s", stale)
    return str(destination)


async def run_migrations(db: aiosqlite.Connection) -> int:
    await _ensure_version_table(db)
    current = await _current_version(db)
    target = latest_version()
    if current > target:
        raise RuntimeError(
            f"database schema v{current:03d} is newer than this application "
            f"(v{target:03d}); refusing to start"
        )
    if current < target and await _has_user_tables(db):
        await backup_before_migration(db, current=current, target=target)
    applied = 0

    for module_path in _MIGRATION_MODULES:
        mod = importlib.import_module(module_path)
        version: int = mod.VERSION
        description: str = mod.DESCRIPTION

        if version <= current:
            continue

        logger.info("Applying migration v%03d: %s", version, description)
        before = await _schema_objects(db)
        try:
            await mod.upgrade(db)
            await db.execute(
                "INSERT INTO schema_version (version, description) VALUES (?, ?)",
                (version, description),
            )
            await db.commit()
            applied += 1
            logger.info("Migration v%03d applied successfully", version)
        except Exception:
            logger.exception("Migration v%03d FAILED — rolling back", version)
            await db.rollback()
            try:
                await _undo_created_schema(db, before)
            except MigrationRollbackError:
                raise
            except Exception as cleanup_error:
                raise MigrationRollbackError(
                    f"migration v{version:03d} failed and its partial schema could not be removed"
                ) from cleanup_error
            raise

    final = await _current_version(db)
    logger.info(
        "Migration complete: was v%03d, now v%03d (%d applied)",
        current, final, applied,
    )
    return final
