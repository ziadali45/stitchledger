"""SQLite session: one write choke point, nested transactions, audit.

Every multi-row write runs inside ``BEGIN IMMEDIATE``; nested transaction
blocks join the outer one through savepoints. All inserts and updates go
through :meth:`Session.insert` / :meth:`Session.update`, which validate
identifiers against a closed allowlist, bind every value, and write the
audit row in the same transaction as the change it describes.
"""

from __future__ import annotations

import os
import re
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import TracebackType

from stitchledger.errors import refused, unusable
from stitchledger.migrations import TABLES, apply_migrations, current_version

_IDENT = re.compile(r"^[a-z][a-z0-9_]*$")
Value = str | int | None


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_table(table: str) -> str:
    if table not in TABLES:
        raise unusable("bad_table", f"unknown table {table!r}")
    return table


Row = dict[str, object]


def require_row(row: Row | None, what: str) -> Row:
    """Narrow an aggregate fetchone that must return exactly one row.

    Aggregate queries without GROUP BY always return a row; if one
    does not, the database is inconsistent and the failure is typed
    (exit 2) instead of an assert that vanishes under ``python -O``.
    """
    if row is None:
        raise unusable("internal_error", f"expected one {what} row, found none")
    return row


def row_int(row: Row, key: str) -> int:
    """Typed integer column access; a wrong stored type fails loudly."""
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise unusable("bad_row_value", f"column {key} is not an integer", column=key)
    return value


def row_decimal(row: Row, key: str) -> Decimal:
    """Typed Decimal column access for TEXT-stored exact quantities."""
    value = row[key]
    try:
        return Decimal(str(value))
    except InvalidOperation:
        raise unusable("bad_row_value", f"column {key} is not a decimal", column=key) from None


def row_text(row: Row, key: str) -> str:
    value = row[key]
    if not isinstance(value, str):
        raise unusable("bad_row_value", f"column {key} is not text", column=key)
    return value


def check_column(column: str) -> str:
    if not _IDENT.match(column):
        raise unusable("bad_column", f"unknown column {column!r}")
    return column


class Session:
    """A database session with explicit transaction boundaries."""

    def __init__(self, conn: sqlite3.Connection, path: Path) -> None:
        self._conn = conn
        self.path = path
        self._depth = 0
        self._closed = False
        # Attribution for audited writes. Dispatch binds this once after
        # require_actor; domain code no longer threads actor=actor into
        # every insert/update. An explicit actor argument still wins
        # (bootstrap, bundle import), and a write with neither refuses.
        self.actor = ""

    @classmethod
    def connect(cls, path: Path, *, create: bool = False) -> Session:
        if path != Path(":memory:") and not path.exists() and not create:
            raise unusable(
                "db_missing", f"database {path} does not exist; run init first", path=str(path)
            )
        if path != Path(":memory:"):
            path.parent.mkdir(parents=True, exist_ok=True)
        existed = path.exists()
        conn = sqlite3.connect(str(path), isolation_level=None, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")
        # NORMAL keeps WAL durability against application crashes while
        # avoiding an fsync per small audited transaction.
        conn.execute("PRAGMA synchronous = NORMAL")
        if not existed and path != Path(":memory:"):
            os.chmod(path, 0o600)
        return cls(conn, path)

    def __enter__(self) -> Session:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def backup_to(self, target: Path) -> None:
        """Copy the live database to ``target`` via the SQLite backup API."""
        self._require_open()
        dest = sqlite3.connect(str(target))
        try:
            self._conn.backup(dest)
        finally:
            dest.close()

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._conn.close()

    def _require_open(self) -> None:
        if self._closed:
            raise refused("session_closed", "database session is closed")

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """Outermost block takes the write lock; nested blocks savepoint."""
        self._require_open()
        if self._depth == 0:
            self._conn.execute("BEGIN IMMEDIATE")
            self._depth = 1
            try:
                yield self
            except BaseException:
                self._depth = 0
                self._conn.execute("ROLLBACK")
                raise
            self._depth = 0
            self._conn.execute("COMMIT")
        else:
            name = f"sp_{self._depth}"
            self._conn.execute(f"SAVEPOINT {name}")
            self._depth += 1
            try:
                yield self
            except BaseException:
                self._depth -= 1
                self._conn.execute(f"ROLLBACK TO {name}")
                self._conn.execute(f"RELEASE {name}")
                raise
            self._depth -= 1
            self._conn.execute(f"RELEASE {name}")

    def execute(self, sql: str, params: Sequence[Value] | dict[str, Value] = ()) -> sqlite3.Cursor:
        self._require_open()
        bound = params if isinstance(params, dict) else tuple(params)
        return self._conn.execute(sql, bound)

    def fetchall(
        self, sql: str, params: Sequence[Value] | dict[str, Value] = ()
    ) -> list[dict[str, object]]:
        return [dict(row) for row in self.execute(sql, params).fetchall()]

    def fetchone(
        self, sql: str, params: Sequence[Value] | dict[str, Value] = ()
    ) -> dict[str, object] | None:
        fetchone_row = self.execute(sql, params).fetchone()
        return dict(fetchone_row) if fetchone_row is not None else None

    def scalar_int(
        self, sql: str, params: Sequence[Value] | dict[str, Value] = (), column: str = "n"
    ) -> int:
        """One integer aggregate (COUNT/SUM) without fetchone boilerplate."""
        scalar_int_row = self.fetchone(sql, params)
        return row_int(scalar_int_row, column) if scalar_int_row else 0

    def schema_version(self) -> int:
        return current_version(self._conn)

    def migrate(self) -> int:
        self._require_open()
        return apply_migrations(self._conn)

    def _resolve_actor(self, actor: str) -> str:
        resolved = actor or self.actor
        if not resolved:
            raise refused("actor_required", "audited writes need an actor bound to the session")
        return resolved

    def audit(
        self, actor: str, action: str, entity: str, entity_id: int = 0, detail: str = ""
    ) -> None:
        actor = self._resolve_actor(actor)
        self.execute(
            "INSERT INTO audit_log(actor, action, entity, entity_id, detail, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (actor, action, entity, entity_id, detail, now_iso()),
        )

    def insert(
        self,
        table: str,
        values: dict[str, Value],
        *,
        action: str,
        actor: str = "",
        audit: bool = True,
    ) -> int:
        """Insert one row through the choke point and audit it atomically."""
        check_table(table)
        columns = [check_column(name) for name in values]
        marks = ", ".join("?" for _ in columns)
        sql = f"INSERT INTO {table}({', '.join(columns)}) VALUES ({marks})"  # noqa: S608
        with self.transaction():
            try:
                cursor = self.execute(sql, [values[name] for name in columns])
            except sqlite3.IntegrityError as exc:
                raise refused("integrity_error", f"{table}: {exc}") from exc
            row_id = int(cursor.lastrowid or 0)
            if audit:
                self.audit(actor, action, table, row_id, str(values.get("code") or ""))
            return row_id

    def update(
        self,
        table: str,
        row_id: int,
        values: dict[str, Value],
        *,
        action: str,
        actor: str = "",
        expect: dict[str, Value] | None = None,
    ) -> None:
        """Update one row, optionally guarded by expected current values."""
        check_table(table)
        if not values:
            raise unusable("empty_update", "no fields to update")
        assignments = ", ".join(f"{check_column(name)} = ?" for name in values)
        params: list[Value] = list(values.values())
        where = "id = ?"
        params.append(row_id)
        for name, expected in (expect or {}).items():
            where += f" AND {check_column(name)} IS ?"
            params.append(expected)
        sql = f"UPDATE {table} SET {assignments} WHERE {where}"  # noqa: S608
        with self.transaction():
            try:
                cursor = self.execute(sql, params)
            except sqlite3.IntegrityError as exc:
                raise refused("integrity_error", f"{table}: {exc}") from exc
            if cursor.rowcount == 0:
                raise refused(
                    "stale_record",
                    f"{table} {row_id} changed underneath this operation",
                    entity=table,
                    id=row_id,
                )
            self.audit(actor, action, table, row_id, ",".join(sorted(values)))

    def get_setting(self, key: str, default: str = "") -> str:
        get_setting_row = self.fetchone("SELECT value FROM settings WHERE key = ?", (key,))
        return str(get_setting_row["value"]) if get_setting_row else default

    def set_setting(self, key: str, value: str, *, actor: str = "") -> None:
        """Settings writes use the same audited path as every other write."""
        with self.transaction():
            self.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            self.audit(actor, "settings.set", "settings", 0, key)

    def table_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for table in sorted(TABLES - {"schema_meta"}):
            counts[table] = self.scalar_int(f"SELECT COUNT(*) AS n FROM {table}")  # noqa: S608
        return counts
