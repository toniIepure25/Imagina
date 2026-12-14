import os

import aiosqlite

DB_PATH = os.environ.get("IMAGINA_DB_PATH", "data/imagina.db")
_INTEGRITY_CACHE: dict[str, tuple[int, int]] = {}


async def get_db() -> aiosqlite.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON")
    cursor = await db.execute("PRAGMA foreign_keys")
    row = await cursor.fetchone()
    if not row or row[0] != 1:
        raise RuntimeError("SQLite foreign_keys PRAGMA could not be enabled")
    # The science worker and the API process both write to simulation_runs
    # concurrently (cooperative abort races the worker's own checkpoint and
    # completion writes). WAL lets readers and writers proceed without
    # blocking each other; busy_timeout makes a genuinely contended write
    # retry instead of failing immediately with "database is locked".
    await db.execute("PRAGMA journal_mode = WAL")
    await db.execute("PRAGMA busy_timeout = 5000")
    await db.execute("PRAGMA secure_delete = ON")
    return db


async def _assert_database_integrity(db: aiosqlite.Connection) -> None:
    try:
        stat = os.stat(DB_PATH)
    except OSError:
        stat = None
    key = str(DB_PATH)
    if stat is not None and _INTEGRITY_CACHE.get(key) == (stat.st_size, stat.st_mtime_ns):
        return
    cursor = await db.execute("PRAGMA quick_check")
    try:
        row = await cursor.fetchone()
    finally:
        await cursor.close()
    if not row or str(row[0]).lower() != "ok":
        raise RuntimeError("database integrity check failed; refusing to start")
    if stat is not None:
        _INTEGRITY_CACHE[key] = (stat.st_size, stat.st_mtime_ns)


async def init_db():
    from app.storage.migration_runner import run_migrations

    db = await get_db()
    try:
        await _assert_database_integrity(db)
        await run_migrations(db)
    finally:
        await db.close()
