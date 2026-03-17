# SEMANTICS — actiongate-postgres 0.1.0

This document is normative. Implementation must conform to this spec.

## Purpose

Shared PostgreSQL storage adapter for the ActionGate governance stack
(ActionGate, BudgetGate, RuleGate, AuditGate). Provides durable,
transactionally-safe persistence using psycopg (psycopg3) with connection pooling.

## Schema

### Table: `actiongate_calls`

| Column    | Type             | Constraints |
|-----------|------------------|-------------|
| id        | BIGSERIAL        | PRIMARY KEY |
| namespace | TEXT             | NOT NULL    |
| action    | TEXT             | NOT NULL    |
| principal | TEXT             | NOT NULL    |
| ts        | DOUBLE PRECISION | NOT NULL    |

Index: `(namespace, action, principal, ts)`

### Table: `budgetgate_spend`

| Column    | Type             | Constraints |
|-----------|------------------|-------------|
| id        | BIGSERIAL        | PRIMARY KEY |
| namespace | TEXT             | NOT NULL    |
| resource  | TEXT             | NOT NULL    |
| principal | TEXT             | NOT NULL    |
| ts        | DOUBLE PRECISION | NOT NULL    |
| amount    | NUMERIC          | NOT NULL    |

Index: `(namespace, resource, principal, ts)`

### Table: `budgetgate_reservations`

| Column    | Type             | Constraints |
|-----------|------------------|-------------|
| id        | TEXT             | PRIMARY KEY |
| namespace | TEXT             | NOT NULL    |
| resource  | TEXT             | NOT NULL    |
| principal | TEXT             | NOT NULL    |
| ts        | DOUBLE PRECISION | NOT NULL    |
| amount    | NUMERIC          | NOT NULL    |

Index: `(namespace, resource, principal)`

### Table: `rulegate_records`

| Column    | Type             | Constraints |
|-----------|------------------|-------------|
| id        | BIGSERIAL        | PRIMARY KEY |
| namespace | TEXT             | NOT NULL    |
| action    | TEXT             | NOT NULL    |
| principal | TEXT             | NOT NULL    |
| ts        | DOUBLE PRECISION | NOT NULL    |
| decision  | TEXT             | NOT NULL    |

Index: `(namespace, action, principal, ts)`

### Table: `auditgate_entries`

| Column       | Type             | Constraints          |
|--------------|------------------|----------------------|
| id           | BIGSERIAL        | PRIMARY KEY          |
| namespace    | TEXT             | NOT NULL             |
| source       | TEXT             | NOT NULL             |
| principal    | TEXT             | NOT NULL             |
| ts           | DOUBLE PRECISION | NOT NULL             |
| wall_ts      | TEXT             | NOT NULL             |
| verdict      | TEXT             | NOT NULL             |
| severity     | TEXT             | NOT NULL             |
| gate_type    | TEXT             | NOT NULL             |
| gate_identity| TEXT             | NOT NULL             |
| recorded_by  | TEXT             | NOT NULL DEFAULT ''  |
| reason       | TEXT             |                      |
| detail       | JSONB            | NOT NULL DEFAULT '{}' |
| entry_hash   | TEXT             |                      |
| prev_hash    | TEXT             |                      |
| sequence     | INTEGER          | NOT NULL DEFAULT 0   |

Indexes: `(namespace, source, principal, ts)`, `(namespace, source, principal, sequence)`

## Connection Lifecycle

1. **ConnectionManager** wraps a `psycopg_pool.ConnectionPool`.
   - Accepts a DSN string (creates and owns pool) or existing pool (borrows).
   - `close()` only closes owned pools.
   - Context manager protocol supported.

2. **AsyncConnectionManager** wraps `psycopg_pool.AsyncConnectionPool`.
   - Same ownership semantics.
   - Must call `open()` or use `async with` before first use.

3. **One pool, many stores.** All gate stores for a single database share
   one ConnectionManager instance. This is the recommended deployment pattern.

## Atomicity

- **ActionGate:** `check_and_reserve` uses `pg_advisory_xact_lock` on
  `hash(namespace, action, principal)` to serialize concurrent checks.

- **BudgetGate:** `check_and_reserve` and `reserve` use advisory locks.
  `commit` uses `SELECT ... FOR UPDATE` on the reservation row.
  All within explicit transactions.

- **RuleGate:** No locking required. Store is fire-and-forget observability.

- **AuditGate:** `append` uses advisory lock per trail to ensure chain
  ordering (sequential insertion of hash-chained entries).

## Time-Windowed Queries

All windowed queries use `WHERE ts >= (now - window)`. No table partitioning
in 0.1.0. Expired rows are not automatically pruned; use `prune()` on
AuditGate or application-level cleanup.

## Limitations (0.1.0)

- No automatic row expiry or partitioning.
- RuleGate `get_records` returns reconstructed Decision with empty Ruleset.
- No connection retry or circuit breaker (rely on pool configuration).
