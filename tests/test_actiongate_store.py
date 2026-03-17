"""Tests for ActionGatePostgresStore."""

from __future__ import annotations

import pytest

from tests.conftest import skip_no_db

pytestmark = skip_no_db


@pytest.fixture
def store(manager):  # type: ignore[no-untyped-def]
    from actiongate_postgres import ActionGatePostgresStore

    return ActionGatePostgresStore(manager)


def test_check_and_reserve_allows_within_limit(store):  # type: ignore[no-untyped-def]
    from actiongate.core import Gate, Policy

    gate = Gate("test", "action", "user-1")
    policy = Policy(max_calls=3, window=60.0)

    count, allowed, last_age = store.check_and_reserve(gate, 1000.0, policy)
    assert allowed is True
    assert count == 1
    assert last_age is None


def test_check_and_reserve_blocks_at_limit(store):  # type: ignore[no-untyped-def]
    from actiongate.core import Gate, Policy

    gate = Gate("test", "action", "user-1")
    policy = Policy(max_calls=2, window=60.0)

    store.check_and_reserve(gate, 1000.0, policy)
    store.check_and_reserve(gate, 1001.0, policy)
    count, allowed, last_age = store.check_and_reserve(gate, 1002.0, policy)

    assert allowed is False
    assert count == 2


def test_check_and_reserve_respects_cooldown(store):  # type: ignore[no-untyped-def]
    from actiongate.core import Gate, Policy

    gate = Gate("test", "action", "user-1")
    policy = Policy(max_calls=10, window=60.0, cooldown=5.0)

    store.check_and_reserve(gate, 1000.0, policy)
    count, allowed, last_age = store.check_and_reserve(gate, 1002.0, policy)

    assert allowed is False
    assert last_age is not None
    assert last_age < 5.0


def test_check_and_reserve_window_expiry(store):  # type: ignore[no-untyped-def]
    from actiongate.core import Gate, Policy

    gate = Gate("test", "action", "user-1")
    policy = Policy(max_calls=1, window=10.0)

    store.check_and_reserve(gate, 1000.0, policy)
    # Within window: blocked
    _, allowed, _ = store.check_and_reserve(gate, 1005.0, policy)
    assert allowed is False
    # After window: allowed
    _, allowed, _ = store.check_and_reserve(gate, 1011.0, policy)
    assert allowed is True


def test_clear_removes_gate_events(store):  # type: ignore[no-untyped-def]
    from actiongate.core import Gate, Policy

    gate = Gate("test", "action", "user-1")
    policy = Policy(max_calls=1, window=60.0)

    store.check_and_reserve(gate, 1000.0, policy)
    store.clear(gate)

    count, allowed, _ = store.check_and_reserve(gate, 1001.0, policy)
    assert allowed is True
    assert count == 1


def test_clear_all_truncates(store):  # type: ignore[no-untyped-def]
    from actiongate.core import Gate, Policy

    g1 = Gate("test", "a", "u1")
    g2 = Gate("test", "b", "u2")
    policy = Policy(max_calls=1, window=60.0)

    store.check_and_reserve(g1, 1000.0, policy)
    store.check_and_reserve(g2, 1000.0, policy)
    store.clear_all()

    _, a1, _ = store.check_and_reserve(g1, 1001.0, policy)
    _, a2, _ = store.check_and_reserve(g2, 1001.0, policy)
    assert a1 is True
    assert a2 is True
