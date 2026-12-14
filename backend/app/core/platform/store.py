"""SQLite persistence for unified platform sessions.

The store is append-only for events and observations. Trials keep their hidden answer in the
database and are only exposed to the client through the public item returned at assignment.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import aiosqlite

from app.core.platform import hypnos
from app.storage import database


class WorldRevisionConflict(Exception):
    """The saved world changed after the caller read it."""


def _world_digest(name: str, time_of_day: str, weather: str, world: Any) -> str:
    spec = dict(world) if isinstance(world, dict) else world
    if isinstance(spec, dict):
        spec = {key: value for key, value in spec.items() if key != "world_id"}
    payload = {
        "name": name,
        "time_of_day": time_of_day,
        "weather": weather,
        "world": spec,
    }
    return hashlib.sha256(_dump(payload).encode("utf-8")).hexdigest()


def _revision_row(row: Any, *, include_world: bool = True) -> dict[str, Any] | None:
    if row is None:
        return None
    item = dict(row)
    world = _load(item["world_json"], None)
    objects = world.get("objects", []) if isinstance(world, dict) else []
    result = {
        "revision": item["revision"],
        "name": item["name"],
        "time_of_day": item["time_of_day"],
        "weather": item["weather"],
        "source": item["source"],
        "content_digest": item["content_digest"],
        "authored_props": sum(
            1 for obj in objects if isinstance(obj, dict) and obj.get("authored")
        ),
        "created_at": item["created_at"],
        "restored_from_revision": item.get("restored_from_revision"),
        "restored_from_digest": item.get("restored_from_digest"),
    }
    if include_world:
        result["world"] = world
    return result


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _load(value: str | None, fallback: Any) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def _row_dict(row: aiosqlite.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


_DATA_TABLES: dict[str, str] = {
    "sessions": "platform_sessions",
    "events": "platform_events",
    "observations": "platform_observations",
    "trials": "platform_trials",
    "followups": "platform_followups",
    "apit_enrollments": "platform_apit_enrollments",
    "apit_withdrawals": "platform_apit_withdrawals",
    "apit_assessments": "platform_apit_assessments",
    "apit_trials": "platform_apit_trials",
    "apit_block_allocations": "platform_apit_block_allocations",
    "custom_scenarios": "platform_custom_scenarios",
    "saved_worlds": "platform_worlds",
    "world_revisions": "platform_world_revisions",
    "registered_protocols": "platform_protocols",
    "protocol_sessions": "platform_protocol_sessions",
    "protocol_reviews": "platform_protocol_reviews",
    "apit_registrations": "platform_apit_registrations",
    "authored_protocols": "platform_authored_preparation_protocols",
    "preparation_authorizations": "platform_preparation_authorizations",
}


async def _table_counts(db: aiosqlite.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for key, table in _DATA_TABLES.items():
        cursor = await db.execute(f"SELECT COUNT(*) AS total FROM {table}")
        row = await cursor.fetchone()
        counts[key] = int(row["total"])
    return counts


class SessionPhaseConflict(RuntimeError):
    pass


class SessionStatusConflict(RuntimeError):
    pass


class DuplicateEventConflict(RuntimeError):
    pass


class PlatformStore:
    def __init__(self, db_path: str | None = None) -> None:
        self._db_path = db_path
        self._initialized = False
        self._lock = asyncio.Lock()

    async def _connect(self) -> aiosqlite.Connection:
        if self._db_path is not None:
            db = await aiosqlite.connect(self._db_path)
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA foreign_keys = ON")
            await db.execute("PRAGMA busy_timeout = 5000")
            await db.execute("PRAGMA secure_delete = ON")
            if not self._initialized:
                async with self._lock:
                    if not self._initialized:
                        from app.storage.migration_runner import run_migrations

                        await run_migrations(db)
                        self._initialized = True
            return db
        return await database.get_db()

    async def initialize(self) -> None:
        db = await self._connect()
        await db.close()

    async def backup_to(self, destination: str | Path) -> dict[str, Any]:
        target = Path(destination).resolve()
        db = await self._connect()
        try:
            cursor = await db.execute("PRAGMA database_list")
            try:
                row = await cursor.fetchone()
            finally:
                await cursor.close()
            source = Path(str(row[2])).resolve() if row and row[2] else None
            if source is None or str(source) == ":memory:" or source == target:
                raise ValueError("destination must be a different file-backed database")
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
            literal = "'" + str(temporary).replace("'", "''") + "'"
            try:
                vacuum = await db.execute(f"VACUUM INTO {literal}")
                await vacuum.close()
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
            source_counts = await _table_counts(db)
        finally:
            await db.close()

        try:
            verification = await aiosqlite.connect(temporary)
            verification.row_factory = aiosqlite.Row
            try:
                check = await verification.execute("PRAGMA quick_check")
                try:
                    integrity = await check.fetchone()
                finally:
                    await check.close()
                count = await verification.execute("SELECT COUNT(*) FROM platform_sessions")
                try:
                    sessions = int((await count.fetchone())[0])
                finally:
                    await count.close()
                version = await verification.execute(
                    "SELECT COALESCE(MAX(version), 0) FROM schema_version"
                )
                try:
                    migration_version = int((await version.fetchone())[0])
                finally:
                    await version.close()
                fk_cursor = await verification.execute("PRAGMA foreign_key_check")
                try:
                    foreign_key_errors = len(await fk_cursor.fetchall())
                finally:
                    await fk_cursor.close()
                backup_counts = await _table_counts(verification)
            finally:
                await verification.close()

            status = str(integrity[0]).lower() if integrity else "missing"
            if status != "ok":
                raise RuntimeError(f"backup integrity check failed: {status}")
            if foreign_key_errors:
                raise RuntimeError(
                    f"backup foreign-key check failed: {foreign_key_errors} violation(s)"
                )
            if backup_counts != source_counts:
                raise RuntimeError("backup table counts do not match the source database")
            from app.storage.migration_runner import latest_version

            if migration_version != latest_version():
                raise RuntimeError(
                    f"backup schema version {migration_version} is not current "
                    f"{latest_version()}"
                )
            temporary.replace(target)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return {
            "path": str(target),
            "integrity": status,
            "sessions": sessions,
            "migration_version": migration_version,
            "table_counts": backup_counts,
        }

    # ------------------------------------------------------------------ sessions
    async def create_session(
        self,
        *,
        user_id: str,
        workflow_id: str,
        goal: str,
        phase: str,
        consent: dict[str, Any],
        context: dict[str, Any],
        world: dict[str, Any] | None,
        protocol_id: str | None,
        scenario_id: str | None,
        followup_due_at: str | None,
        created_event: dict[str, Any] | None = None,
        session_id: str | None = None,
        initial_trial: dict[str, Any] | None = None,
        initial_trial_event: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        session_id = session_id or _new_id("ps")
        last_seq = (1 if created_event else 0) + (1 if initial_trial_event else 0)
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_sessions
                   (session_id, user_id, workflow_id, goal, phase, status, consent_json,
                    context_json, world_json, protocol_id, scenario_id, last_seq, created_at,
                    updated_at)
                   VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_id,
                    user_id,
                    workflow_id,
                    goal,
                    phase,
                    _dump(consent),
                    _dump(context),
                    None if world is None else _dump(world),
                    protocol_id,
                    scenario_id,
                    last_seq,
                    timestamp,
                    timestamp,
                ),
            )
            if created_event is not None:
                await db.execute(
                    """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                       VALUES (?, 1, ?, ?, ?)""",
                    (
                        session_id,
                        str(created_event["type"]),
                        str(created_event["phase"]),
                        _dump(created_event.get("payload") or {}),
                    ),
                )
            if initial_trial is not None:
                await db.execute(
                    """INSERT INTO platform_trials
                       (trial_id, session_id, phase, exercise_id, dimension, difficulty, trial_index,
                        item_json, answer_json, status, assigned_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'assigned', ?)""",
                    (
                        initial_trial["trial_id"],
                        session_id,
                        initial_trial["phase"],
                        initial_trial["exercise_id"],
                        initial_trial["dimension"],
                        initial_trial["difficulty"],
                        initial_trial["trial_index"],
                        _dump(initial_trial["item"]),
                        _dump(initial_trial["answer"]),
                        initial_trial["assigned_at"],
                    ),
                )
            if initial_trial_event is not None:
                await db.execute(
                    """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                       VALUES (?, 2, ?, ?, ?)""",
                    (
                        session_id,
                        str(initial_trial_event["type"]),
                        str(initial_trial_event["phase"]),
                        _dump(initial_trial_event.get("payload") or {}),
                    ),
                )
            if followup_due_at is not None:
                await db.execute(
                    """INSERT INTO platform_followups
                       (followup_id, session_id, kind, due_at, status)
                       VALUES (?, ?, 'retention', ?, 'scheduled')""",
                    (_new_id("fu"), session_id, followup_due_at),
                )
            await db.commit()
        finally:
            await db.close()
        created = await self.get_session(session_id)
        assert created is not None
        return created

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_sessions WHERE session_id = ?", (session_id,)
            )
            row = _row_dict(await cursor.fetchone())
            if row is None:
                return None
            fu_cursor = await db.execute(
                "SELECT followup_id, kind, due_at, status, completed_at FROM platform_followups "
                "WHERE session_id = ? ORDER BY created_at",
                (session_id,),
            )
            followups = [dict(item) for item in await fu_cursor.fetchall()]
            trial_cursor = await db.execute(
                "SELECT COUNT(*) AS n FROM platform_trials WHERE session_id = ?", (session_id,)
            )
            trial_row = await trial_cursor.fetchone()
        finally:
            await db.close()
        return self._session_row(row, followups, int(trial_row["n"]) if trial_row else 0)

    def _session_row(
        self, row: dict[str, Any], followups: list[dict[str, Any]], trial_count: int
    ) -> dict[str, Any]:
        return {
            "session_id": row["session_id"],
            "user_id": row["user_id"],
            "workflow_id": row["workflow_id"],
            "goal": row["goal"],
            "phase": row["phase"],
            "status": row["status"],
            "consent": _load(row["consent_json"], {}),
            "context": _load(row["context_json"], {}),
            "world": _load(row["world_json"], None),
            "protocol_id": row["protocol_id"],
            "scenario_id": row["scenario_id"],
            "last_seq": row["last_seq"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
            "followups": followups,
            "trial_count": trial_count,
        }

    async def list_sessions(
        self, user_id: str, limit: int = 20, offset: int = 0
    ) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT session_id, workflow_id, goal, phase, status, created_at, updated_at,
                          completed_at
                   FROM platform_sessions WHERE user_id = ?
                   ORDER BY created_at DESC LIMIT ? OFFSET ?""",
                (user_id, max(1, min(limit, 100)), max(0, offset)),
            )
            rows = [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()
        return rows

    @staticmethod
    def _world_row(row: Any) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        world = _load(item["world_json"], None)
        return {
            "world_id": item["world_id"],
            "user_id": item["user_id"],
            "name": item["name"],
            "template_id": item["template_id"],
            "seed": item["seed"],
            "time_of_day": item["time_of_day"],
            "weather": item["weather"],
            "parent_world_id": item.get("parent_world_id"),
            "world": world,
            "content_digest": _world_digest(
                item["name"], item["time_of_day"], item["weather"], world
            ),
            "created_at": item["created_at"],
            "updated_at": item["updated_at"],
        }

    @staticmethod
    def _protocol_row(row: Any) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        return {
            "registration_id": item["registration_id"],
            "user_id": item["user_id"],
            "title": item["title"],
            "contrast": item["contrast"],
            "primary_dimension": item["primary_dimension"],
            "sessions_per_arm": item["sessions_per_arm"],
            "retention_days": item["retention_days"],
            "seed": item["seed"],
            "plan": _load(item["plan_json"], {}),
            "content_digest": item["content_digest"],
            "status": "registered",
            "created_at": item["created_at"],
            "boundary": (
                "Registered design only. No sessions are attached and no outcome is computed. "
                "This record is not evidence and must not be cited as a finding."
            ),
        }

    async def _append_world_revision(
        self,
        db: aiosqlite.Connection,
        world_id: str,
        *,
        source: str,
        created_at: str,
        keep: int = 50,
        restored_from_revision: int | None = None,
        restored_from_digest: str | None = None,
    ) -> None:
        cursor = await db.execute(
            "SELECT * FROM platform_worlds WHERE world_id = ?", (world_id,)
        )
        world = await cursor.fetchone()
        if world is None:
            return
        cursor = await db.execute(
            "SELECT COALESCE(MAX(revision), 0) FROM platform_world_revisions WHERE world_id = ?",
            (world_id,),
        )
        revision = int((await cursor.fetchone())[0]) + 1
        item = dict(world)
        await db.execute(
            """INSERT INTO platform_world_revisions
               (revision_id, world_id, revision, name, time_of_day, weather, world_json,
                source, content_digest, created_at, restored_from_revision,
                restored_from_digest)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                _new_id("wrev"),
                world_id,
                revision,
                item["name"],
                item["time_of_day"],
                item["weather"],
                item["world_json"],
                source,
                _world_digest(
                    item["name"],
                    item["time_of_day"],
                    item["weather"],
                    _load(item["world_json"], None),
                ),
                created_at,
                restored_from_revision,
                restored_from_digest,
            ),
        )
        if revision > keep:
            await db.execute(
                """DELETE FROM platform_world_revisions
                   WHERE world_id = ? AND revision <= ?""",
                (world_id, revision - keep),
            )

    async def list_world_revisions(
        self, world_id: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_world_revisions WHERE world_id = ?
                   ORDER BY revision DESC LIMIT ?""",
                (world_id, max(1, min(limit, 50))),
            )
            return [
                item
                for row in await cursor.fetchall()
                if (item := _revision_row(row, include_world=False)) is not None
            ]
        finally:
            await db.close()

    async def get_world_revision(
        self, world_id: str, revision: int
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_world_revisions
                   WHERE world_id = ? AND revision = ?""",
                (world_id, revision),
            )
            return _revision_row(await cursor.fetchone())
        finally:
            await db.close()

    async def create_world(
        self,
        *,
        world_id: str,
        user_id: str,
        name: str,
        template_id: str,
        seed: int,
        time_of_day: str,
        weather: str,
        world: dict[str, Any],
        parent_world_id: str | None = None,
    ) -> dict[str, Any]:
        db = await self._connect()
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        try:
            await db.execute(
                """INSERT INTO platform_worlds
                   (world_id, user_id, name, template_id, seed, time_of_day, weather, world_json,
                    parent_world_id, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    world_id,
                    user_id,
                    name,
                    template_id,
                    seed,
                    time_of_day,
                    weather,
                    _dump(world),
                    parent_world_id,
                    timestamp,
                    timestamp,
                ),
            )
            await self._append_world_revision(
                db,
                world_id,
                source="created",
                created_at=timestamp,
            )
            await db.commit()
            cursor = await db.execute(
                "SELECT * FROM platform_worlds WHERE world_id = ?", (world_id,)
            )
            return self._world_row(await cursor.fetchone()) or {}
        finally:
            await db.close()

    async def list_saved_worlds(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_worlds WHERE user_id = ?
                   ORDER BY datetime(updated_at) DESC LIMIT ?""",
                (user_id, max(1, min(limit, 100))),
            )
            return [
                item
                for row in await cursor.fetchall()
                if (item := self._world_row(row)) is not None
            ]
        finally:
            await db.close()

    async def list_all_saved_worlds(self) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute("SELECT * FROM platform_worlds ORDER BY created_at")
            return [
                item
                for row in await cursor.fetchall()
                if (item := self._world_row(row)) is not None
            ]
        finally:
            await db.close()

    async def get_world(self, world_id: str) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_worlds WHERE world_id = ?", (world_id,)
            )
            return self._world_row(await cursor.fetchone())
        finally:
            await db.close()

    async def rename_world(
        self,
        world_id: str,
        name: str,
        updated_at: str,
        *,
        source: str = "renamed",
        expected_updated_at: str | None = None,
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT updated_at FROM platform_worlds WHERE world_id = ?", (world_id,)
            )
            existing = await cursor.fetchone()
            if existing is None:
                await db.rollback()
                return None
            if (
                expected_updated_at is not None
                and str(existing["updated_at"]) != expected_updated_at
            ):
                await db.rollback()
                raise WorldRevisionConflict(
                    "saved world changed after it was read; reload before editing"
                )
            await db.execute(
                "UPDATE platform_worlds SET name = ?, updated_at = ? WHERE world_id = ?",
                (name, updated_at, world_id),
            )
            await self._append_world_revision(
                db, world_id, source=source, created_at=updated_at
            )
            await db.commit()
            cursor = await db.execute(
                "SELECT * FROM platform_worlds WHERE world_id = ?", (world_id,)
            )
            return self._world_row(await cursor.fetchone())
        except WorldRevisionConflict:
            raise
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()

    async def update_world(
        self,
        world_id: str,
        *,
        time_of_day: str,
        weather: str,
        world: dict[str, Any],
        updated_at: str,
        source: str = "edited",
        expected_updated_at: str | None = None,
        restored_from_revision: int | None = None,
        restored_from_digest: str | None = None,
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT updated_at FROM platform_worlds WHERE world_id = ?", (world_id,)
            )
            existing = await cursor.fetchone()
            if existing is None:
                await db.rollback()
                return None
            if (
                expected_updated_at is not None
                and str(existing["updated_at"]) != expected_updated_at
            ):
                await db.rollback()
                raise WorldRevisionConflict(
                    "saved world changed after it was read; reload before editing"
                )
            await db.execute(
                """UPDATE platform_worlds
                   SET time_of_day = ?, weather = ?, world_json = ?, updated_at = ?
                   WHERE world_id = ?""",
                (time_of_day, weather, _dump(world), updated_at, world_id),
            )
            await self._append_world_revision(
                db,
                world_id,
                source=source,
                created_at=updated_at,
                restored_from_revision=restored_from_revision,
                restored_from_digest=restored_from_digest,
            )
            await db.commit()
            cursor = await db.execute(
                "SELECT * FROM platform_worlds WHERE world_id = ?", (world_id,)
            )
            return self._world_row(await cursor.fetchone())
        except WorldRevisionConflict:
            raise
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()

    async def delete_world(self, world_id: str) -> bool:
        db = await self._connect()
        try:
            await db.execute(
                "DELETE FROM platform_world_revisions WHERE world_id = ?", (world_id,)
            )
            cursor = await db.execute(
                "DELETE FROM platform_worlds WHERE world_id = ?", (world_id,)
            )
            await db.commit()
            return cursor.rowcount > 0
        finally:
            await db.close()

    async def list_world_sessions(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT session_id, workflow_id, goal, created_at, world_json
                   FROM platform_sessions
                   WHERE user_id = ? AND world_json IS NOT NULL AND world_json != ''
                   ORDER BY created_at DESC LIMIT ?""",
                (user_id, max(1, min(limit, 100))),
            )
            items = []
            for row in await cursor.fetchall():
                item = dict(row)
                items.append(
                    {
                        "session_id": item["session_id"],
                        "workflow_id": item["workflow_id"],
                        "goal": item["goal"],
                        "created_at": item["created_at"],
                        "world": _load(item["world_json"], None),
                    }
                )
            return items
        finally:
            await db.close()

    async def update_session(
        self,
        session_id: str,
        *,
        phase: str | None = None,
        status: str | None = None,
        world: dict[str, Any] | None = None,
        protocol_id: str | None = None,
        scenario_id: str | None = None,
        completed_at: str | None = None,
    ) -> None:
        fields: list[str] = ["updated_at = datetime('now')"]
        values: list[Any] = []
        if phase is not None:
            fields.append("phase = ?")
            values.append(phase)
        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if world is not None:
            fields.append("world_json = ?")
            values.append(_dump(world))
        if protocol_id is not None:
            fields.append("protocol_id = ?")
            values.append(protocol_id)
        if scenario_id is not None:
            fields.append("scenario_id = ?")
            values.append(scenario_id)
        if completed_at is not None:
            fields.append("completed_at = ?")
            values.append(completed_at)
        values.append(session_id)
        db = await self._connect()
        try:
            await db.execute(
                f"UPDATE platform_sessions SET {', '.join(fields)} WHERE session_id = ?", values
            )
            await db.commit()
        finally:
            await db.close()

    async def set_session_status(
        self,
        session_id: str,
        *,
        status: str,
        event_type: str,
        phase: str,
        payload: dict[str, Any] | None = None,
        expected_status: str | None = None,
    ) -> None:
        """Change session status and append its audit event atomically."""
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT status FROM platform_sessions WHERE session_id = ?", (session_id,)
            )
            row = await cursor.fetchone()
            if row is None:
                await db.rollback()
                raise KeyError(session_id)
            if expected_status is not None and row["status"] != expected_status:
                await db.rollback()
                raise SessionStatusConflict(
                    f"session status changed concurrently: expected {expected_status}, "
                    f"found {row['status']}"
                )
            await db.execute(
                """UPDATE platform_sessions
                   SET status = ?, last_seq = last_seq + 1, updated_at = datetime('now')
                   WHERE session_id = ? RETURNING last_seq""",
                (status, session_id),
            )
            seq_cursor = await db.execute(
                "SELECT last_seq FROM platform_sessions WHERE session_id = ?", (session_id,)
            )
            seq_row = await seq_cursor.fetchone()
            if seq_row is None:
                await db.rollback()
                raise KeyError(session_id)
            await db.execute(
                """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (session_id, int(seq_row["last_seq"]), event_type, phase, _dump(payload or {})),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()

    # ------------------------------------------------------------------- events
    async def append_event(
        self, session_id: str, event_type: str, phase: str, payload: dict[str, Any] | None = None
    ) -> int:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                """UPDATE platform_sessions SET last_seq = last_seq + 1,
                          updated_at = datetime('now')
                   WHERE session_id = ? RETURNING last_seq""",
                (session_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                await db.rollback()
                raise KeyError(session_id)
            seq = int(row["last_seq"])
            await db.execute(
                """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (session_id, seq, event_type, phase, _dump(payload or {})),
            )
            await db.commit()
        finally:
            await db.close()
        return seq

    async def append_event_once(
        self,
        session_id: str,
        event_type: str,
        phase: str,
        payload: dict[str, Any],
        *,
        unique_key: str,
        unique_value: Any,
    ) -> int:
        if not unique_key.replace("_", "").isalnum():
            raise ValueError("unique_key must be a simple payload field")
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                """SELECT 1 FROM platform_events
                   WHERE session_id = ? AND type = ?
                     AND json_extract(payload_json, ?) = ?
                   LIMIT 1""",
                (session_id, event_type, f"$.{unique_key}", unique_value),
            )
            if await cursor.fetchone() is not None:
                await db.rollback()
                raise DuplicateEventConflict(f"{event_type} already recorded for {unique_value}")
            cursor = await db.execute(
                """UPDATE platform_sessions SET last_seq = last_seq + 1,
                          updated_at = datetime('now')
                   WHERE session_id = ? RETURNING last_seq""",
                (session_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                await db.rollback()
                raise KeyError(session_id)
            seq = int(row["last_seq"])
            await db.execute(
                """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (session_id, seq, event_type, phase, _dump(payload)),
            )
            await db.commit()
        finally:
            await db.close()
        return seq

    async def list_events(self, session_id: str, after: int = 0) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT seq, type, phase, payload_json, created_at
                   FROM platform_events WHERE session_id = ? AND seq > ?
                   ORDER BY seq""",
                (session_id, after),
            )
            rows = [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()
        return [
            {
                "seq": row["seq"],
                "type": row["type"],
                "phase": row["phase"],
                "payload": _load(row["payload_json"], {}),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    # -------------------------------------------------------------- observations
    async def add_observation(
        self,
        session_id: str,
        phase: str,
        *,
        kind: str,
        modality: str,
        source: str,
        quality: float,
        authorization: str,
        uncertainty: float | None,
        value: dict[str, Any],
        provenance: dict[str, Any],
        recorded_at: str,
    ) -> dict[str, Any]:
        observation_id = _new_id("obs")
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_observations
                   (observation_id, session_id, phase, kind, modality, source, quality,
                    authorization, uncertainty, value_json, provenance_json, recorded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    observation_id,
                    session_id,
                    phase,
                    kind,
                    modality,
                    source,
                    quality,
                    authorization,
                    uncertainty,
                    _dump(value),
                    _dump(provenance),
                    recorded_at,
                ),
            )
            await db.commit()
        finally:
            await db.close()
        return {
            "observation_id": observation_id,
            "session_id": session_id,
            "phase": phase,
            "kind": kind,
            "modality": modality,
            "source": source,
            "quality": quality,
            "authorization": authorization,
            "uncertainty": uncertainty,
            "value": value,
            "provenance": provenance,
            "recorded_at": recorded_at,
        }

    async def add_observation_with_event(
        self,
        observation: dict[str, Any],
        *,
        event_type: str,
        event_payload: dict[str, Any] | None = None,
        once_event_type: bool = False,
    ) -> dict[str, Any]:
        """Persist an observation and its audit event in one transaction.

        A crash between the observation insert and the event append would leave evidence that
        cannot be reconciled from the event log. Both rows therefore share one transaction.
        """
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            if once_event_type:
                existing = await db.execute(
                    "SELECT 1 FROM platform_events WHERE session_id = ? AND type = ? LIMIT 1",
                    (observation["session_id"], event_type),
                )
                if await existing.fetchone() is not None:
                    await db.rollback()
                    raise DuplicateEventConflict(f"{event_type} was already recorded")
            await db.execute(
                """INSERT INTO platform_observations
                   (observation_id, session_id, phase, kind, modality, source, quality,
                    authorization, uncertainty, value_json, provenance_json, recorded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    observation["observation_id"],
                    observation["session_id"],
                    observation["phase"],
                    observation["kind"],
                    observation["modality"],
                    observation["source"],
                    observation["quality"],
                    observation["authorization"],
                    observation["uncertainty"],
                    _dump(observation["value"]),
                    _dump(observation["provenance"]),
                    observation["recorded_at"],
                ),
            )
            seq_cursor = await db.execute(
                """UPDATE platform_sessions
                   SET last_seq = last_seq + 1, updated_at = datetime('now')
                   WHERE session_id = ? RETURNING last_seq""",
                (observation["session_id"],),
            )
            seq_row = await seq_cursor.fetchone()
            if seq_row is None:
                await db.rollback()
                raise KeyError(observation["session_id"])
            await db.execute(
                """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    observation["session_id"],
                    int(seq_row["last_seq"]),
                    event_type,
                    observation["phase"],
                    _dump(event_payload or {}),
                ),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()
        return observation

    async def add_observations_with_event(
        self,
        observations: list[dict[str, Any]],
        *,
        event_type: str,
        event_payload: dict[str, Any] | None = None,
    ) -> None:
        """Persist a replay window batch and one audit event atomically."""
        if not observations:
            raise ValueError("at least one observation is required")
        session_id = observations[0]["session_id"]
        if any(item["session_id"] != session_id for item in observations):
            raise ValueError("all observations must belong to one session")
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            for observation in observations:
                await db.execute(
                    """INSERT INTO platform_observations
                       (observation_id, session_id, phase, kind, modality, source, quality,
                        authorization, uncertainty, value_json, provenance_json, recorded_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        observation["observation_id"],
                        observation["session_id"],
                        observation["phase"],
                        observation["kind"],
                        observation["modality"],
                        observation["source"],
                        observation["quality"],
                        observation["authorization"],
                        observation["uncertainty"],
                        _dump(observation["value"]),
                        _dump(observation["provenance"]),
                        observation["recorded_at"],
                    ),
                )
            seq_cursor = await db.execute(
                """UPDATE platform_sessions
                   SET last_seq = last_seq + 1, updated_at = datetime('now')
                   WHERE session_id = ? RETURNING last_seq""",
                (session_id,),
            )
            seq_row = await seq_cursor.fetchone()
            if seq_row is None:
                await db.rollback()
                raise KeyError(session_id)
            await db.execute(
                """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    session_id,
                    int(seq_row["last_seq"]),
                    event_type,
                    observations[0]["phase"],
                    _dump(event_payload or {}),
                ),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()

    async def list_observations(
        self, session_id: str, phase: str | None = None
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM platform_observations WHERE session_id = ?"
        values: list[Any] = [session_id]
        if phase is not None:
            query += " AND phase = ?"
            values.append(phase)
        query += " ORDER BY created_at, rowid"
        db = await self._connect()
        try:
            cursor = await db.execute(query, values)
            rows = [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()
        return [
            {
                "observation_id": row["observation_id"],
                "session_id": row["session_id"],
                "phase": row["phase"],
                "kind": row["kind"],
                "modality": row["modality"],
                "source": row["source"],
                "quality": row["quality"],
                "authorization": row["authorization"],
                "uncertainty": row["uncertainty"],
                "value": _load(row["value_json"], {}),
                "provenance": _load(row["provenance_json"], {}),
                "recorded_at": row["recorded_at"],
            }
            for row in rows
        ]

    # ------------------------------------------------------------------- trials
    async def assign_trial(
        self,
        session_id: str,
        *,
        phase: str,
        exercise_id: str,
        dimension: str,
        difficulty: float,
        trial_index: int,
        item: dict[str, Any],
        answer: dict[str, Any],
        assigned_at: str,
        trial_id: str | None = None,
    ) -> dict[str, Any]:
        trial_id = trial_id or _new_id("tr")
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_trials
                   (trial_id, session_id, phase, exercise_id, dimension, difficulty, trial_index,
                    item_json, answer_json, status, assigned_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'assigned', ?)""",
                (
                    trial_id,
                    session_id,
                    phase,
                    exercise_id,
                    dimension,
                    difficulty,
                    trial_index,
                    _dump(item),
                    _dump(answer),
                    assigned_at,
                ),
            )
            await db.commit()
        finally:
            await db.close()
        return {
            "trial_id": trial_id,
            "session_id": session_id,
            "phase": phase,
            "exercise_id": exercise_id,
            "dimension": dimension,
            "difficulty": difficulty,
            "trial_index": trial_index,
            "item": item,
            "status": "assigned",
            "assigned_at": assigned_at,
        }

    async def get_trial(self, trial_id: str) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_trials WHERE trial_id = ?", (trial_id,)
            )
            row = _row_dict(await cursor.fetchone())
        finally:
            await db.close()
        if row is None:
            return None
        return {
            "trial_id": row["trial_id"],
            "session_id": row["session_id"],
            "phase": row["phase"],
            "exercise_id": row["exercise_id"],
            "dimension": row["dimension"],
            "difficulty": row["difficulty"],
            "trial_index": row["trial_index"],
            "item": _load(row["item_json"], {}),
            "answer": _load(row["answer_json"], {}),
            "response": _load(row["response_json"], None),
            "correct": row["correct"],
            "score": row["score"],
            "confidence": row["confidence"],
            "latency_ms": row["latency_ms"],
            "status": row["status"],
            "assigned_at": row["assigned_at"],
            "answered_at": row["answered_at"],
        }

    async def transition_session(
        self,
        session_id: str,
        *,
        phase: str,
        status: str,
        completed_at: str | None,
        events: list[dict[str, Any]],
        trial: dict[str, Any] | None = None,
        observation: dict[str, Any] | None = None,
        expected_phase: str | None = None,
    ) -> None:
        """Commit a phase change, its events, and an optional new trial together."""
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT phase, last_seq FROM platform_sessions WHERE session_id = ?", (session_id,)
            )
            row = await cursor.fetchone()
            if row is None:
                await db.rollback()
                raise KeyError(session_id)
            if expected_phase is not None and row["phase"] != expected_phase:
                await db.rollback()
                raise SessionPhaseConflict(
                    f"session phase changed concurrently: expected {expected_phase}, "
                    f"found {row['phase']}"
                )
            seq = int(row["last_seq"])
            for event in events:
                seq += 1
                await db.execute(
                    """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        session_id,
                        seq,
                        str(event["type"]),
                        str(event["phase"]),
                        _dump(event.get("payload") or {}),
                    ),
                )
            await db.execute(
                """UPDATE platform_sessions
                   SET phase = ?, status = ?, completed_at = COALESCE(?, completed_at),
                       last_seq = ?, updated_at = datetime('now')
                   WHERE session_id = ?""",
                (phase, status, completed_at, seq, session_id),
            )
            if trial is not None:
                await db.execute(
                    """INSERT INTO platform_trials
                       (trial_id, session_id, phase, exercise_id, dimension, difficulty,
                        trial_index, item_json, answer_json, status, assigned_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'assigned', ?)""",
                    (
                        trial["trial_id"],
                        session_id,
                        trial["phase"],
                        trial["exercise_id"],
                        trial["dimension"],
                        trial["difficulty"],
                        trial["trial_index"],
                        _dump(trial["item"]),
                        _dump(trial["answer"]),
                        trial["assigned_at"],
                    ),
                )
            if observation is not None:
                await db.execute(
                    """INSERT INTO platform_observations
                       (observation_id, session_id, phase, kind, modality, source, quality,
                        authorization, uncertainty, value_json, provenance_json, recorded_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        observation["observation_id"],
                        session_id,
                        observation["phase"],
                        observation["kind"],
                        observation["modality"],
                        observation["source"],
                        observation["quality"],
                        observation["authorization"],
                        observation["uncertainty"],
                        _dump(observation["value"]),
                        _dump(observation["provenance"]),
                        observation["recorded_at"],
                    ),
                )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()

    async def answer_trial_atomic(
        self,
        trial_id: str,
        *,
        response: dict[str, Any],
        correct: bool,
        score: float,
        confidence: int,
        latency_ms: int,
        answered_at: str,
        observation: dict[str, Any] | None = None,
        events: list[dict[str, Any]] | None = None,
        next_trial: dict[str, Any] | None = None,
        followup_update: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Answer a trial together with its observation, events, and optional next trial."""
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                """UPDATE platform_trials
                   SET response_json = ?, correct = ?, score = ?, confidence = ?, latency_ms = ?,
                       status = 'answered', answered_at = ?
                   WHERE trial_id = ? AND status = 'assigned'""",
                (
                    _dump(response),
                    int(correct),
                    score,
                    confidence,
                    latency_ms,
                    answered_at,
                    trial_id,
                ),
            )
            if cursor.rowcount != 1:
                await db.rollback()
                raise ValueError("trial was already answered")
            if observation is not None:
                await db.execute(
                    """INSERT INTO platform_observations
                       (observation_id, session_id, phase, kind, modality, source, quality,
                        authorization, uncertainty, value_json, provenance_json, recorded_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        observation["observation_id"],
                        observation["session_id"],
                        observation["phase"],
                        observation["kind"],
                        observation["modality"],
                        observation["source"],
                        observation["quality"],
                        observation["authorization"],
                        observation["uncertainty"],
                        _dump(observation["value"]),
                        _dump(observation["provenance"]),
                        observation["recorded_at"],
                    ),
                )
            session_ids: set[str] = set()
            if observation is not None:
                session_ids.add(str(observation["session_id"]))
            if next_trial is not None:
                session_ids.add(str(next_trial["session_id"]))
            for event in events or []:
                session_ids.add(str(event["session_id"]))
            if not session_ids:
                await db.rollback()
                raise KeyError("session")
            sequences: dict[str, int] = {}
            for session_id in sorted(session_ids):
                seq_row = await db.execute(
                    "SELECT last_seq FROM platform_sessions WHERE session_id = ?",
                    (session_id,),
                )
                session_row = await seq_row.fetchone()
                if session_row is None:
                    await db.rollback()
                    raise KeyError("session")
                sequences[session_id] = int(session_row["last_seq"])
            for event in events or []:
                event_session = str(event["session_id"])
                sequences[event_session] += 1
                await db.execute(
                    """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        event_session,
                        sequences[event_session],
                        str(event["type"]),
                        str(event["phase"]),
                        _dump(event.get("payload") or {}),
                    ),
                )
            for session_id, seq in sequences.items():
                await db.execute(
                    "UPDATE platform_sessions SET last_seq = ?, updated_at = datetime('now') "
                    "WHERE session_id = ?",
                    (seq, session_id),
                )
            if next_trial is not None:
                await db.execute(
                    """INSERT INTO platform_trials
                       (trial_id, session_id, phase, exercise_id, dimension, difficulty,
                        trial_index, item_json, answer_json, status, assigned_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'assigned', ?)""",
                    (
                        next_trial["trial_id"],
                        next_trial["session_id"],
                        next_trial["phase"],
                        next_trial["exercise_id"],
                        next_trial["dimension"],
                        next_trial["difficulty"],
                        next_trial["trial_index"],
                        _dump(next_trial["item"]),
                        _dump(next_trial["answer"]),
                        next_trial["assigned_at"],
                    ),
                )
            if followup_update is not None:
                cursor = await db.execute(
                    "SELECT payload_json FROM platform_followups WHERE followup_id = ?",
                    (followup_update["followup_id"],),
                )
                followup_row = await cursor.fetchone()
                if followup_row is None:
                    await db.rollback()
                    raise KeyError(followup_update["followup_id"])
                merged = _load(followup_row["payload_json"], {})
                merged.update(followup_update["payload"])
                await db.execute(
                    "UPDATE platform_followups SET payload_json = ? WHERE followup_id = ?",
                    (_dump(merged), followup_update["followup_id"]),
                )
            await db.commit()
            cursor = await db.execute(
                "SELECT * FROM platform_trials WHERE trial_id = ?", (trial_id,)
            )
            stored = await cursor.fetchone()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()
        return stored

    async def answer_trial(
        self,
        trial_id: str,
        *,
        response: dict[str, Any],
        correct: bool,
        score: float,
        confidence: int,
        latency_ms: int,
        answered_at: str,
    ) -> dict[str, Any]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """UPDATE platform_trials
                   SET response_json = ?, correct = ?, score = ?, confidence = ?, latency_ms = ?,
                       status = 'answered', answered_at = ?
                   WHERE trial_id = ? AND status = 'assigned'""",
                (
                    _dump(response),
                    1 if correct else 0,
                    score,
                    confidence,
                    latency_ms,
                    answered_at,
                    trial_id,
                ),
            )
            if cursor.rowcount != 1:
                await db.rollback()
                raise ValueError("trial is not assigned or does not exist")
            await db.commit()
        finally:
            await db.close()
        trial = await self.get_trial(trial_id)
        assert trial is not None
        return trial

    async def list_trials(self, session_id: str) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_trials WHERE session_id = ? ORDER BY trial_index",
                (session_id,),
            )
            rows = [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()
        return [
            {
                "trial_id": row["trial_id"],
                "phase": row["phase"],
                "exercise_id": row["exercise_id"],
                "dimension": row["dimension"],
                "difficulty": row["difficulty"],
                "trial_index": row["trial_index"],
                "status": row["status"],
                "score": row["score"],
                "confidence": row["confidence"],
                "latency_ms": row["latency_ms"],
                "assigned_at": row["assigned_at"],
                "answered_at": row["answered_at"],
            }
            for row in rows
        ]

    async def list_trial_records(self, session_id: str) -> list[dict[str, Any]]:
        """Export-safe trial records: public item and response, never the answer key."""
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_trials WHERE session_id = ? ORDER BY trial_index",
                (session_id,),
            )
            rows = [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()
        return [
            {
                "trial_id": row["trial_id"],
                "phase": row["phase"],
                "exercise_id": row["exercise_id"],
                "dimension": row["dimension"],
                "difficulty": row["difficulty"],
                "trial_index": row["trial_index"],
                "item": _load(row["item_json"], {}),
                "response": _load(row["response_json"], None),
                "correct": None if row["correct"] is None else bool(row["correct"]),
                "score": row["score"],
                "confidence": row["confidence"],
                "latency_ms": row["latency_ms"],
                "status": row["status"],
                "assigned_at": row["assigned_at"],
                "answered_at": row["answered_at"],
            }
            for row in rows
        ]

    async def list_all_world_revisions(self) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_world_revisions ORDER BY world_id, revision"
            )
            return [_revision_row(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def delete_session(self, session_id: str) -> bool:
        db = await self._connect()
        try:
            await db.execute(
                "DELETE FROM platform_protocol_sessions WHERE session_id = ?", (session_id,)
            )
            await db.execute(
                "UPDATE platform_apit_assessments SET session_id = NULL WHERE session_id = ?",
                (session_id,),
            )
            await db.execute(
                "UPDATE platform_apit_trials SET session_id = NULL WHERE session_id = ?",
                (session_id,),
            )
            cursor = await db.execute(
                "DELETE FROM platform_sessions WHERE session_id = ?", (session_id,)
            )
            await db.commit()
            await db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            return cursor.rowcount > 0
        finally:
            await db.close()

    # ------------------------------------------------------------------- APIT
    async def count_enrollments(self, experiment_id: str) -> int:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM platform_apit_enrollments WHERE experiment_id = ?",
                (experiment_id,),
            )
            row = await cursor.fetchone()
            return int(row[0]) if row else 0
        finally:
            await db.close()

    async def count_allocation_slots(self, experiment_id: str) -> int:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT
                       (SELECT COUNT(*) FROM platform_apit_enrollments WHERE experiment_id = ?)
                     + (SELECT COUNT(*) FROM platform_apit_withdrawals WHERE experiment_id = ?)""",
                (experiment_id, experiment_id),
            )
            row = await cursor.fetchone()
            return int(row[0]) if row else 0
        finally:
            await db.close()

    async def add_apit_withdrawal(
        self,
        *,
        experiment_id: str,
        protocol_version: str,
        block_index: int,
        block_position: int,
        withdrawn_at: str,
    ) -> None:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_apit_withdrawals
                   (withdrawal_id, experiment_id, protocol_version, block_index,
                    block_position, withdrawn_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    _new_id("apitwd"),
                    experiment_id,
                    protocol_version,
                    block_index,
                    block_position,
                    withdrawn_at,
                ),
            )
            await db.commit()
        finally:
            await db.close()

    async def create_enrollment(
        self,
        *,
        participant_id: str,
        experiment_id: str,
        protocol_version: str,
        condition: str,
        block_index: int,
        block_position: int,
        consented_at: str,
        expectation: int | None = None,
        expectancy_prompt_version: str | None = None,
        allocation_method: str = "derived_block_v1",
    ) -> dict[str, Any]:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_apit_enrollments
                   (participant_id, experiment_id, protocol_version, condition, block_index,
                    block_position, consented_at, expectancy, expectancy_prompt_version,
                    allocation_method)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    participant_id,
                    experiment_id,
                    protocol_version,
                    condition,
                    block_index,
                    block_position,
                    consented_at,
                    expectation,
                    expectancy_prompt_version,
                    allocation_method,
                ),
            )
            await db.commit()
        finally:
            await db.close()
        return {
            "participant_id": participant_id,
            "experiment_id": experiment_id,
            "protocol_version": protocol_version,
            "condition": condition,
            "block_index": block_index,
            "block_position": block_position,
            "consented_at": consented_at,
            "expectancy": expectation,
            "expectancy_prompt_version": expectancy_prompt_version,
            "allocation_method": allocation_method,
        }

    async def get_or_create_block_allocation(
        self,
        *,
        experiment_id: str,
        protocol_version: str,
        block_index: int,
        proposed_order: list[str],
        created_at: str,
    ) -> list[str]:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT OR IGNORE INTO platform_apit_block_allocations
                   (experiment_id, protocol_version, block_index, order_json, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    experiment_id,
                    protocol_version,
                    block_index,
                    json.dumps(proposed_order),
                    created_at,
                ),
            )
            await db.commit()
            cursor = await db.execute(
                """SELECT order_json FROM platform_apit_block_allocations
                   WHERE experiment_id = ? AND protocol_version = ? AND block_index = ?""",
                (experiment_id, protocol_version, block_index),
            )
            row = await cursor.fetchone()
        finally:
            await db.close()
        if row is None:
            raise RuntimeError("block allocation was not persisted")
        order = json.loads(row[0])
        if not isinstance(order, list) or not order:
            raise RuntimeError("stored block allocation is invalid")
        return [str(item) for item in order]

    async def count_apit_withdrawals(
        self, experiment_id: str, protocol_version: str | None = None
    ) -> int:
        db = await self._connect()
        try:
            if protocol_version is None:
                cursor = await db.execute(
                    "SELECT COUNT(*) FROM platform_apit_withdrawals WHERE experiment_id = ?",
                    (experiment_id,),
                )
            else:
                cursor = await db.execute(
                    """SELECT COUNT(*) FROM platform_apit_withdrawals
                       WHERE experiment_id = ? AND protocol_version = ?""",
                    (experiment_id, protocol_version),
                )
            row = await cursor.fetchone()
            return int(row[0]) if row else 0
        finally:
            await db.close()

    async def list_apit_withdrawals(self, experiment_id: str) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT withdrawal_id, experiment_id, protocol_version, block_index,
                          block_position, withdrawn_at
                   FROM platform_apit_withdrawals
                   WHERE experiment_id = ?
                   ORDER BY withdrawn_at, withdrawal_id""",
                (experiment_id,),
            )
            rows = await cursor.fetchall()
        finally:
            await db.close()
        return [
            {
                "withdrawal_id": row["withdrawal_id"],
                "experiment_id": row["experiment_id"],
                "protocol_version": row["protocol_version"],
                "block_index": row["block_index"],
                "block_position": row["block_position"],
                "withdrawn_at": row["withdrawn_at"],
            }
            for row in rows
        ]

    async def withdraw_apit_participant(
        self,
        participant_id: str,
        withdrawn_at: str,
        *,
        experiment_id: str | None = None,
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                """SELECT experiment_id, protocol_version, block_index, block_position
                   FROM platform_apit_enrollments
                   WHERE participant_id = ?
                     AND (? IS NULL OR experiment_id = ?)""",
                (participant_id, experiment_id, experiment_id),
            )
            enrollment = await cursor.fetchone()
            if enrollment is None:
                await db.rollback()
                return None
            counts: dict[str, int] = {}
            for key, table in (
                ("enrollment", "platform_apit_enrollments"),
                ("assessments", "platform_apit_assessments"),
                ("trials", "platform_apit_trials"),
            ):
                cursor = await db.execute(
                    f"SELECT COUNT(*) AS total FROM {table} WHERE participant_id = ?",
                    (participant_id,),
                )
                row = await cursor.fetchone()
                counts[key] = int(row["total"])
            await db.execute(
                """INSERT INTO platform_apit_withdrawals
                   (withdrawal_id, experiment_id, protocol_version, block_index,
                    block_position, withdrawn_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    _new_id("apitwd"),
                    enrollment["experiment_id"],
                    enrollment["protocol_version"],
                    int(enrollment["block_index"]),
                    int(enrollment["block_position"]),
                    withdrawn_at,
                ),
            )
            for table in (
                "platform_apit_trials",
                "platform_apit_assessments",
                "platform_apit_enrollments",
            ):
                await db.execute(f"DELETE FROM {table} WHERE participant_id = ?", (participant_id,))
            await db.commit()
            await db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            return {
                "counts": counts,
                "deleted": sum(counts.values()) > 0,
                "withdrawn_at": withdrawn_at,
            }
        except BaseException:
            await db.rollback()
            raise
        finally:
            await db.close()

    async def create_block_enrollment(
        self,
        *,
        participant_id: str,
        experiment_id: str,
        protocol_version: str,
        block_size: int,
        order_factory: Callable[[int], list[str]],
        consented_at: str,
        expectation: int | None = None,
        expectancy_prompt_version: str | None = None,
        allocation_method: str = "sealed_block_v1",
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT 1 FROM platform_apit_enrollments WHERE participant_id = ?",
                (participant_id,),
            )
            if await cursor.fetchone() is not None:
                await db.rollback()
                return None
            cursor = await db.execute(
                """SELECT
                       (SELECT COUNT(*) FROM platform_apit_enrollments
                        WHERE experiment_id = ? AND protocol_version = ?)
                     + (SELECT COUNT(*) FROM platform_apit_withdrawals
                        WHERE experiment_id = ? AND protocol_version = ?)""",
                (experiment_id, protocol_version, experiment_id, protocol_version),
            )
            row = await cursor.fetchone()
            count = int(row[0]) if row else 0
            block_index, block_position = divmod(count, block_size)
            cursor = await db.execute(
                """SELECT order_json FROM platform_apit_block_allocations
                   WHERE experiment_id = ? AND protocol_version = ? AND block_index = ?""",
                (experiment_id, protocol_version, block_index),
            )
            row = await cursor.fetchone()
            if row is None:
                order = [str(item) for item in order_factory(block_index)]
                await db.execute(
                    """INSERT INTO platform_apit_block_allocations
                       (experiment_id, protocol_version, block_index, order_json, created_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        experiment_id,
                        protocol_version,
                        block_index,
                        json.dumps(order),
                        consented_at,
                    ),
                )
            else:
                order = [str(item) for item in json.loads(row[0])]
            if len(order) != block_size:
                await db.rollback()
                raise RuntimeError("stored block allocation does not match the block size")
            condition = order[block_position]
            await db.execute(
                """INSERT INTO platform_apit_enrollments
                   (participant_id, experiment_id, protocol_version, condition, block_index,
                    block_position, consented_at, expectancy, expectancy_prompt_version,
                    allocation_method)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    participant_id,
                    experiment_id,
                    protocol_version,
                    condition,
                    block_index,
                    block_position,
                    consented_at,
                    expectation,
                    expectancy_prompt_version,
                    allocation_method,
                ),
            )
            await db.commit()
            return {
                "participant_id": participant_id,
                "experiment_id": experiment_id,
                "protocol_version": protocol_version,
                "condition": condition,
                "block_index": block_index,
                "block_position": block_position,
                "consented_at": consented_at,
                "expectancy": expectation,
                "expectancy_prompt_version": expectancy_prompt_version,
                "allocation_method": allocation_method,
            }
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()

    async def list_block_allocations(self, experiment_id: str) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT protocol_version, block_index, order_json, created_at
                   FROM platform_apit_block_allocations
                   WHERE experiment_id = ? ORDER BY protocol_version, block_index""",
                (experiment_id,),
            )
            rows = await cursor.fetchall()
        finally:
            await db.close()
        return [
            {
                "protocol_version": row[0],
                "block_index": row[1],
                "order": json.loads(row[2]),
                "created_at": row[3],
            }
            for row in rows
        ]

    async def get_enrollment(self, participant_id: str) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_apit_enrollments WHERE participant_id = ?",
                (participant_id,),
            )
            row = await cursor.fetchone()
        finally:
            await db.close()
        return dict(row) if row else None

    async def get_experiment_enrollment(
        self, experiment_id: str, participant_id: str
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_apit_enrollments
                   WHERE experiment_id = ? AND participant_id = ?""",
                (experiment_id, participant_id),
            )
            row = await cursor.fetchone()
        finally:
            await db.close()
        return dict(row) if row else None

    async def add_apit_assessment(
        self,
        *,
        assessment_id: str,
        participant_id: str,
        stage: str,
        exercise_id: str,
        dimension: str,
        score: float,
        confidence: float | None,
        session_id: str | None,
        metadata: dict[str, Any],
        recorded_at: str,
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                """SELECT 1 FROM platform_apit_assessments
                   WHERE participant_id = ? AND stage = ?""",
                (participant_id, stage),
            )
            if await cursor.fetchone() is not None:
                await db.rollback()
                return None
            await db.execute(
                """INSERT INTO platform_apit_assessments
                   (assessment_id, participant_id, stage, exercise_id, dimension, score,
                    confidence, session_id, metadata_json, recorded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    assessment_id,
                    participant_id,
                    stage,
                    exercise_id,
                    dimension,
                    score,
                    confidence,
                    session_id,
                    _dump(metadata),
                    recorded_at,
                ),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()
        return {
            "assessment_id": assessment_id,
            "participant_id": participant_id,
            "stage": stage,
            "exercise_id": exercise_id,
            "dimension": dimension,
            "score": score,
            "confidence": confidence,
            "session_id": session_id,
            "metadata": metadata,
            "recorded_at": recorded_at,
        }

    async def list_apit_assessments(self, participant_id: str) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_apit_assessments
                   WHERE participant_id = ? ORDER BY recorded_at, rowid""",
                (participant_id,),
            )
            rows = [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()
        return [
            {
                "assessment_id": row["assessment_id"],
                "participant_id": row["participant_id"],
                "stage": row["stage"],
                "exercise_id": row["exercise_id"],
                "dimension": row["dimension"],
                "score": row["score"],
                "confidence": row["confidence"],
                "session_id": row["session_id"],
                "metadata": _load(row["metadata_json"], {}),
                "recorded_at": row["recorded_at"],
            }
            for row in rows
        ]

    async def list_experiment_enrollments(self, experiment_id: str) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_apit_enrollments
                   WHERE experiment_id = ? ORDER BY created_at, participant_id""",
                (experiment_id,),
            )
            return [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def delete_apit_participant(self, participant_id: str) -> dict[str, int]:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                """SELECT experiment_id, protocol_version, block_index, block_position
                   FROM platform_apit_enrollments
                   WHERE participant_id = ?""",
                (participant_id,),
            )
            enrollment = await cursor.fetchone()
            counts: dict[str, int] = {}
            for key, table in (
                ("enrollment", "platform_apit_enrollments"),
                ("assessments", "platform_apit_assessments"),
                ("trials", "platform_apit_trials"),
            ):
                cursor = await db.execute(
                    f"SELECT COUNT(*) AS total FROM {table} WHERE participant_id = ?",
                    (participant_id,),
                )
                row = await cursor.fetchone()
                counts[key] = int(row["total"])
            if enrollment is not None:
                await db.execute(
                    """INSERT INTO platform_apit_withdrawals
                       (withdrawal_id, experiment_id, protocol_version, block_index,
                        block_position, withdrawn_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        _new_id("apitwd"),
                        enrollment["experiment_id"],
                        enrollment["protocol_version"],
                        int(enrollment["block_index"]),
                        int(enrollment["block_position"]),
                        datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    ),
                )
            await db.execute(
                "DELETE FROM platform_apit_trials WHERE participant_id = ?", (participant_id,)
            )
            await db.execute(
                "DELETE FROM platform_apit_assessments WHERE participant_id = ?",
                (participant_id,),
            )
            await db.execute(
                "DELETE FROM platform_apit_enrollments WHERE participant_id = ?",
                (participant_id,),
            )
            await db.commit()
            return counts
        except BaseException:
            await db.rollback()
            raise
        finally:
            await db.close()

    # --------------------------------------------------------- APIT stage trials
    async def create_apit_trial(
        self,
        *,
        trial_id: str,
        participant_id: str,
        stage: str,
        exercise_id: str,
        dimension: str,
        trial_index: int,
        item: dict[str, Any],
        answer: dict[str, Any],
        assigned_at: str,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                """SELECT 1 FROM platform_apit_trials
                   WHERE participant_id = ? AND stage = ? AND trial_index = ?""",
                (participant_id, stage, trial_index),
            )
            if await cursor.fetchone() is not None:
                await db.rollback()
                return None
            await db.execute(
                """INSERT INTO platform_apit_trials
                   (trial_id, participant_id, stage, exercise_id, dimension, trial_index,
                    item_json, answer_json, assigned_at, session_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    trial_id,
                    participant_id,
                    stage,
                    exercise_id,
                    dimension,
                    trial_index,
                    _dump(item),
                    _dump(answer),
                    assigned_at,
                    session_id,
                ),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()
        return {
            "trial_id": trial_id,
            "participant_id": participant_id,
            "stage": stage,
            "exercise_id": exercise_id,
            "dimension": dimension,
            "trial_index": trial_index,
            "item": item,
            "status": "assigned",
            "assigned_at": assigned_at,
            "session_id": session_id,
        }

    async def get_apit_trial(self, trial_id: str) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_apit_trials WHERE trial_id = ?", (trial_id,)
            )
            row = await cursor.fetchone()
        finally:
            await db.close()
        if row is None:
            return None
        item = dict(row)
        item["item"] = _load(item.pop("item_json"), {})
        item["answer"] = _load(item.pop("answer_json"), {})
        item["response"] = _load(item.pop("response_json"), None)
        return item

    async def list_apit_trials(self, participant_id: str, stage: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM platform_apit_trials WHERE participant_id = ?"
        values: list[Any] = [participant_id]
        if stage is not None:
            query += " AND stage = ?"
            values.append(stage)
        query += " ORDER BY trial_index"
        db = await self._connect()
        try:
            cursor = await db.execute(query, values)
            rows = [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()
        return [
            {
                "trial_id": row["trial_id"],
                "participant_id": row["participant_id"],
                "stage": row["stage"],
                "exercise_id": row["exercise_id"],
                "dimension": row["dimension"],
                "trial_index": row["trial_index"],
                "item": _load(row["item_json"], {}),
                "response": _load(row["response_json"], None),
                "correct": None if row["correct"] is None else bool(row["correct"]),
                "score": row["score"],
                "confidence": row["confidence"],
                "status": row["status"],
                "assigned_at": row["assigned_at"],
                "answered_at": row["answered_at"],
                "session_id": row["session_id"],
            }
            for row in rows
        ]

    async def answer_apit_trial(
        self,
        trial_id: str,
        *,
        participant_id: str,
        stage: str,
        response: dict[str, Any],
        score: float,
        correct: bool,
        confidence: float | None,
        answered_at: str,
    ) -> bool:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """UPDATE platform_apit_trials
                   SET response_json = ?, score = ?, correct = ?, confidence = ?,
                       status = 'answered', answered_at = ?
                   WHERE trial_id = ? AND status = 'assigned'
                     AND NOT EXISTS (
                         SELECT 1 FROM platform_apit_assessments
                         WHERE participant_id = ? AND stage = ?
                     )""",
                (
                    _dump(response),
                    score,
                    int(correct),
                    confidence,
                    answered_at,
                    trial_id,
                    participant_id,
                    stage,
                ),
            )
            await db.commit()
            return cursor.rowcount > 0
        finally:
            await db.close()

    async def get_open_apit_trial(self, participant_id: str, stage: str) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT trial_id FROM platform_apit_trials
                   WHERE participant_id = ? AND stage = ? AND status = 'assigned'
                   ORDER BY trial_index DESC LIMIT 1""",
                (participant_id, stage),
            )
            row = await cursor.fetchone()
        finally:
            await db.close()
        return await self.get_apit_trial(row[0]) if row else None

    async def get_open_trial(self, session_id: str) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT trial_id FROM platform_trials
                   WHERE session_id = ? AND status = 'assigned'
                   ORDER BY trial_index DESC LIMIT 1""",
                (session_id,),
            )
            row = await cursor.fetchone()
        finally:
            await db.close()
        if row is None:
            return None
        trial = await self.get_trial(row["trial_id"])
        if trial is None:
            return None
        return {
            "trial_id": trial["trial_id"],
            "exercise_id": trial["exercise_id"],
            "dimension": trial["dimension"],
            "difficulty": trial["difficulty"],
            "trial_index": trial["trial_index"],
            "item": trial["item"],
            "assigned_at": trial["assigned_at"],
        }

    async def user_trials(self, user_id: str, limit: int = 500) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT t.trial_id, t.session_id, t.phase, t.exercise_id, t.dimension, t.difficulty,
                          t.score, t.correct, t.confidence, t.latency_ms, t.answered_at
                   FROM platform_trials t
                   JOIN platform_sessions s ON s.session_id = t.session_id
                   WHERE s.user_id = ? AND t.status = 'answered'
                   ORDER BY t.answered_at DESC LIMIT ?""",
                (user_id, max(1, min(limit, 2000))),
            )
            return [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def trial_export_rows(self, user_id: str) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT s.user_id, s.session_id, s.workflow_id, s.goal,
                          t.trial_id, t.phase, t.exercise_id, t.dimension, t.difficulty,
                          t.trial_index, t.status, t.score, t.correct, t.confidence,
                          t.latency_ms, t.assigned_at, t.answered_at, t.response_json
                   FROM platform_trials t
                   JOIN platform_sessions s ON s.session_id = t.session_id
                   WHERE s.user_id = ?
                   ORDER BY s.created_at, t.assigned_at, t.trial_index""",
                (user_id,),
            )
            return [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def data_integrity(self) -> dict[str, Any]:
        db = await self._connect()

        async def scalar(query: str, values: tuple[Any, ...] = ()) -> int:
            cursor = await db.execute(query, values)
            row = await cursor.fetchone()
            return int(row[0]) if row else 0

        async def samples(query: str, values: tuple[Any, ...] = ()) -> list[str]:
            cursor = await db.execute(query, values)
            return [str(row[0]) for row in await cursor.fetchall()]

        try:
            counts = {
                "sessions": await scalar("SELECT COUNT(*) FROM platform_sessions"),
                "events": await scalar("SELECT COUNT(*) FROM platform_events"),
                "observations": await scalar("SELECT COUNT(*) FROM platform_observations"),
                "trials": await scalar("SELECT COUNT(*) FROM platform_trials"),
                "followups": await scalar("SELECT COUNT(*) FROM platform_followups"),
                "enrollments": await scalar("SELECT COUNT(*) FROM platform_apit_enrollments"),
                "assessments": await scalar("SELECT COUNT(*) FROM platform_apit_assessments"),
                "apit_trials": await scalar("SELECT COUNT(*) FROM platform_apit_trials"),
                "worlds": await scalar("SELECT COUNT(*) FROM platform_worlds"),
                "world_revisions": await scalar(
                    "SELECT COUNT(*) FROM platform_world_revisions"
                ),
                "protocol_sessions": await scalar(
                    "SELECT COUNT(*) FROM platform_protocol_sessions"
                ),
                "registrations": await scalar("SELECT COUNT(*) FROM platform_apit_registrations"),
                "block_allocations": await scalar(
                    "SELECT COUNT(*) FROM platform_apit_block_allocations"
                ),
                "withdrawals": await scalar("SELECT COUNT(*) FROM platform_apit_withdrawals"),
                "protocol_reviews": await scalar(
                    "SELECT COUNT(*) FROM platform_protocol_reviews"
                ),
                "authored_protocols": await scalar(
                    "SELECT COUNT(*) FROM platform_authored_preparation_protocols"
                ),
                "preparation_authorizations": await scalar(
                    "SELECT COUNT(*) FROM platform_preparation_authorizations"
                ),
            }
            foreign_keys = [
                {"table": row[0], "rowid": row[1], "parent": row[2], "fkid": row[3]}
                for row in await (await db.execute("PRAGMA foreign_key_check")).fetchall()
            ]
            checks = (
                (
                    "orphan_trials",
                    "Answered or assigned trials without a session",
                    "SELECT t.session_id FROM platform_trials t LEFT JOIN platform_sessions s "
                    "ON s.session_id = t.session_id WHERE s.session_id IS NULL",
                ),
                (
                    "orphan_events",
                    "Events without a session",
                    "SELECT e.session_id FROM platform_events e LEFT JOIN platform_sessions s "
                    "ON s.session_id = e.session_id WHERE s.session_id IS NULL",
                ),
                (
                    "orphan_observations",
                    "Observations without a session",
                    "SELECT o.session_id FROM platform_observations o LEFT JOIN platform_sessions s "
                    "ON s.session_id = o.session_id WHERE s.session_id IS NULL",
                ),
                (
                    "orphan_followups",
                    "Follow-ups without a session",
                    "SELECT f.session_id FROM platform_followups f LEFT JOIN platform_sessions s "
                    "ON s.session_id = f.session_id WHERE s.session_id IS NULL",
                ),
                (
                    "orphan_assessments",
                    "APIT assessments without an enrollment",
                    "SELECT a.participant_id FROM platform_apit_assessments a "
                    "LEFT JOIN platform_apit_enrollments e ON e.participant_id = a.participant_id "
                    "WHERE e.participant_id IS NULL",
                ),
                (
                    "orphan_apit_trials",
                    "APIT trials without an enrollment",
                    "SELECT t.participant_id FROM platform_apit_trials t "
                    "LEFT JOIN platform_apit_enrollments e ON e.participant_id = t.participant_id "
                    "WHERE e.participant_id IS NULL",
                ),
                (
                    "orphan_apit_trial_sessions",
                    "APIT trials naming a missing platform session",
                    "SELECT t.trial_id FROM platform_apit_trials t "
                    "LEFT JOIN platform_sessions s ON s.session_id = t.session_id "
                    "WHERE t.session_id IS NOT NULL AND s.session_id IS NULL",
                ),
                (
                    "orphan_apit_assessment_sessions",
                    "APIT assessments naming a missing platform session",
                    "SELECT a.assessment_id FROM platform_apit_assessments a "
                    "LEFT JOIN platform_sessions s ON s.session_id = a.session_id "
                    "WHERE a.session_id IS NOT NULL AND s.session_id IS NULL",
                ),
                (
                    "orphan_protocol_sessions",
                    "Attached protocol sessions without a platform session",
                    "SELECT ps.session_id FROM platform_protocol_sessions ps "
                    "LEFT JOIN platform_sessions s ON s.session_id = ps.session_id "
                    "WHERE s.session_id IS NULL",
                ),
                (
                    "orphan_protocol_links",
                    "Attached protocol sessions without a registered design",
                    "SELECT ps.registration_id FROM platform_protocol_sessions ps "
                    "LEFT JOIN platform_protocols p "
                    "ON p.registration_id = ps.registration_id "
                    "AND p.user_id = ps.user_id "
                    "WHERE p.registration_id IS NULL",
                ),
                (
                    "orphan_world_revisions",
                    "World revisions without a saved world",
                    "SELECT r.revision_id FROM platform_world_revisions r "
                    "LEFT JOIN platform_worlds w ON w.world_id = r.world_id "
                    "WHERE w.world_id IS NULL",
                ),
            )
            issues = []
            for code, label, query in checks:
                count = await scalar(
                    "SELECT COUNT(*) FROM (" + query + ")"
                )
                if count:
                    issues.append(
                        {
                            "code": code,
                            "label": label,
                            "count": count,
                            "sample_ids": await samples(query + " LIMIT 10"),
                        }
                    )
            builtin_protocols = tuple(sorted(str(key) for key in hypnos.PROTOCOLS))
            protocol_marks = ",".join("?" for _ in builtin_protocols)
            orphan_queries = (
                (
                    "orphan_preparation_authorizations",
                    "Preparation authorizations without a known protocol",
                    "authorization_id",
                    f"""SELECT a.authorization_id
                        FROM platform_preparation_authorizations a
                        LEFT JOIN platform_authored_preparation_protocols p
                          ON p.protocol_id = a.protocol_id
                        WHERE p.protocol_id IS NULL
                          AND a.protocol_id NOT IN ({protocol_marks})""",
                ),
                (
                    "orphan_protocol_reviews",
                    "Protocol reviews without a known protocol",
                    "review_id",
                    f"""SELECT r.review_id
                        FROM platform_protocol_reviews r
                        LEFT JOIN platform_authored_preparation_protocols p
                          ON p.protocol_id = r.protocol_id
                        WHERE p.protocol_id IS NULL
                          AND r.protocol_id NOT IN ({protocol_marks})""",
                ),
            )
            for code, label, id_column, query in orphan_queries:
                count = await scalar("SELECT COUNT(*) FROM (" + query + ")", builtin_protocols)
                if count:
                    cursor = await db.execute(query + " LIMIT 10", builtin_protocols)
                    issues.append(
                        {
                            "code": code,
                            "label": label,
                            "count": count,
                            "sample_ids": [str(row[0]) for row in await cursor.fetchall()],
                        }
                    )
            cursor = await db.execute(
                """SELECT participant_id, experiment_id, protocol_version,
                          block_index, block_position, condition, allocation_method
                   FROM platform_apit_enrollments"""
            )
            enrollments = await cursor.fetchall()
            cursor = await db.execute(
                """SELECT experiment_id, protocol_version, block_index, order_json
                   FROM platform_apit_block_allocations"""
            )
            allocations = {
                (str(row[0]), str(row[1]), int(row[2])): row[3]
                for row in await cursor.fetchall()
            }
            allocation_mismatches: list[str] = []
            for row in enrollments:
                if str(row[6] or "derived_block_v1") != "sealed_block_v1":
                    continue
                key = (str(row[1]), str(row[2]), int(row[3]))
                try:
                    order = [str(item) for item in json.loads(allocations.get(key, "[]"))]
                except (TypeError, ValueError):
                    order = []
                position = int(row[4])
                if position < 0 or position >= len(order) or order[position] != str(row[5]):
                    allocation_mismatches.append(str(row[0]))
            from app.core.platform.apit import CONDITIONS

            expected_conditions = set(CONDITIONS)
            invalid_allocations: list[str] = []
            for (experiment_id, version, block_index), raw in allocations.items():
                try:
                    order = [str(item) for item in json.loads(raw)]
                except (TypeError, ValueError):
                    order = []
                if (
                    len(order) != len(expected_conditions)
                    or set(order) != expected_conditions
                    or len(set(order)) != len(order)
                ):
                    invalid_allocations.append(
                        f"{experiment_id}/{version}/{block_index}"
                    )
            if invalid_allocations:
                issues.append(
                    {
                        "code": "apit_allocation_order",
                        "label": "APIT block allocations that are not a complete condition permutation",
                        "count": len(invalid_allocations),
                        "sample_ids": invalid_allocations[:10],
                    }
                )
            if allocation_mismatches:
                issues.append(
                    {
                        "code": "apit_allocation_mismatch",
                        "label": "APIT conditions that do not match the sealed allocation",
                        "count": len(allocation_mismatches),
                        "sample_ids": allocation_mismatches[:10],
                    }
                )
            cursor = await db.execute(
                """SELECT withdrawal_id, experiment_id, protocol_version,
                          block_index, block_position
                   FROM platform_apit_withdrawals"""
            )
            invalid_withdrawals: list[str] = []
            for row in await cursor.fetchall():
                key = (str(row[1]), str(row[2]), int(row[3]))
                if key not in allocations:
                    continue
                try:
                    order = [str(item) for item in json.loads(allocations[key])]
                except (TypeError, ValueError):
                    order = []
                position = int(row[4])
                if position < 0 or position >= len(order):
                    invalid_withdrawals.append(str(row[0]))
            if invalid_withdrawals:
                issues.append(
                    {
                        "code": "apit_withdrawal_slot",
                        "label": "APIT withdrawals whose slot is outside the sealed allocation",
                        "count": len(invalid_withdrawals),
                        "sample_ids": invalid_withdrawals[:10],
                    }
                )
            from app.core.platform.contracts import SessionPhase

            known_phases = tuple(item.value for item in SessionPhase)
            phase_marks = ",".join("?" for _ in known_phases)
            invalid_phase_query = (
                "FROM platform_sessions WHERE phase NOT IN (" + phase_marks + ")"
            )
            invalid_phases = await scalar(
                "SELECT COUNT(*) " + invalid_phase_query, known_phases
            )
            if invalid_phases:
                issues.append(
                    {
                        "code": "invalid_phase",
                        "label": "Sessions with an unrecognized phase",
                        "count": invalid_phases,
                        "sample_ids": await samples(
                            "SELECT session_id " + invalid_phase_query + " LIMIT 10",
                            known_phases,
                        ),
                    }
                )
            return {
                "counts": counts,
                "foreign_key_violations": foreign_keys[:20],
                "issues": issues,
                "ok": not foreign_keys and not issues,
            }
        finally:
            await db.close()

    # ---------------------------------------------------------------- follow-ups
    async def list_followups(self, session_id: str) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_followups WHERE session_id = ? ORDER BY created_at",
                (session_id,),
            )
            return [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def complete_followup(
        self, followup_id: str, payload: dict[str, Any], completed_at: str
    ) -> None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT payload_json FROM platform_followups WHERE followup_id = ?",
                (followup_id,),
            )
            row = await cursor.fetchone()
            merged = _load(row["payload_json"], {}) if row is not None else {}
            merged.update(payload)
            await db.execute(
                """UPDATE platform_followups
                   SET status = 'completed', payload_json = ?, completed_at = ?
                   WHERE followup_id = ?""",
                (_dump(merged), completed_at, followup_id),
            )
            await db.commit()
        finally:
            await db.close()

    async def complete_followup_atomic(
        self,
        followup_id: str,
        session_id: str,
        *,
        payload: dict[str, Any],
        completed_at: str,
        observation: dict[str, Any],
        event: dict[str, Any],
    ) -> None:
        """Complete a follow-up, close the session, and record its evidence together."""
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                """SELECT payload_json, status FROM platform_followups
                   WHERE followup_id = ? AND session_id = ?""",
                (followup_id, session_id),
            )
            row = await cursor.fetchone()
            if row is None:
                await db.rollback()
                raise KeyError(followup_id)
            if row["status"] == "completed":
                await db.rollback()
                raise ValueError("follow-up already completed")
            merged = _load(row["payload_json"], {})
            merged.update(payload)
            await db.execute(
                """UPDATE platform_followups
                   SET status = 'completed', payload_json = ?, completed_at = ?
                   WHERE followup_id = ?""",
                (_dump(merged), completed_at, followup_id),
            )
            await db.execute(
                """INSERT INTO platform_observations
                   (observation_id, session_id, phase, kind, modality, source, quality,
                    authorization, uncertainty, value_json, provenance_json, recorded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    observation["observation_id"],
                    session_id,
                    observation["phase"],
                    observation["kind"],
                    observation["modality"],
                    observation["source"],
                    observation["quality"],
                    observation["authorization"],
                    observation["uncertainty"],
                    _dump(observation["value"]),
                    _dump(observation["provenance"]),
                    observation["recorded_at"],
                ),
            )
            seq_cursor = await db.execute(
                "SELECT last_seq FROM platform_sessions WHERE session_id = ?", (session_id,)
            )
            seq_row = await seq_cursor.fetchone()
            seq = int(seq_row["last_seq"]) + 1 if seq_row is not None else 1
            await db.execute(
                """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    session_id,
                    seq,
                    str(event["type"]),
                    str(event["phase"]),
                    _dump(event.get("payload") or {}),
                ),
            )
            await db.execute(
                """UPDATE platform_sessions
                   SET phase = ?, status = 'completed', completed_at = ?, last_seq = ?,
                       updated_at = datetime('now')
                   WHERE session_id = ?""",
                ("complete", completed_at, seq, session_id),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        finally:
            await db.close()

    async def update_followup_payload(self, followup_id: str, payload: dict[str, Any]) -> None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT payload_json FROM platform_followups WHERE followup_id = ?",
                (followup_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                return
            merged = _load(row["payload_json"], {})
            merged.update(payload)
            await db.execute(
                "UPDATE platform_followups SET payload_json = ? WHERE followup_id = ?",
                (_dump(merged), followup_id),
            )
            await db.commit()
        finally:
            await db.close()

    async def completed_followups(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT f.*, s.goal, s.workflow_id
                   FROM platform_followups f
                   JOIN platform_sessions s ON s.session_id = f.session_id
                   WHERE s.user_id = ? AND f.status = 'completed'
                   ORDER BY f.completed_at DESC LIMIT ?""",
                (user_id, max(1, min(limit, 100))),
            )
            return [
                {
                    "followup_id": row["followup_id"],
                    "session_id": row["session_id"],
                    "goal": row["goal"],
                    "workflow_id": row["workflow_id"],
                    "due_at": row["due_at"],
                    "completed_at": row["completed_at"],
                    "reflection": _load(row["payload_json"], {}),
                    "early": bool(_load(row["payload_json"], {}).get("early")),
                }
                for row in await cursor.fetchall()
            ]
        finally:
            await db.close()

    async def due_followups(self, user_id: str | None = None) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        query = """SELECT f.*, s.user_id, s.workflow_id, s.goal
                   FROM platform_followups f
                   JOIN platform_sessions s ON s.session_id = f.session_id
                   WHERE f.status = 'scheduled' AND f.due_at <= ?
                     AND s.status != 'cancelled'"""
        values: list[Any] = [now]
        if user_id:
            query += " AND s.user_id = ?"
            values.append(user_id)
        query += " ORDER BY f.due_at"
        db = await self._connect()
        try:
            cursor = await db.execute(query, values)
            return [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()


    # --------------------------------------------------------- custom scenarios
    async def create_custom_scenario(
        self,
        *,
        scenario_id: str,
        user_id: str,
        title: str,
        summary: str,
        default_world: str,
        stages: list[dict[str, Any]],
        characters: list[dict[str, Any]],
    ) -> dict[str, Any]:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_custom_scenarios
                   (scenario_id, user_id, title, summary, default_world, stages_json, characters_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    scenario_id,
                    user_id,
                    title,
                    summary,
                    default_world,
                    _dump(stages),
                    _dump(characters),
                ),
            )
            await db.commit()
            cursor = await db.execute(
                "SELECT * FROM platform_custom_scenarios WHERE scenario_id = ?",
                (scenario_id,),
            )
            row = await cursor.fetchone()
            return self._custom_scenario_row(row)
        finally:
            await db.close()

    async def get_custom_scenario(self, scenario_id: str) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_custom_scenarios WHERE scenario_id = ?",
                (scenario_id,),
            )
            return self._custom_scenario_row(await cursor.fetchone())
        finally:
            await db.close()

    async def list_custom_scenarios(self, user_id: str) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_custom_scenarios
                   WHERE user_id = ? ORDER BY created_at DESC""",
                (user_id,),
            )
            return [self._custom_scenario_row(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def count_sessions_for_scenario(self, scenario_id: str) -> int:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM platform_sessions WHERE scenario_id = ?",
                (scenario_id,),
            )
            row = await cursor.fetchone()
            return int(row[0]) if row else 0
        finally:
            await db.close()

    async def delete_custom_scenario(self, scenario_id: str, user_id: str) -> bool:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "DELETE FROM platform_custom_scenarios WHERE scenario_id = ? AND user_id = ?",
                (scenario_id, user_id),
            )
            await db.commit()
            return cursor.rowcount > 0
        finally:
            await db.close()

    async def list_all_custom_scenarios(self) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_custom_scenarios ORDER BY created_at"
            )
            return [self._custom_scenario_row(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    @staticmethod
    def _custom_scenario_row(row: aiosqlite.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        return {
            "scenario_id": item["scenario_id"],
            "user_id": item["user_id"],
            "title": item["title"],
            "summary": item["summary"],
            "default_world": item["default_world"],
            "stages": _load(item["stages_json"], []),
            "characters": _load(item["characters_json"], []),
            "created_at": item["created_at"],
            "source": "user_authored",
        }

    # ------------------------------------------------------------- local data
    async def list_all_session_ids(self) -> list[str]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT session_id FROM platform_sessions ORDER BY created_at"
            )
            return [row["session_id"] for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def create_protocol_review(self, record: dict[str, Any]) -> dict[str, Any]:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_protocol_reviews (
                    review_id, protocol_id, protocol_version, protocol_digest, reviewer_id,
                    reviewer_role, decision, scope, conditions, conflicts, reviewed_at, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record["review_id"],
                    record["protocol_id"],
                    record["protocol_version"],
                    record["protocol_digest"],
                    record["reviewer_id"],
                    record["reviewer_role"],
                    record["decision"],
                    record["scope"],
                    record["conditions"],
                    record["conflicts"],
                    record["reviewed_at"],
                    record["recorded_at"],
                ),
            )
            await db.commit()
            return record
        finally:
            await db.close()

    async def list_protocol_reviews(
        self, protocol_id: str | None = None
    ) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            if protocol_id is None:
                cursor = await db.execute(
                    "SELECT * FROM platform_protocol_reviews ORDER BY recorded_at DESC"
                )
            else:
                cursor = await db.execute(
                    """SELECT * FROM platform_protocol_reviews
                       WHERE protocol_id = ? ORDER BY recorded_at DESC""",
                    (protocol_id,),
                )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
        finally:
            await db.close()

    async def create_preparation_authorization(self, record: dict[str, Any]) -> dict[str, Any]:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_preparation_authorizations (
                    authorization_id, protocol_id, protocol_version, protocol_digest, decision,
                    scope, rationale, authorized_by, review_ids_json, attestation, decided_at,
                    recorded_at, signature_json, signature_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record["authorization_id"],
                    record["protocol_id"],
                    record["protocol_version"],
                    record["protocol_digest"],
                    record["decision"],
                    record["scope"],
                    record["rationale"],
                    record["authorized_by"],
                    _dump(record["review_ids"]),
                    int(bool(record["attestation"])),
                    record["decided_at"],
                    record["recorded_at"],
                    _dump(record["signature"]) if record.get("signature") else None,
                    record.get("signature_status", "unsigned_no_key"),
                ),
            )
            await db.commit()
            return record
        finally:
            await db.close()

    async def list_preparation_authorizations(
        self, protocol_id: str | None = None
    ) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            if protocol_id is None:
                cursor = await db.execute(
                    "SELECT * FROM platform_preparation_authorizations "
                    "ORDER BY recorded_at DESC"
                )
            else:
                cursor = await db.execute(
                    """SELECT * FROM platform_preparation_authorizations
                       WHERE protocol_id = ? ORDER BY recorded_at DESC""",
                    (protocol_id,),
                )
            rows = await cursor.fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item["review_ids"] = _load(item["review_ids_json"], [])
                item["signature"] = _load(item.get("signature_json"), None)
                result.append(item)
            return result
        finally:
            await db.close()

    async def get_preparation_authorization(
        self, authorization_id: str
    ) -> dict[str, Any] | None:
        rows = await self.list_preparation_authorizations()
        return next(
            (row for row in rows if row["authorization_id"] == authorization_id), None
        )

    async def insert_authored_preparation_protocol(
        self, record: dict[str, Any]
    ) -> dict[str, Any]:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT OR IGNORE INTO platform_authored_preparation_protocols (
                    protocol_id, digest, content_class, title, protocol_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    record["protocol_id"],
                    record["digest"],
                    record["content_class"],
                    record["title"],
                    record["protocol_json"],
                    record["created_at"],
                ),
            )
            await db.commit()
            cursor = await db.execute(
                "SELECT * FROM platform_authored_preparation_protocols WHERE protocol_id = ?",
                (record["protocol_id"],),
            )
            row = await cursor.fetchone()
            return dict(row) if row else record
        finally:
            await db.close()

    async def list_authored_preparation_protocols(self) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_authored_preparation_protocols
                   ORDER BY created_at, protocol_id"""
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
        finally:
            await db.close()

    async def create_apit_registration(self, record: dict[str, Any]) -> dict[str, Any]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """INSERT INTO platform_apit_registrations (
                    registration_id, experiment_id, protocol_version, protocol_digest,
                    plan_version, plan_json, plan_digest, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING""",
                (
                    record["registration_id"],
                    record["experiment_id"],
                    record["protocol_version"],
                    record["protocol_digest"],
                    record["plan_version"],
                    record["plan_json"],
                    record["plan_digest"],
                    record.get("note", ""),
                    record["created_at"],
                ),
            )
            await db.commit()
            return record if cursor.rowcount > 0 else None
        finally:
            await db.close()

    async def get_apit_registration(
        self, experiment_id: str, protocol_version: str
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_apit_registrations
                   WHERE experiment_id = ? AND protocol_version = ?""",
                (experiment_id, protocol_version),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None
        finally:
            await db.close()

    async def list_apit_registrations(self) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                "SELECT * FROM platform_apit_registrations ORDER BY created_at DESC"
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
        finally:
            await db.close()

    async def data_counts(self) -> dict[str, int]:
        db = await self._connect()
        try:
            return await _table_counts(db)
        finally:
            await db.close()

    async def create_protocol(self, record: dict[str, Any]) -> dict[str, Any]:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_protocols (
                       registration_id, user_id, title, contrast, primary_dimension,
                       sessions_per_arm, retention_days, seed, plan_json, content_digest, created_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record["registration_id"],
                    record["user_id"],
                    record["title"],
                    record["contrast"],
                    record["primary_dimension"],
                    record["sessions_per_arm"],
                    record["retention_days"],
                    record["seed"],
                    _dump(record["plan"]),
                    record["content_digest"],
                    record["created_at"],
                ),
            )
            await db.commit()
            cursor = await db.execute(
                "SELECT * FROM platform_protocols WHERE registration_id = ?",
                (record["registration_id"],),
            )
            return self._protocol_row(await cursor.fetchone()) or {}
        finally:
            await db.close()

    async def list_protocols(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT * FROM platform_protocols WHERE user_id = ?
                   ORDER BY created_at DESC LIMIT ?""",
                (user_id, max(1, min(limit, 100))),
            )
            return [
                item
                for row in await cursor.fetchall()
                if (item := self._protocol_row(row)) is not None
            ]
        finally:
            await db.close()

    async def get_protocol(
        self, registration_id: str, user_id: str | None = None
    ) -> dict[str, Any] | None:
        db = await self._connect()
        try:
            if user_id is None:
                cursor = await db.execute(
                    "SELECT * FROM platform_protocols WHERE registration_id = ?",
                    (registration_id,),
                )
            else:
                cursor = await db.execute(
                    """SELECT * FROM platform_protocols
                       WHERE registration_id = ? AND user_id = ?""",
                    (registration_id, user_id),
                )
            return self._protocol_row(await cursor.fetchone())
        finally:
            await db.close()

    async def list_all_protocols(self) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute("SELECT * FROM platform_protocols ORDER BY created_at")
            return [
                item
                for row in await cursor.fetchall()
                if (item := self._protocol_row(row)) is not None
            ]
        finally:
            await db.close()

    async def delete_protocol(self, registration_id: str, user_id: str) -> bool:
        db = await self._connect()
        try:
            await db.execute(
                """DELETE FROM platform_protocol_sessions
                   WHERE registration_id = ? AND user_id = ?""",
                (registration_id, user_id),
            )
            cursor = await db.execute(
                """DELETE FROM platform_protocols
                   WHERE registration_id = ? AND user_id = ?""",
                (registration_id, user_id),
            )
            await db.commit()
            return cursor.rowcount > 0
        finally:
            await db.close()

    async def attach_protocol_session(self, record: dict[str, Any]) -> dict[str, Any]:
        db = await self._connect()
        try:
            await db.execute(
                """INSERT INTO platform_protocol_sessions (
                       registration_id, user_id, slot_index, arm, session_id, dimension,
                       score, target_trials, linked_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record["registration_id"],
                    record["user_id"],
                    record["slot_index"],
                    record["arm"],
                    record["session_id"],
                    record["dimension"],
                    record["score"],
                    record["target_trials"],
                    record["linked_at"],
                ),
            )
            await db.commit()
        except aiosqlite.IntegrityError as exc:
            raise ValueError("protocol slot or session is already attached") from exc
        finally:
            await db.close()
        return record

    async def list_protocol_sessions(
        self, registration_id: str, user_id: str
    ) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT registration_id, user_id, slot_index, arm, session_id, dimension,
                          score, target_trials, linked_at
                   FROM platform_protocol_sessions
                   WHERE registration_id = ? AND user_id = ?
                   ORDER BY slot_index""",
                (registration_id, user_id),
            )
            return [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def list_all_protocol_sessions(self) -> list[dict[str, Any]]:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """SELECT registration_id, user_id, slot_index, arm, session_id, dimension,
                          score, target_trials, linked_at
                   FROM platform_protocol_sessions
                   ORDER BY registration_id, slot_index"""
            )
            return [dict(row) for row in await cursor.fetchall()]
        finally:
            await db.close()

    async def delete_protocol_session(
        self, registration_id: str, user_id: str, slot_index: int
    ) -> bool:
        db = await self._connect()
        try:
            cursor = await db.execute(
                """DELETE FROM platform_protocol_sessions
                   WHERE registration_id = ? AND user_id = ? AND slot_index = ?""",
                (registration_id, user_id, slot_index),
            )
            await db.commit()
            return cursor.rowcount > 0
        finally:
            await db.close()

    async def delete_user_data(self, user_id: str) -> dict[str, int]:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            counts: dict[str, int] = {}
            for key, table, column in (
                ("sessions", "platform_sessions", "user_id"),
                ("custom_scenarios", "platform_custom_scenarios", "user_id"),
                ("saved_worlds", "platform_worlds", "user_id"),
                ("registered_protocols", "platform_protocols", "user_id"),
                ("protocol_sessions", "platform_protocol_sessions", "user_id"),
                ("protocol_reviews", "platform_protocol_reviews", "reviewer_id"),
            ):
                cursor = await db.execute(
                    f"SELECT COUNT(*) AS total FROM {table} WHERE {column} = ?", (user_id,)
                )
                row = await cursor.fetchone()
                counts[key] = int(row["total"])
            for key, table in (
                ("events", "platform_events"),
                ("observations", "platform_observations"),
                ("trials", "platform_trials"),
                ("followups", "platform_followups"),
            ):
                cursor = await db.execute(
                    f"""SELECT COUNT(*) AS total FROM {table}
                        WHERE session_id IN (
                            SELECT session_id FROM platform_sessions WHERE user_id = ?
                        )""",
                    (user_id,),
                )
                row = await cursor.fetchone()
                counts[key] = int(row["total"])
            cursor = await db.execute(
                """SELECT COUNT(*) AS total FROM platform_world_revisions
                   WHERE world_id IN (
                       SELECT world_id FROM platform_worlds WHERE user_id = ?
                   )""",
                (user_id,),
            )
            row = await cursor.fetchone()
            counts["world_revisions"] = int(row["total"])
            cursor = await db.execute(
                """SELECT COUNT(*) AS total FROM platform_preparation_authorizations
                   WHERE authorized_by = ?""",
                (user_id,),
            )
            row = await cursor.fetchone()
            counts["preparation_authorizations"] = int(row["total"])
            await db.execute(
                "DELETE FROM platform_custom_scenarios WHERE user_id = ?", (user_id,)
            )
            await db.execute(
                """DELETE FROM platform_world_revisions
                   WHERE world_id IN (
                       SELECT world_id FROM platform_worlds WHERE user_id = ?
                   )""",
                (user_id,),
            )
            await db.execute("DELETE FROM platform_worlds WHERE user_id = ?", (user_id,))
            await db.execute(
                "DELETE FROM platform_protocol_sessions WHERE user_id = ?", (user_id,)
            )
            await db.execute("DELETE FROM platform_protocols WHERE user_id = ?", (user_id,))
            await db.execute(
                "DELETE FROM platform_protocol_reviews WHERE reviewer_id = ?", (user_id,)
            )
            await db.execute(
                "DELETE FROM platform_preparation_authorizations WHERE authorized_by = ?",
                (user_id,),
            )
            await db.execute(
                """UPDATE platform_apit_assessments SET session_id = NULL
                   WHERE session_id IN (
                       SELECT session_id FROM platform_sessions WHERE user_id = ?
                   )""",
                (user_id,),
            )
            await db.execute(
                """UPDATE platform_apit_trials SET session_id = NULL
                   WHERE session_id IN (
                       SELECT session_id FROM platform_sessions WHERE user_id = ?
                   )""",
                (user_id,),
            )
            await db.execute("DELETE FROM platform_sessions WHERE user_id = ?", (user_id,))
            await db.commit()
            await db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            return counts
        except BaseException:
            await db.rollback()
            raise
        finally:
            await db.close()

    async def delete_all_data(self) -> dict[str, int]:
        db = await self._connect()
        try:
            await db.execute("BEGIN IMMEDIATE")
            deleted = await _table_counts(db)
            await db.execute("DELETE FROM platform_preparation_authorizations")
            await db.execute("DELETE FROM platform_authored_preparation_protocols")
            await db.execute("DELETE FROM platform_apit_block_allocations")
            await db.execute("DELETE FROM platform_apit_trials")
            await db.execute("DELETE FROM platform_apit_assessments")
            await db.execute("DELETE FROM platform_apit_enrollments")
            await db.execute("DELETE FROM platform_apit_withdrawals")
            await db.execute("DELETE FROM platform_custom_scenarios")
            await db.execute("DELETE FROM platform_protocol_sessions")
            await db.execute("DELETE FROM platform_protocols")
            await db.execute("DELETE FROM platform_protocol_reviews")
            await db.execute("DELETE FROM platform_apit_registrations")
            await db.execute("DELETE FROM platform_world_revisions")
            await db.execute("DELETE FROM platform_worlds")
            await db.execute("DELETE FROM platform_sessions")
            await db.commit()
            await db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            return deleted
        except BaseException:
            await db.rollback()
            raise
        finally:
            await db.close()


def retention_due(hours: int, now: datetime | None = None) -> str | None:
    if hours <= 0:
        return None
    base = now or datetime.now(timezone.utc)
    return (base + timedelta(hours=hours)).isoformat().replace("+00:00", "Z")


platform_store = PlatformStore()
