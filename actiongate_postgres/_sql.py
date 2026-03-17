"""SQL schema definitions for all gate tables."""

from __future__ import annotations

from typing import Any

import psycopg

ACTIONGATE_CALLS = """\
CREATE TABLE IF NOT EXISTS actiongate_calls (
    id BIGSERIAL PRIMARY KEY,
    namespace TEXT NOT NULL,
    action TEXT NOT NULL,
    principal TEXT NOT NULL,
    ts DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_actiongate_calls_lookup
    ON actiongate_calls (namespace, action, principal, ts);
"""

BUDGETGATE_SPEND = """\
CREATE TABLE IF NOT EXISTS budgetgate_spend (
    id BIGSERIAL PRIMARY KEY,
    namespace TEXT NOT NULL,
    resource TEXT NOT NULL,
    principal TEXT NOT NULL,
    ts DOUBLE PRECISION NOT NULL,
    amount NUMERIC NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_budgetgate_spend_lookup
    ON budgetgate_spend (namespace, resource, principal, ts);
"""

BUDGETGATE_RESERVATIONS = """\
CREATE TABLE IF NOT EXISTS budgetgate_reservations (
    id TEXT PRIMARY KEY,
    namespace TEXT NOT NULL,
    resource TEXT NOT NULL,
    principal TEXT NOT NULL,
    ts DOUBLE PRECISION NOT NULL,
    amount NUMERIC NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_budgetgate_reservations_lookup
    ON budgetgate_reservations (namespace, resource, principal);
"""

RULEGATE_RECORDS = """\
CREATE TABLE IF NOT EXISTS rulegate_records (
    id BIGSERIAL PRIMARY KEY,
    namespace TEXT NOT NULL,
    action TEXT NOT NULL,
    principal TEXT NOT NULL,
    ts DOUBLE PRECISION NOT NULL,
    decision TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rulegate_records_lookup
    ON rulegate_records (namespace, action, principal, ts);
"""

AUDITGATE_ENTRIES = """\
CREATE TABLE IF NOT EXISTS auditgate_entries (
    id BIGSERIAL PRIMARY KEY,
    namespace TEXT NOT NULL,
    source TEXT NOT NULL,
    principal TEXT NOT NULL,
    ts DOUBLE PRECISION NOT NULL,
    wall_ts TEXT NOT NULL,
    verdict TEXT NOT NULL,
    severity TEXT NOT NULL,
    gate_type TEXT NOT NULL,
    gate_identity TEXT NOT NULL,
    recorded_by TEXT NOT NULL DEFAULT '',
    reason TEXT,
    detail JSONB NOT NULL DEFAULT '{}',
    entry_hash TEXT,
    prev_hash TEXT,
    sequence INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_auditgate_entries_trail
    ON auditgate_entries (namespace, source, principal, ts);
CREATE INDEX IF NOT EXISTS idx_auditgate_entries_seq
    ON auditgate_entries (namespace, source, principal, sequence);
"""

ALL_TABLES = [
    ACTIONGATE_CALLS,
    BUDGETGATE_SPEND,
    BUDGETGATE_RESERVATIONS,
    RULEGATE_RECORDS,
    AUDITGATE_ENTRIES,
]


def create_tables(conn: psycopg.Connection[Any]) -> None:
    """Create all gate tables. Idempotent."""
    for sql in ALL_TABLES:
        conn.execute(sql.encode())


async def async_create_tables(conn: psycopg.AsyncConnection[Any]) -> None:
    """Create all gate tables asynchronously. Idempotent."""
    for sql in ALL_TABLES:
        await conn.execute(sql.encode())
