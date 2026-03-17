"""Tests for RuleGatePostgresStore."""

from __future__ import annotations

import pytest

from tests.conftest import skip_no_db

pytestmark = skip_no_db


@pytest.fixture
def store(manager):  # type: ignore[no-untyped-def]
    from actiongate_postgres import RuleGatePostgresStore

    return RuleGatePostgresStore(manager)


def test_record_and_get_records(store):  # type: ignore[no-untyped-def]
    from rulegate.core import Decision, Rule, Ruleset, Status

    rule = Rule("test", "action", "user-1")
    decision = Decision(status=Status.ALLOW, rule=rule, ruleset=Ruleset(predicates=(lambda ctx: True,)))

    store.record(rule, 1000.0, decision)
    store.record(rule, 1001.0, decision)

    records = store.get_records(rule, 1002.0, window=60.0)
    assert len(records) == 2
    assert records[0].ts == 1000.0
    assert records[1].ts == 1001.0
    assert records[0].decision.status == Status.ALLOW


def test_get_records_respects_window(store):  # type: ignore[no-untyped-def]
    from rulegate.core import Decision, Rule, Ruleset, Status

    rule = Rule("test", "action", "user-1")
    decision = Decision(status=Status.ALLOW, rule=rule, ruleset=Ruleset(predicates=(lambda ctx: True,)))

    store.record(rule, 1000.0, decision)
    store.record(rule, 1050.0, decision)

    records = store.get_records(rule, 1060.0, window=20.0)
    assert len(records) == 1
    assert records[0].ts == 1050.0


def test_get_records_no_window(store):  # type: ignore[no-untyped-def]
    from rulegate.core import Decision, Rule, Ruleset, Status

    rule = Rule("test", "action", "user-1")
    decision = Decision(status=Status.ALLOW, rule=rule, ruleset=Ruleset(predicates=(lambda ctx: True,)))

    store.record(rule, 1000.0, decision)
    records = store.get_records(rule, 2000.0, window=None)
    assert len(records) == 1


def test_clear_removes_rule_records(store):  # type: ignore[no-untyped-def]
    from rulegate.core import Decision, Rule, Ruleset, Status

    rule = Rule("test", "action", "user-1")
    decision = Decision(status=Status.ALLOW, rule=rule, ruleset=Ruleset(predicates=(lambda ctx: True,)))

    store.record(rule, 1000.0, decision)
    store.clear(rule)

    records = store.get_records(rule, 1001.0, window=None)
    assert len(records) == 0


def test_clear_all_truncates(store):  # type: ignore[no-untyped-def]
    from rulegate.core import Decision, Rule, Ruleset, Status

    r1 = Rule("test", "a", "u1")
    r2 = Rule("test", "b", "u2")
    d = Decision(status=Status.ALLOW, rule=r1, ruleset=Ruleset(predicates=(lambda ctx: True,)))

    store.record(r1, 1000.0, d)
    store.record(r2, 1000.0, Decision(status=Status.ALLOW, rule=r2, ruleset=Ruleset(predicates=(lambda ctx: True,))))
    store.clear_all()

    assert len(store.get_records(r1, 1001.0, window=None)) == 0
    assert len(store.get_records(r2, 1001.0, window=None)) == 0
