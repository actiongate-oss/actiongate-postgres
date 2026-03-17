"""PostgreSQL store for AuditGate."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from psycopg.types.json import Jsonb

from ._pool import AsyncConnectionManager, ConnectionManager, advisory_lock_id

if TYPE_CHECKING:
    from auditgate.core import AuditEntry, Trail
    from auditgate.store import QueryFilter

_TABLE = "auditgate_entries"
_LOCK_NS = "auditgate"

_SEV_RANK: dict[str, int] = {
    "DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3, "CRITICAL": 4,
}
_ALL_SEVS = list(_SEV_RANK.keys())


def _trail_lock_id(trail: Trail) -> int:
    return advisory_lock_id(_LOCK_NS, trail.namespace, trail.source, trail.principal)


def _insert_params(entry: AuditEntry) -> tuple[str, tuple[Any, ...]]:
    """Build INSERT statement and params for an audit entry."""
    sql = (
        f"INSERT INTO {_TABLE}"
        " (namespace, source, principal, ts, wall_ts, verdict, severity,"
        "  gate_type, gate_identity, recorded_by, reason, detail,"
        "  entry_hash, prev_hash, sequence)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
    )
    params = (
        entry.trail.namespace, entry.trail.source, entry.trail.principal,
        entry.ts, entry.wall_ts,
        entry.verdict.name, entry.severity.name,
        entry.gate_type, entry.gate_identity, entry.recorded_by,
        entry.reason, Jsonb(entry.detail),
        entry.entry_hash, entry.prev_hash, entry.sequence,
    )
    return sql, params


def _build_query(filt: QueryFilter) -> tuple[str, list[Any]]:
    """Build SELECT with WHERE clause from QueryFilter."""
    conditions: list[str] = []
    params: list[Any] = []

    if filt.trail is not None:
        conditions.append("namespace = %s AND source = %s AND principal = %s")
        params.extend([filt.trail.namespace, filt.trail.source, filt.trail.principal])
    if filt.verdict is not None:
        conditions.append("verdict = %s")
        params.append(filt.verdict.name)
    if filt.min_severity is not None:
        min_rank = _SEV_RANK.get(filt.min_severity.name, 0)
        valid = [s for s, r in _SEV_RANK.items() if r >= min_rank]
        placeholders = ", ".join(["%s"] * len(valid))
        conditions.append(f"severity IN ({placeholders})")
        params.extend(valid)
    if filt.after_ts is not None:
        conditions.append("ts >= %s")
        params.append(filt.after_ts)
    if filt.before_ts is not None:
        conditions.append("ts <= %s")
        params.append(filt.before_ts)
    if filt.gate_type is not None:
        conditions.append("gate_type = %s")
        params.append(filt.gate_type)

    where = " AND ".join(conditions) if conditions else "TRUE"
    sql = f"SELECT * FROM {_TABLE} WHERE {where} ORDER BY ts, sequence"

    if filt.limit is not None:
        sql += " LIMIT %s OFFSET %s"
        params.extend([filt.limit, filt.offset])
    elif filt.offset > 0:
        sql += " OFFSET %s"
        params.append(filt.offset)

    return sql, params


def _row_to_entry(row: Any) -> AuditEntry:
    """Convert a database row to an AuditEntry."""
    from auditgate.core import AuditEntry as AuditEntryClass
    from auditgate.core import Severity as SeverityEnum
    from auditgate.core import Trail as TrailClass
    from auditgate.core import Verdict as VerdictEnum

    return AuditEntryClass(
        trail=TrailClass(namespace=row[1], source=row[2], principal=row[3]),
        ts=float(row[4]),
        wall_ts=str(row[5]),
        verdict=VerdictEnum[row[6]],
        severity=SeverityEnum[row[7]],
        gate_type=str(row[8]),
        gate_identity=str(row[9]),
        recorded_by=str(row[10]),
        reason=row[11],
        detail=row[12] if row[12] is not None else {},
        entry_hash=row[13],
        prev_hash=row[14],
        sequence=int(row[15]),
    )


class AuditGatePostgresStore:
    """PostgreSQL-backed store for AuditGate audit trails."""

    __slots__ = ("_mgr",)

    def __init__(self, manager: ConnectionManager) -> None:
        self._mgr = manager

    def append(self, entry: AuditEntry) -> None:
        lock_id = _trail_lock_id(entry.trail)
        sql, params = _insert_params(entry)
        with self._mgr.pool.connection() as conn:
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (lock_id,))
                conn.execute(sql, params)

    def query(self, filter: QueryFilter) -> Sequence[AuditEntry]:
        sql, params = _build_query(filter)
        with self._mgr.pool.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_row_to_entry(r) for r in rows]

    def last_entry(self, trail: Trail) -> AuditEntry | None:
        with self._mgr.pool.connection() as conn:
            row = conn.execute(
                f"SELECT * FROM {_TABLE}"
                " WHERE namespace = %s AND source = %s AND principal = %s"
                " ORDER BY sequence DESC LIMIT 1",
                (trail.namespace, trail.source, trail.principal),
            ).fetchone()
        return _row_to_entry(row) if row is not None else None

    def count(self, trail: Trail) -> int:
        with self._mgr.pool.connection() as conn:
            row = conn.execute(
                f"SELECT COUNT(*) FROM {_TABLE}"
                " WHERE namespace = %s AND source = %s AND principal = %s",
                (trail.namespace, trail.source, trail.principal),
            ).fetchone()
            assert row is not None
            return int(row[0])

    def prune(self, trail: Trail, before_ts: float) -> int:
        with self._mgr.pool.connection() as conn:
            cur = conn.execute(
                f"DELETE FROM {_TABLE}"
                " WHERE namespace = %s AND source = %s AND principal = %s"
                " AND ts < %s",
                (trail.namespace, trail.source, trail.principal, before_ts),
            )
            return cur.rowcount if cur.rowcount else 0

    def clear(self, trail: Trail) -> None:
        with self._mgr.pool.connection() as conn:
            conn.execute(
                f"DELETE FROM {_TABLE}"
                " WHERE namespace = %s AND source = %s AND principal = %s",
                (trail.namespace, trail.source, trail.principal),
            )

    def clear_all(self) -> None:
        with self._mgr.pool.connection() as conn:
            conn.execute(f"TRUNCATE {_TABLE}")


class AsyncAuditGatePostgresStore:
    """Async PostgreSQL-backed store for AuditGate audit trails."""

    __slots__ = ("_mgr",)

    def __init__(self, manager: AsyncConnectionManager) -> None:
        self._mgr = manager

    async def append(self, entry: AuditEntry) -> None:
        lock_id = _trail_lock_id(entry.trail)
        sql, params = _insert_params(entry)
        async with self._mgr.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(%s)", (lock_id,))
                await conn.execute(sql, params)

    async def query(self, filter: QueryFilter) -> Sequence[AuditEntry]:
        sql, params = _build_query(filter)
        async with self._mgr.pool.connection() as conn:
            cur = await conn.execute(sql, params)
            rows = await cur.fetchall()
        return [_row_to_entry(r) for r in rows]

    async def last_entry(self, trail: Trail) -> AuditEntry | None:
        async with self._mgr.pool.connection() as conn:
            cur = await conn.execute(
                f"SELECT * FROM {_TABLE}"
                " WHERE namespace = %s AND source = %s AND principal = %s"
                " ORDER BY sequence DESC LIMIT 1",
                (trail.namespace, trail.source, trail.principal),
            )
            row = await cur.fetchone()
        return _row_to_entry(row) if row is not None else None

    async def count(self, trail: Trail) -> int:
        async with self._mgr.pool.connection() as conn:
            cur = await conn.execute(
                f"SELECT COUNT(*) FROM {_TABLE}"
                " WHERE namespace = %s AND source = %s AND principal = %s",
                (trail.namespace, trail.source, trail.principal),
            )
            row = await cur.fetchone()
            assert row is not None
            return int(row[0])

    async def prune(self, trail: Trail, before_ts: float) -> int:
        async with self._mgr.pool.connection() as conn:
            cur = await conn.execute(
                f"DELETE FROM {_TABLE}"
                " WHERE namespace = %s AND source = %s AND principal = %s"
                " AND ts < %s",
                (trail.namespace, trail.source, trail.principal, before_ts),
            )
            return cur.rowcount if cur.rowcount else 0

    async def clear(self, trail: Trail) -> None:
        async with self._mgr.pool.connection() as conn:
            await conn.execute(
                f"DELETE FROM {_TABLE}"
                " WHERE namespace = %s AND source = %s AND principal = %s",
                (trail.namespace, trail.source, trail.principal),
            )

    async def clear_all(self) -> None:
        async with self._mgr.pool.connection() as conn:
            await conn.execute(f"TRUNCATE {_TABLE}")
