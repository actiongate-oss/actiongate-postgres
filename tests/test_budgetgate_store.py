"""Tests for BudgetGatePostgresStore."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.conftest import skip_no_db

pytestmark = skip_no_db


@pytest.fixture
def store(manager):  # type: ignore[no-untyped-def]
    from actiongate_postgres import BudgetGatePostgresStore

    return BudgetGatePostgresStore(manager)


def test_check_and_reserve_allows_within_budget(store):  # type: ignore[no-untyped-def]
    from budgetgate.core import Budget, Ledger

    ledger = Ledger("test", "tokens", "user-1")
    budget = Budget(max_spend=Decimal("100"), window=60.0)

    total, allowed = store.check_and_reserve(ledger, 1000.0, Decimal("30"), budget)
    assert allowed is True
    assert total == Decimal("30")


def test_check_and_reserve_blocks_over_budget(store):  # type: ignore[no-untyped-def]
    from budgetgate.core import Budget, Ledger

    ledger = Ledger("test", "tokens", "user-1")
    budget = Budget(max_spend=Decimal("50"), window=60.0)

    store.check_and_reserve(ledger, 1000.0, Decimal("30"), budget)
    total, allowed = store.check_and_reserve(ledger, 1001.0, Decimal("30"), budget)

    assert allowed is False
    assert total == Decimal("30")


def test_reserve_commit_flow(store):  # type: ignore[no-untyped-def]
    from budgetgate.core import Budget, Ledger

    ledger = Ledger("test", "tokens", "user-1")
    budget = Budget(max_spend=Decimal("100"), window=60.0)

    res_id, total = store.reserve(ledger, 1000.0, Decimal("50"), budget)
    assert res_id is not None
    assert total == Decimal("50")

    # Commit with less than reserved
    store.commit(res_id, Decimal("30"))

    spend = store.get_spend(ledger, 1001.0, 60.0)
    assert spend == Decimal("30")


def test_reserve_release_frees_budget(store):  # type: ignore[no-untyped-def]
    from budgetgate.core import Budget, Ledger

    ledger = Ledger("test", "tokens", "user-1")
    budget = Budget(max_spend=Decimal("50"), window=60.0)

    res_id, _ = store.reserve(ledger, 1000.0, Decimal("50"), budget)
    assert res_id is not None

    # Budget is exhausted with reservation
    res_id_2, _ = store.reserve(ledger, 1001.0, Decimal("10"), budget)
    assert res_id_2 is None

    # Release frees budget
    store.release(res_id)
    res_id_3, _ = store.reserve(ledger, 1002.0, Decimal("10"), budget)
    assert res_id_3 is not None


def test_commit_unknown_reservation_raises(store):  # type: ignore[no-untyped-def]
    with pytest.raises(KeyError):
        store.commit("nonexistent", Decimal("10"))


def test_release_unknown_reservation_raises(store):  # type: ignore[no-untyped-def]
    with pytest.raises(KeyError):
        store.release("nonexistent")


def test_window_expiry(store):  # type: ignore[no-untyped-def]
    from budgetgate.core import Budget, Ledger

    ledger = Ledger("test", "tokens", "user-1")
    budget = Budget(max_spend=Decimal("50"), window=10.0)

    store.check_and_reserve(ledger, 1000.0, Decimal("50"), budget)
    # After window: budget resets
    total, allowed = store.check_and_reserve(ledger, 1011.0, Decimal("30"), budget)
    assert allowed is True


def test_clear_and_clear_all(store):  # type: ignore[no-untyped-def]
    from budgetgate.core import Budget, Ledger

    l1 = Ledger("test", "tokens", "u1")
    l2 = Ledger("test", "tokens", "u2")
    budget = Budget(max_spend=Decimal("100"), window=60.0)

    store.check_and_reserve(l1, 1000.0, Decimal("50"), budget)
    store.check_and_reserve(l2, 1000.0, Decimal("50"), budget)

    store.clear(l1)
    assert store.get_spend(l1, 1001.0, 60.0) == Decimal("0")
    assert store.get_spend(l2, 1001.0, 60.0) == Decimal("50")

    store.clear_all()
    assert store.get_spend(l2, 1002.0, 60.0) == Decimal("0")
