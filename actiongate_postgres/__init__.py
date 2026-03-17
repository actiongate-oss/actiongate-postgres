"""actiongate-postgres — shared PostgreSQL store adapter for all four gates."""

from ._pool import AsyncConnectionManager, ConnectionManager, advisory_lock_id
from ._sql import async_create_tables, create_tables

__all__ = [
    # Connection management
    "ConnectionManager",
    "AsyncConnectionManager",
    "advisory_lock_id",
    # Schema
    "create_tables",
    "async_create_tables",
    # ActionGate
    "ActionGatePostgresStore",
    "AsyncActionGatePostgresStore",
    # BudgetGate
    "BudgetGatePostgresStore",
    "AsyncBudgetGatePostgresStore",
    # RuleGate
    "RuleGatePostgresStore",
    "AsyncRuleGatePostgresStore",
    # AuditGate
    "AuditGatePostgresStore",
    "AsyncAuditGatePostgresStore",
]

try:
    from ._actiongate import ActionGatePostgresStore, AsyncActionGatePostgresStore
except ImportError:
    pass

try:
    from ._budgetgate import AsyncBudgetGatePostgresStore, BudgetGatePostgresStore
except ImportError:
    pass

try:
    from ._rulegate import AsyncRuleGatePostgresStore, RuleGatePostgresStore
except ImportError:
    pass

try:
    from ._auditgate import AsyncAuditGatePostgresStore, AuditGatePostgresStore
except ImportError:
    pass
