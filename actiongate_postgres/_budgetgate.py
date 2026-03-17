"""PostgreSQL store for BudgetGate."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import psycopg

from ._pool import AsyncConnectionManager, ConnectionManager, advisory_lock_id

if TYPE_CHECKING:
    from budgetgate.core import Budget, Ledger

_SPEND = "budgetgate_spend"
_RES = "budgetgate_reservations"
_LOCK_NS = "budgetgate"


def _lock_id(ledger: Ledger) -> int:
    return advisory_lock_id(_LOCK_NS, ledger.namespace, ledger.resource, ledger.principal)


def _sum_sql(
    table: str, ns_col: str, id_col: str, ledger: Ledger, now: float, window: float | None
) -> tuple[str, list[Any]]:
    """Build COALESCE(SUM(amount), 0) query with optional window filter."""
    params: list[Any] = [ledger.namespace, ledger.resource, ledger.principal]
    where = f"namespace = %s AND {id_col} = %s AND principal = %s"
    if window is not None:
        where += " AND ts >= %s"
        params.append(now - window)
    return f"SELECT COALESCE(SUM(amount), 0) FROM {table} WHERE {where}", params


def _totals(
    conn: psycopg.Connection[Any], ledger: Ledger, now: float, window: float | None
) -> tuple[Decimal, Decimal]:
    """Return (committed, reserved) spend within window."""
    sql_c, p_c = _sum_sql(_SPEND, "namespace", "resource", ledger, now, window)
    row_c = conn.execute(sql_c, p_c).fetchone()
    assert row_c is not None
    committed = Decimal(str(row_c[0]))

    sql_r, p_r = _sum_sql(_RES, "namespace", "resource", ledger, now, window)
    row_r = conn.execute(sql_r, p_r).fetchone()
    assert row_r is not None
    reserved = Decimal(str(row_r[0]))
    return committed, reserved


async def _async_totals(
    conn: psycopg.AsyncConnection[Any], ledger: Ledger, now: float, window: float | None
) -> tuple[Decimal, Decimal]:
    """Async version of _totals."""
    sql_c, p_c = _sum_sql(_SPEND, "namespace", "resource", ledger, now, window)
    cur_c = await conn.execute(sql_c, p_c)
    row_c = await cur_c.fetchone()
    assert row_c is not None
    committed = Decimal(str(row_c[0]))

    sql_r, p_r = _sum_sql(_RES, "namespace", "resource", ledger, now, window)
    cur_r = await conn.execute(sql_r, p_r)
    row_r = await cur_r.fetchone()
    assert row_r is not None
    reserved = Decimal(str(row_r[0]))
    return committed, reserved


class BudgetGatePostgresStore:
    """PostgreSQL-backed store for BudgetGate spend tracking."""

    __slots__ = ("_mgr",)

    def __init__(self, manager: ConnectionManager) -> None:
        self._mgr = manager

    def check_and_reserve(
        self, ledger: Ledger, now: float, amount: Decimal, budget: Budget
    ) -> tuple[Decimal, bool]:
        with self._mgr.pool.connection() as conn:
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_id(ledger),))
                committed, reserved = _totals(conn, ledger, now, budget.window)
                current = committed + reserved
                if current + amount > budget.max_spend:
                    return current, False
                conn.execute(
                    f"INSERT INTO {_SPEND} (namespace, resource, principal, ts, amount)"
                    " VALUES (%s, %s, %s, %s, %s)",
                    (ledger.namespace, ledger.resource, ledger.principal, now, amount),
                )
                return current + amount, True

    def reserve(
        self, ledger: Ledger, now: float, amount: Decimal, budget: Budget
    ) -> tuple[str | None, Decimal]:
        with self._mgr.pool.connection() as conn:
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_id(ledger),))
                committed, reserved = _totals(conn, ledger, now, budget.window)
                current = committed + reserved
                if current + amount > budget.max_spend:
                    return None, current
                res_id = uuid4().hex
                conn.execute(
                    f"INSERT INTO {_RES} (id, namespace, resource, principal, ts, amount)"
                    " VALUES (%s, %s, %s, %s, %s, %s)",
                    (res_id, ledger.namespace, ledger.resource, ledger.principal, now, amount),
                )
                return res_id, current + amount

    def commit(self, reservation_id: str, actual: Decimal) -> None:
        with self._mgr.pool.connection() as conn:
            with conn.transaction():
                row = conn.execute(
                    f"SELECT namespace, resource, principal, ts FROM {_RES}"
                    " WHERE id = %s FOR UPDATE",
                    (reservation_id,),
                ).fetchone()
                if row is None:
                    raise KeyError(f"Reservation not found: {reservation_id}")
                ns, resource, principal, ts = row[0], row[1], row[2], row[3]
                conn.execute(f"DELETE FROM {_RES} WHERE id = %s", (reservation_id,))
                conn.execute(
                    f"INSERT INTO {_SPEND} (namespace, resource, principal, ts, amount)"
                    " VALUES (%s, %s, %s, %s, %s)",
                    (ns, resource, principal, ts, actual),
                )

    def release(self, reservation_id: str) -> None:
        with self._mgr.pool.connection() as conn:
            cur = conn.execute(f"DELETE FROM {_RES} WHERE id = %s", (reservation_id,))
            if cur.rowcount == 0:
                raise KeyError(f"Reservation not found: {reservation_id}")

    def get_spend(
        self, ledger: Ledger, now: float, window: float | None
    ) -> Decimal:
        with self._mgr.pool.connection() as conn:
            committed, reserved = _totals(conn, ledger, now, window)
            return committed + reserved

    def clear(self, ledger: Ledger) -> None:
        with self._mgr.pool.connection() as conn:
            with conn.transaction():
                params = (ledger.namespace, ledger.resource, ledger.principal)
                w = "namespace = %s AND resource = %s AND principal = %s"
                conn.execute(f"DELETE FROM {_SPEND} WHERE {w}", params)
                conn.execute(f"DELETE FROM {_RES} WHERE {w}", params)

    def clear_all(self) -> None:
        with self._mgr.pool.connection() as conn:
            with conn.transaction():
                conn.execute(f"TRUNCATE {_SPEND}, {_RES}")


class AsyncBudgetGatePostgresStore:
    """Async PostgreSQL-backed store for BudgetGate spend tracking."""

    __slots__ = ("_mgr",)

    def __init__(self, manager: AsyncConnectionManager) -> None:
        self._mgr = manager

    async def check_and_reserve(
        self, ledger: Ledger, now: float, amount: Decimal, budget: Budget
    ) -> tuple[Decimal, bool]:
        async with self._mgr.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_id(ledger),))
                committed, reserved = await _async_totals(conn, ledger, now, budget.window)
                current = committed + reserved
                if current + amount > budget.max_spend:
                    return current, False
                await conn.execute(
                    f"INSERT INTO {_SPEND} (namespace, resource, principal, ts, amount)"
                    " VALUES (%s, %s, %s, %s, %s)",
                    (ledger.namespace, ledger.resource, ledger.principal, now, amount),
                )
                return current + amount, True

    async def reserve(
        self, ledger: Ledger, now: float, amount: Decimal, budget: Budget
    ) -> tuple[str | None, Decimal]:
        async with self._mgr.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_id(ledger),))
                committed, reserved = await _async_totals(conn, ledger, now, budget.window)
                current = committed + reserved
                if current + amount > budget.max_spend:
                    return None, current
                res_id = uuid4().hex
                await conn.execute(
                    f"INSERT INTO {_RES} (id, namespace, resource, principal, ts, amount)"
                    " VALUES (%s, %s, %s, %s, %s, %s)",
                    (res_id, ledger.namespace, ledger.resource, ledger.principal, now, amount),
                )
                return res_id, current + amount

    async def commit(self, reservation_id: str, actual: Decimal) -> None:
        async with self._mgr.pool.connection() as conn:
            async with conn.transaction():
                cur = await conn.execute(
                    f"SELECT namespace, resource, principal, ts FROM {_RES}"
                    " WHERE id = %s FOR UPDATE",
                    (reservation_id,),
                )
                row = await cur.fetchone()
                if row is None:
                    raise KeyError(f"Reservation not found: {reservation_id}")
                ns, resource, principal, ts = row[0], row[1], row[2], row[3]
                await conn.execute(f"DELETE FROM {_RES} WHERE id = %s", (reservation_id,))
                await conn.execute(
                    f"INSERT INTO {_SPEND} (namespace, resource, principal, ts, amount)"
                    " VALUES (%s, %s, %s, %s, %s)",
                    (ns, resource, principal, ts, actual),
                )

    async def release(self, reservation_id: str) -> None:
        async with self._mgr.pool.connection() as conn:
            cur = await conn.execute(
                f"DELETE FROM {_RES} WHERE id = %s", (reservation_id,)
            )
            if cur.rowcount == 0:
                raise KeyError(f"Reservation not found: {reservation_id}")

    async def get_spend(
        self, ledger: Ledger, now: float, window: float | None
    ) -> Decimal:
        async with self._mgr.pool.connection() as conn:
            committed, reserved = await _async_totals(conn, ledger, now, window)
            return committed + reserved

    async def clear(self, ledger: Ledger) -> None:
        async with self._mgr.pool.connection() as conn:
            async with conn.transaction():
                params = (ledger.namespace, ledger.resource, ledger.principal)
                w = "namespace = %s AND resource = %s AND principal = %s"
                await conn.execute(f"DELETE FROM {_SPEND} WHERE {w}", params)
                await conn.execute(f"DELETE FROM {_RES} WHERE {w}", params)

    async def clear_all(self) -> None:
        async with self._mgr.pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(f"TRUNCATE {_SPEND}, {_RES}")
