"""PostgreSQL store for ActionGate."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import psycopg

from ._pool import AsyncConnectionManager, ConnectionManager, advisory_lock_id

if TYPE_CHECKING:
    from actiongate.core import Gate, Policy

_TABLE = "actiongate_calls"
_LOCK_NS = "actiongate"


def _where_clause(
    gate: Gate, policy: Policy, now: float
) -> tuple[str, list[Any]]:
    """Build WHERE clause filtering by gate identity and window."""
    params: list[Any] = [gate.namespace, gate.action, gate.principal]
    clause = "namespace = %s AND action = %s AND principal = %s"
    if policy.window is not None:
        clause += " AND ts >= %s"
        params.append(now - policy.window)
    return clause, params


class ActionGatePostgresStore:
    """PostgreSQL-backed store for ActionGate rate limiting."""

    __slots__ = ("_mgr",)

    def __init__(self, manager: ConnectionManager) -> None:
        self._mgr = manager

    def check_and_reserve(
        self, gate: Gate, now: float, policy: Policy
    ) -> tuple[int, bool, float | None]:
        lock_id = advisory_lock_id(
            _LOCK_NS, gate.namespace, gate.action, gate.principal
        )
        with self._mgr.pool.connection() as conn:
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (lock_id,))
                return _do_check(conn, gate, now, policy)

    def clear(self, gate: Gate) -> None:
        with self._mgr.pool.connection() as conn:
            conn.execute(
                f"DELETE FROM {_TABLE}"
                " WHERE namespace = %s AND action = %s AND principal = %s",
                (gate.namespace, gate.action, gate.principal),
            )

    def clear_all(self) -> None:
        with self._mgr.pool.connection() as conn:
            conn.execute(f"TRUNCATE {_TABLE}")


class AsyncActionGatePostgresStore:
    """Async PostgreSQL-backed store for ActionGate rate limiting."""

    __slots__ = ("_mgr",)

    def __init__(self, manager: AsyncConnectionManager) -> None:
        self._mgr = manager

    async def check_and_reserve(
        self, gate: Gate, now: float, policy: Policy
    ) -> tuple[int, bool, float | None]:
        lock_id = advisory_lock_id(
            _LOCK_NS, gate.namespace, gate.action, gate.principal
        )
        async with self._mgr.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(%s)", (lock_id,))
                return await _async_do_check(conn, gate, now, policy)

    async def clear(self, gate: Gate) -> None:
        async with self._mgr.pool.connection() as conn:
            await conn.execute(
                f"DELETE FROM {_TABLE}"
                " WHERE namespace = %s AND action = %s AND principal = %s",
                (gate.namespace, gate.action, gate.principal),
            )

    async def clear_all(self) -> None:
        async with self._mgr.pool.connection() as conn:
            await conn.execute(f"TRUNCATE {_TABLE}")


def _do_check(
    conn: psycopg.Connection[Any],
    gate: Gate,
    now: float,
    policy: Policy,
) -> tuple[int, bool, float | None]:
    """Core check-and-reserve logic (within advisory lock)."""
    where, params = _where_clause(gate, policy, now)
    row = conn.execute(
        f"SELECT COUNT(*), MAX(ts) FROM {_TABLE} WHERE {where}", params
    ).fetchone()
    assert row is not None
    count: int = int(row[0])
    last_ts: float | None = float(row[1]) if row[1] is not None else None
    last_age = (now - last_ts) if last_ts is not None else None

    if policy.cooldown > 0 and last_age is not None and last_age < policy.cooldown:
        return count, False, last_age
    if count >= policy.max_calls:
        return count, False, last_age

    conn.execute(
        f"INSERT INTO {_TABLE} (namespace, action, principal, ts)"
        " VALUES (%s, %s, %s, %s)",
        (gate.namespace, gate.action, gate.principal, now),
    )
    return count + 1, True, last_age


async def _async_do_check(
    conn: psycopg.AsyncConnection[Any],
    gate: Gate,
    now: float,
    policy: Policy,
) -> tuple[int, bool, float | None]:
    """Async core check-and-reserve logic (within advisory lock)."""
    where, params = _where_clause(gate, policy, now)
    cur = await conn.execute(
        f"SELECT COUNT(*), MAX(ts) FROM {_TABLE} WHERE {where}", params
    )
    row = await cur.fetchone()
    assert row is not None
    count: int = int(row[0])
    last_ts: float | None = float(row[1]) if row[1] is not None else None
    last_age = (now - last_ts) if last_ts is not None else None

    if policy.cooldown > 0 and last_age is not None and last_age < policy.cooldown:
        return count, False, last_age
    if count >= policy.max_calls:
        return count, False, last_age

    await conn.execute(
        f"INSERT INTO {_TABLE} (namespace, action, principal, ts)"
        " VALUES (%s, %s, %s, %s)",
        (gate.namespace, gate.action, gate.principal, now),
    )
    return count + 1, True, last_age
