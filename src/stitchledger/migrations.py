"""Append-only schema migration runner over the frozen DDL.

Shipped statements are never regenerated from entity specs: editing a spec
must not rewrite history. Each migration's statements are hash-pinned in
tests, applied atomically, and contiguity-checked before anything runs.
Decimal quantities are TEXT columns so exact values survive round-trips.
"""

from __future__ import annotations

import re
import sqlite3

from stitchledger.errors import fail
from stitchledger.migration_ddl import MIGRATIONS

__all__ = [
    "LATEST_VERSION",
    "MIGRATIONS",
    "TABLES",
    "apply_migrations",
    "check_contiguous",
    "current_version",
]

# The identifier allowlist derives from the frozen DDL itself, so it
# cannot drift from the schema it guards: every CREATE TABLE name in
# a shipped migration, and nothing else, is a writable table.
TABLES: frozenset[str] = frozenset(
    match.group(1)
    for _version, statements in MIGRATIONS
    for statement in statements
    if (match := re.match(r"CREATE TABLE (\w+)", statement))
)

LATEST_VERSION = MIGRATIONS[-1][0]


def current_version(conn: sqlite3.Connection) -> int:
    current_version_row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_meta'"
    ).fetchone()
    if current_version_row is None:
        return 0
    got = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_meta").fetchone()
    return int(got[0]) if got else 0


def check_contiguous() -> None:
    versions = [version for version, _ in MIGRATIONS]
    if versions != list(range(1, len(versions) + 1)):
        fail("migration_gap", f"migration versions are not contiguous: {versions}")


def _apply_pending(conn: sqlite3.Connection) -> int:
    """Apply migrations past the version read on this connection.

    The caller owns the transaction: the version is read inside it,
    so a concurrent migrator that committed first is seen here and
    its migrations are not replayed.
    """
    version = current_version(conn)
    for number, statements in MIGRATIONS:
        if number <= version:
            continue
        for statement in statements:
            conn.execute(statement)
        conn.execute("INSERT INTO schema_meta(version) VALUES (?)", (number,))
        version = number
    return version


def apply_migrations(conn: sqlite3.Connection) -> int:
    """Apply pending migrations atomically; return the resulting version.

    The write lock is taken before the version is read: reading
    first let two migrators both see a stale version and replay
    the same DDL. Inside a caller's transaction (init) the pending
    migrations join that transaction instead of nesting a BEGIN.
    """
    check_contiguous()
    if conn.in_transaction:
        return _apply_pending(conn)
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = _apply_pending(conn)
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
    return version
