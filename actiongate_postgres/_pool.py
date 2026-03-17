"""Shared connection pool manager for PostgreSQL stores."""

from __future__ import annotations

import hashlib
import struct
from typing import Any

from psycopg_pool import AsyncConnectionPool, ConnectionPool


class ConnectionManager:
    """Manages a shared psycopg ConnectionPool.

    Accepts either a DSN string (creates and owns a pool) or an
    existing ConnectionPool (borrows — caller manages lifecycle).
    """

    __slots__ = ("_pool", "_is_owned")

    def __init__(self, dsn_or_pool: str | ConnectionPool, **kwargs: Any) -> None:
        if isinstance(dsn_or_pool, str):
            self._pool = ConnectionPool(dsn_or_pool, **kwargs)
            self._is_owned = True
        else:
            self._pool = dsn_or_pool
            self._is_owned = False

    @property
    def pool(self) -> ConnectionPool:
        return self._pool

    def close(self) -> None:
        """Close pool if owned. No-op for borrowed pools."""
        if self._is_owned:
            self._pool.close()

    def __enter__(self) -> ConnectionManager:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class AsyncConnectionManager:
    """Manages a shared psycopg AsyncConnectionPool.

    Accepts either a DSN string (creates and owns a pool) or an
    existing AsyncConnectionPool (borrows — caller manages lifecycle).
    """

    __slots__ = ("_pool", "_is_owned")

    def __init__(
        self, dsn_or_pool: str | AsyncConnectionPool, **kwargs: Any
    ) -> None:
        if isinstance(dsn_or_pool, str):
            self._pool = AsyncConnectionPool(dsn_or_pool, open=False, **kwargs)
            self._is_owned = True
        else:
            self._pool = dsn_or_pool
            self._is_owned = False

    @property
    def pool(self) -> AsyncConnectionPool:
        return self._pool

    async def open(self) -> None:
        """Open pool if owned. No-op for borrowed pools."""
        if self._is_owned:
            await self._pool.open()

    async def close(self) -> None:
        """Close pool if owned. No-op for borrowed pools."""
        if self._is_owned:
            await self._pool.close()

    async def __aenter__(self) -> AsyncConnectionManager:
        await self.open()
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()


def advisory_lock_id(*parts: str) -> int:
    """Hash string parts to a 64-bit signed int for pg_advisory_xact_lock."""
    h = hashlib.sha256(":".join(parts).encode()).digest()
    result: int = struct.unpack("!q", h[:8])[0]
    return result
