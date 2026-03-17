"""Tests for AuditGatePostgresStore."""

from __future__ import annotations

import pytest

from tests.conftest import skip_no_db

pytestmark = skip_no_db


def _make_entry(
    ns: str = "test",
    source: str = "src",
    principal: str = "user-1",
    ts: float = 1000.0,
    sequence: int = 0,
    verdict_name: str = "ALLOW",
    severity_name: str = "INFO",
) -> object:
    from auditgate.core import AuditEntry, Severity, Trail, Verdict

    return AuditEntry(
        trail=Trail(ns, source, principal),
        ts=ts,
        wall_ts="2026-01-01T00:00:00Z",
        verdict=Verdict[verdict_name],
        severity=Severity[severity_name],
        gate_type="actiongate",
        gate_identity="test:action:user-1",
        recorded_by="test",
        reason=None,
        detail={},
        entry_hash="abc123",
        prev_hash=None,
        sequence=sequence,
    )


@pytest.fixture
def store(manager):  # type: ignore[no-untyped-def]
    from actiongate_postgres import AuditGatePostgresStore

    return AuditGatePostgresStore(manager)


def test_append_and_last_entry(store):  # type: ignore[no-untyped-def]
    from auditgate.core import Trail

    entry = _make_entry()
    store.append(entry)  # type: ignore[arg-type]

    trail = Trail("test", "src", "user-1")
    last = store.last_entry(trail)
    assert last is not None
    assert last.ts == 1000.0
    assert last.entry_hash == "abc123"


def test_query_by_trail(store):  # type: ignore[no-untyped-def]
    from auditgate.core import Trail
    from auditgate.store import QueryFilter

    store.append(_make_entry(ts=1000.0, sequence=0))  # type: ignore[arg-type]
    store.append(_make_entry(ts=1001.0, sequence=1))  # type: ignore[arg-type]

    trail = Trail("test", "src", "user-1")
    results = store.query(QueryFilter(trail=trail))
    assert len(results) == 2


def test_query_by_verdict(store):  # type: ignore[no-untyped-def]
    from auditgate.core import Verdict
    from auditgate.store import QueryFilter

    store.append(_make_entry(verdict_name="ALLOW"))  # type: ignore[arg-type]
    store.append(_make_entry(verdict_name="BLOCK", ts=1001.0, sequence=1))  # type: ignore[arg-type]

    results = store.query(QueryFilter(verdict=Verdict.BLOCK))
    assert len(results) == 1
    assert results[0].verdict == Verdict.BLOCK


def test_query_by_min_severity(store):  # type: ignore[no-untyped-def]
    from auditgate.core import Severity
    from auditgate.store import QueryFilter

    store.append(_make_entry(severity_name="DEBUG", ts=1000.0))  # type: ignore[arg-type]
    store.append(_make_entry(severity_name="ERROR", ts=1001.0, sequence=1))  # type: ignore[arg-type]

    results = store.query(QueryFilter(min_severity=Severity.WARN))
    assert len(results) == 1
    assert results[0].severity == Severity.ERROR


def test_query_time_range(store):  # type: ignore[no-untyped-def]
    from auditgate.store import QueryFilter

    store.append(_make_entry(ts=1000.0))  # type: ignore[arg-type]
    store.append(_make_entry(ts=2000.0, sequence=1))  # type: ignore[arg-type]
    store.append(_make_entry(ts=3000.0, sequence=2))  # type: ignore[arg-type]

    results = store.query(QueryFilter(after_ts=1500.0, before_ts=2500.0))
    assert len(results) == 1
    assert results[0].ts == 2000.0


def test_count(store):  # type: ignore[no-untyped-def]
    from auditgate.core import Trail

    trail = Trail("test", "src", "user-1")
    assert store.count(trail) == 0

    store.append(_make_entry())  # type: ignore[arg-type]
    assert store.count(trail) == 1


def test_prune_removes_old_entries(store):  # type: ignore[no-untyped-def]
    from auditgate.core import Trail

    trail = Trail("test", "src", "user-1")
    store.append(_make_entry(ts=1000.0))  # type: ignore[arg-type]
    store.append(_make_entry(ts=2000.0, sequence=1))  # type: ignore[arg-type]

    removed = store.prune(trail, before_ts=1500.0)
    assert removed == 1
    assert store.count(trail) == 1


def test_clear_removes_trail(store):  # type: ignore[no-untyped-def]
    from auditgate.core import Trail

    trail = Trail("test", "src", "user-1")
    store.append(_make_entry())  # type: ignore[arg-type]
    store.clear(trail)
    assert store.count(trail) == 0


def test_clear_all_truncates(store):  # type: ignore[no-untyped-def]
    from auditgate.core import Trail

    store.append(_make_entry())  # type: ignore[arg-type]
    store.append(_make_entry(ns="other"))  # type: ignore[arg-type]
    store.clear_all()

    assert store.count(Trail("test", "src", "user-1")) == 0
    assert store.count(Trail("other", "src", "user-1")) == 0


def test_query_with_offset_and_limit(store):  # type: ignore[no-untyped-def]
    from auditgate.store import QueryFilter

    for i in range(5):
        store.append(_make_entry(ts=1000.0 + i, sequence=i))  # type: ignore[arg-type]

    results = store.query(QueryFilter(offset=1, limit=2))
    assert len(results) == 2
    assert results[0].ts == 1001.0
