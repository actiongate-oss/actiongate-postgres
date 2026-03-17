"""PostgreSQL store for RuleGate."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ._pool import AsyncConnectionManager, ConnectionManager

if TYPE_CHECKING:
    from rulegate.core import Decision, Rule
    from rulegate.store import EvalRecord

_TABLE = "rulegate_records"


class RuleGatePostgresStore:
    """PostgreSQL-backed store for RuleGate evaluation records.

    Stores the decision status as TEXT. On retrieval, reconstructs
    EvalRecord with a minimal Decision (status only, empty ruleset).
    """

    __slots__ = ("_mgr",)

    def __init__(self, manager: ConnectionManager) -> None:
        self._mgr = manager

    def record(self, rule: Rule, now: float, decision: Decision) -> None:
        with self._mgr.pool.connection() as conn:
            conn.execute(
                f"INSERT INTO {_TABLE} (namespace, action, principal, ts, decision)"
                " VALUES (%s, %s, %s, %s, %s)",
                (rule.namespace, rule.action, rule.principal, now, decision.status.name),
            )

    def get_records(
        self, rule: Rule, now: float, window: float | None
    ) -> list[EvalRecord]:
        from rulegate.core import Decision as DecisionClass
        from rulegate.core import Rule as RuleClass
        from rulegate.core import Ruleset, Status
        from rulegate.store import EvalRecord as EvalRecordClass

        params: list[Any] = [rule.namespace, rule.action, rule.principal]
        where = "namespace = %s AND action = %s AND principal = %s"
        if window is not None:
            where += " AND ts >= %s"
            params.append(now - window)

        with self._mgr.pool.connection() as conn:
            rows = conn.execute(
                f"SELECT ts, decision FROM {_TABLE}"
                f" WHERE {where} ORDER BY ts",
                params,
            ).fetchall()

        return [
            EvalRecordClass(
                ts=float(r[0]),
                decision=DecisionClass(
                    status=Status[r[1]],
                    rule=RuleClass(
                        namespace=rule.namespace,
                        action=rule.action,
                        principal=rule.principal,
                    ),
                    ruleset=Ruleset(predicates=(lambda ctx: True,)),
                ),
            )
            for r in rows
        ]

    def clear(self, rule: Rule) -> None:
        with self._mgr.pool.connection() as conn:
            conn.execute(
                f"DELETE FROM {_TABLE}"
                " WHERE namespace = %s AND action = %s AND principal = %s",
                (rule.namespace, rule.action, rule.principal),
            )

    def clear_all(self) -> None:
        with self._mgr.pool.connection() as conn:
            conn.execute(f"TRUNCATE {_TABLE}")


class AsyncRuleGatePostgresStore:
    """Async PostgreSQL-backed store for RuleGate evaluation records."""

    __slots__ = ("_mgr",)

    def __init__(self, manager: AsyncConnectionManager) -> None:
        self._mgr = manager

    async def record(self, rule: Rule, now: float, decision: Decision) -> None:
        async with self._mgr.pool.connection() as conn:
            await conn.execute(
                f"INSERT INTO {_TABLE} (namespace, action, principal, ts, decision)"
                " VALUES (%s, %s, %s, %s, %s)",
                (rule.namespace, rule.action, rule.principal, now, decision.status.name),
            )

    async def get_records(
        self, rule: Rule, now: float, window: float | None
    ) -> list[EvalRecord]:
        from rulegate.core import Decision as DecisionClass
        from rulegate.core import Rule as RuleClass
        from rulegate.core import Ruleset, Status
        from rulegate.store import EvalRecord as EvalRecordClass

        params: list[Any] = [rule.namespace, rule.action, rule.principal]
        where = "namespace = %s AND action = %s AND principal = %s"
        if window is not None:
            where += " AND ts >= %s"
            params.append(now - window)

        async with self._mgr.pool.connection() as conn:
            cur = await conn.execute(
                f"SELECT ts, decision FROM {_TABLE}"
                f" WHERE {where} ORDER BY ts",
                params,
            )
            rows = await cur.fetchall()

        return [
            EvalRecordClass(
                ts=float(r[0]),
                decision=DecisionClass(
                    status=Status[r[1]],
                    rule=RuleClass(
                        namespace=rule.namespace,
                        action=rule.action,
                        principal=rule.principal,
                    ),
                    ruleset=Ruleset(predicates=(lambda ctx: True,)),
                ),
            )
            for r in rows
        ]

    async def clear(self, rule: Rule) -> None:
        async with self._mgr.pool.connection() as conn:
            await conn.execute(
                f"DELETE FROM {_TABLE}"
                " WHERE namespace = %s AND action = %s AND principal = %s",
                (rule.namespace, rule.action, rule.principal),
            )

    async def clear_all(self) -> None:
        async with self._mgr.pool.connection() as conn:
            await conn.execute(f"TRUNCATE {_TABLE}")
