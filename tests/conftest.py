"""Shared fixtures for actiongate-postgres tests."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

import pytest

DATABASE_URL = os.environ.get("DATABASE_URL")

skip_no_db = pytest.mark.skipif(
    DATABASE_URL is None,
    reason="DATABASE_URL environment variable not set",
)


@pytest.fixture
def db_url() -> str:
    """Return DATABASE_URL, skip test if not set."""
    if DATABASE_URL is None:
        pytest.skip("DATABASE_URL not set")
    return DATABASE_URL


@pytest.fixture
def manager(db_url: str) -> Generator[Any, None, None]:
    """Provide a ConnectionManager with tables created."""
    import psycopg

    from actiongate_postgres import ConnectionManager, create_tables

    mgr = ConnectionManager(db_url)
    with mgr.pool.connection() as c:
        create_tables(c)
        c.commit()
    yield mgr
    # Cleanup: truncate all tables
    with mgr.pool.connection() as c:
        c.execute(
            "TRUNCATE actiongate_calls, budgetgate_spend,"
            " budgetgate_reservations, rulegate_records,"
            " auditgate_entries"
        )
        c.commit()
    mgr.close()
