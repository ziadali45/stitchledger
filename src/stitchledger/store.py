"""SQLite session: one write choke point, nested transactions, audit.

Every multi-row write runs inside ``BEGIN IMMEDIATE``; nested transaction
blocks join the outer one through savepoints. All inserts and updates go
through :meth:`Session.insert` / :meth:`Session.update`, which validate
identifiers against a closed allowlist, bind every value, and write the
audit row in the same transaction as the change it describes.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import TracebackType
from typing import NoReturn, TypeVar

from stitchledger.errors import fail, refuse, refused, unusable
from stitchledger.migrations import TABLES, apply_migrations, current_version
from stitchledger.sql_fragments import declared_sql
from stitchledger.store_audit import (
    AUDIT_GENESIS_HASH,
    AUDIT_SELECT,
    audit_entry_hash,
    audit_hash_valid,
    audit_value,
    verify_audit_rows,
)
from stitchledger.store_decimal import register_decimal_sql
from stitchledger.store_ident import check_column, check_table

Value = str | int | None
Params = Sequence[Value] | dict[str, Value]
_T = TypeVar("_T")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


Row = dict[str, object]


def require_row(row: Row | None, what: str) -> Row:
    """Narrow an aggregate fetchone that must return exactly one row.

    Aggregate queries without GROUP BY always return a row; if one
    does not, the database is inconsistent and the failure is typed
    (exit 2) instead of an assert that vanishes under ``python -O``.
    """
    if row is None:
        fail("internal_error", f"expected one {what} row, found none")
    return row


def _bad_column(key: str, kind: str) -> NoReturn:
    """A stored column of the wrong type is unusable, never coerced."""
    raise unusable("bad_row_value", f"column {key} is not {kind}", column=key) from None


def row_int(row: Row, key: str) -> int:
    """Typed integer column access; a wrong stored type fails loudly."""
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, int):
        _bad_column(key, "an integer")
    return value


def row_decimal(row: Row, key: str) -> Decimal:
    """Typed Decimal column access for TEXT-stored exact quantities."""
    try:
        return Decimal(str(row[key]))
    except InvalidOperation:
        _bad_column(key, "a decimal")


def row_text(row: Row, key: str) -> str:
    value = row[key]
    if not isinstance(value, str):
        _bad_column(key, "text")
    return value


class Session:
    """A database session with explicit transaction boundaries."""

    def __init__(self, conn: sqlite3.Connection, path: Path) -> None:
        self._conn = conn
        self.path = path
        self._depth = 0
        self._closed = False
        self._committed_writes = 0
        # Attribution for audited writes. Dispatch binds this once after
        # require_actor; domain code no longer threads actor=actor into
        # every insert/update. An explicit actor argument still wins
        # (bootstrap, bundle import), and a write with neither refuses.
        self._actor = ""

    @property
    def committed_writes(self) -> int:
        """Outermost transactions that committed at least one write.

        The dispatcher snapshots this before a handler runs: an
        exception after the count moves cannot release its
        idempotency reservation, because part of the request is
        already durable and a retry would apply it twice.
        """
        return self._committed_writes

    @property
    def in_transaction(self) -> bool:
        """Whether SQLite still holds a transaction on this session.

        Depth mirrors this after every commit/rollback attempt, so
        a failed COMMIT cannot leave depth at zero over a live
        transaction the next block would try to BEGIN inside.
        """
        return self._conn.in_transaction

    @property
    def actor(self) -> str:
        return self._actor

    @actor.setter
    def actor(self, value: str) -> None:
        # Bind-once: a session serves one command for one actor, so
        # rebinding mid-flight would silently re-attribute later
        # writes. Same-value rebind is a no-op; anything else refuses.
        if not value.strip():
            refuse("actor_required", "session actor must be a non-blank code")
        if self._actor and value != self._actor:
            refuse(
                "actor_rebind",
                f"session actor is already bound to {self._actor!r}",
                bound=self._actor,
            )
        self._actor = value

    @classmethod
    def connect(cls, path: Path, *, create: bool = False) -> Session:
        if path != Path(":memory:") and not path.exists() and not create:
            fail("db_missing", f"database {path} does not exist; run init first", path=str(path))
        if path != Path(":memory:"):
            path.parent.mkdir(parents=True, exist_ok=True)
        existed = path.exists()
        conn = sqlite3.connect(str(path), isolation_level=None, timeout=30.0)
        conn.row_factory = sqlite3.Row
        register_decimal_sql(conn)
        # NORMAL keeps WAL durability against application crashes while
        # avoiding an fsync per small audited transaction.
        for pragma in (
            "foreign_keys = ON",
            "busy_timeout = 30000",
            "journal_mode = WAL",
            "synchronous = NORMAL",
        ):
            conn.execute(f"PRAGMA {pragma}")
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

    def _sync_depth(self) -> None:
        """Depth mirrors SQLite's own transaction state after a settle."""
        self._depth = 1 if self._conn.in_transaction else 0

    def _require_open(self) -> None:
        if self._closed:
            refuse("session_closed", "database session is closed")

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """Outermost block takes the write lock; nested blocks savepoint."""
        self._require_open()
        if self._depth == 0:
            changes_before = self._conn.total_changes
            self._conn.execute("BEGIN IMMEDIATE")
            self._depth = 1
            try:
                yield self
            except BaseException:
                try:
                    self._conn.execute("ROLLBACK")
                finally:
                    self._sync_depth()
                raise
            try:
                self._conn.execute("COMMIT")
            except BaseException:
                # A failed COMMIT (deferred constraint, busy) leaves
                # the transaction live; roll it back so depth and
                # in_transaction agree and the session stays usable.
                with suppress(sqlite3.Error):
                    self._conn.execute("ROLLBACK")
                raise
            finally:
                self._sync_depth()
            if self._conn.total_changes != changes_before:
                self._committed_writes += 1
        else:
            name = f"sp_{self._depth}"
            self._conn.execute(f"SAVEPOINT {name}")
            self._depth += 1
            try:
                yield self
            except BaseException:
                try:
                    self._conn.execute(f"ROLLBACK TO {name}")
                    self._conn.execute(f"RELEASE {name}")
                finally:
                    self._depth -= 1
                raise
            try:
                self._conn.execute(f"RELEASE {name}")
            finally:
                self._depth -= 1

    def execute(self, sql: str, params: Params = ()) -> sqlite3.Cursor:
        self._require_open()
        bound = params if isinstance(params, dict) else tuple(params)
        return self._conn.execute(sql, bound)

    def fetchall(self, sql: str, params: Params = ()) -> list[dict[str, object]]:
        return [dict(row) for row in self.execute(sql, params).fetchall()]

    def fetchone(self, sql: str, params: Params = ()) -> dict[str, object] | None:
        fetchone_row = self.execute(sql, params).fetchone()
        return dict(fetchone_row) if fetchone_row is not None else None

    def fetch_aggregate(self, sql: str, params: Params = ()) -> Row:
        """Fetch an aggregate query that must answer exactly one row.

        Aggregate queries without GROUP BY always return a row; a
        missing row is database inconsistency and fails typed
        (exit 2) here once, instead of every caller narrowing the
        optional fetchone result or silently substituting zero.
        """
        return require_row(self.fetchone(sql, params), "aggregate")

    def scalar_int(self, sql: str, params: Params = (), column: str = "n") -> int:
        """One integer aggregate (COUNT/SUM) without fetchone boilerplate."""
        return row_int(self.fetch_aggregate(sql, params), column)

    def schema_version(self) -> int:
        return current_version(self._conn)

    def migrate(self) -> int:
        self._require_open()
        return apply_migrations(self._conn)

    def _resolve_actor(self, actor: str) -> str:
        resolved = actor or self.actor
        if not resolved:
            refuse("actor_required", "audited writes need an actor bound to the session")
        return resolved

    def _prev_hash(self) -> str:
        """The hash the next audit row chains onto, or a refusal.

        A log holding only legacy empty-hash rows anchors the first
        chained row to the genesis value; an unchained row after
        chained rows, or a malformed head hash, refuses the write
        instead of forking the chain around the damage.
        """
        last = self.fetchone("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1")
        if last is None or last["entry_hash"] == "":
            if last is not None and self.scalar_int(
                "SELECT COUNT(*) AS n FROM audit_log WHERE entry_hash <> ''"
            ):
                refuse(
                    "audit_chain_broken",
                    "latest audit row is unchained after chained rows;"
                    " refusing to fork the audit chain",
                )
            return AUDIT_GENESIS_HASH
        head = last["entry_hash"]
        if audit_hash_valid(head):
            return head
        refuse(
            "audit_chain_broken", "latest audit entry hash is malformed; refusing to chain onto it"
        )

    def audit(
        self, actor: str, action: str, entity: str, entity_id: int = 0, detail: str = ""
    ) -> None:
        """Append one hash-chained audit row in the write transaction.

        The predecessor is read and the entry hash computed inside
        the transaction (a savepoint when nested in the write it
        describes, ``BEGIN IMMEDIATE`` when standalone), so two
        writers cannot both chain onto the same predecessor and a
        rolled-back write leaves no orphan link.
        """
        actor = self._resolve_actor(actor)
        with self.transaction():
            prev_hash = self._prev_hash()
            created_at = now_iso()
            entry_hash = audit_entry_hash(
                prev_hash=prev_hash,
                actor=actor,
                action=action,
                entity=entity,
                entity_id=entity_id,
                detail=detail,
                created_at=created_at,
            )
            self.execute(
                "INSERT INTO audit_log(actor, action, entity, entity_id, detail,"
                " created_at, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (actor, action, entity, entity_id, detail, created_at, prev_hash, entry_hash),
            )

    def verify_audit_chain(self) -> dict[str, object]:
        """Verify the whole audit chain, first broken link stated."""
        cursor = self.execute(AUDIT_SELECT + " ORDER BY id ASC")
        return verify_audit_rows(dict(row) for row in cursor)

    def _write(self, table: str, sql: str, params: Params) -> sqlite3.Cursor:
        """One choke-point write; an integrity clash refuses typed."""
        try:
            return self.execute(sql, params)
        except sqlite3.IntegrityError as exc:
            raise refused("integrity_error", f"{table}: {exc}") from exc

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
        sql = declared_sql("INSERT INTO ", table, "(", ", ".join(columns), ") VALUES (", marks, ")")
        with self.transaction():
            cursor = self._write(table, sql, [values[name] for name in columns])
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
        detail: str = "",
    ) -> None:
        """Update one row, optionally guarded by expected current values.

        The audit detail states ``field: old->new`` per changed
        field, read inside the same transaction: a trail that only
        names fields cannot answer what a value was before, which
        is the first question an auditor asks. A caller may append
        its own context (the debit note an accrual was invoiced
        on) after the field changes.
        """
        check_table(table)
        if not values:
            fail("empty_update", "no fields to update")
        assignments = ", ".join(f"{check_column(name)} = ?" for name in values)
        params: list[Value] = list(values.values())
        where = "id = ?"
        params.append(row_id)
        for name, expected in (expect or {}).items():
            where += f" AND {check_column(name)} IS ?"
            params.append(expected)
        sql = declared_sql("UPDATE ", table, " SET ", assignments, " WHERE ", where)
        columns = ", ".join(check_column(name) for name in sorted(values))
        with self.transaction():
            before = self.fetchone(
                declared_sql("SELECT ", columns, " FROM ", table, " WHERE id = ?"), (row_id,)
            )
            cursor = self._write(table, sql, params)
            if cursor.rowcount == 0:
                refuse(
                    "stale_record",
                    f"{table} {row_id} changed underneath this operation",
                    entity=table,
                    id=row_id,
                )
            changes = "; ".join(
                f"{name}: {audit_value(before.get(name) if before else None)}"
                f"->{audit_value(values[name])}"
                for name in sorted(values)
            )
            self.audit(actor, action, table, row_id, changes + (f" | {detail}" if detail else ""))

    def transition(
        self,
        table: str,
        row_id: int,
        to_status: str,
        *,
        action: str,
        expect_status: str,
        actor: str = "",
        detail: str = "",
    ) -> None:
        """Move one row to a new status, guarded by its current one.

        Status-only transitions are the common write; stating the
        from/to pair once here keeps each domain transition a single
        line naming its table, action and expected current status,
        through the same audited update path.
        """
        self.update(
            table,
            row_id,
            {"status": to_status},
            action=action,
            actor=actor,
            expect={"status": expect_status},
            detail=detail,
        )

    def _corrupt_setting(self, key: str, kind: str, raw: str) -> NoReturn:
        """A hand-edited setting row is unusable environment (exit 2)."""
        raise unusable(
            "corrupt_setting", f"setting {key} is not {kind}: {raw!r}", key=key
        ) from None

    def _setting_row(self, key: str) -> Row | None:
        return self.fetchone("SELECT value FROM settings WHERE key = ?", (key,))

    def get_setting(self, key: str, default: str = "") -> str:
        row = self._setting_row(key)
        return str(row["value"]) if row else default

    def _setting_parsed(
        self,
        key: str,
        default: Callable[[], _T],
        parse: Callable[[str], _T],
        kind: str,
        errors: type[Exception],
    ) -> _T:
        """A typed setting; a corrupt stored value refuses typed.

        Settings validate on write, but a hand-edited or legacy row
        must fail as unusable environment (exit 2), never as a bare
        ValueError traceback at the command boundary.
        """
        raw = self.get_setting(key)
        if not raw:
            # The default is built only here: a decimal default string
            # is parsed only when the setting is actually unset.
            return default()
        try:
            return parse(raw)
        except errors:
            self._corrupt_setting(key, kind, raw)

    def setting_int(self, key: str, default: int) -> int:
        return self._setting_parsed(key, lambda: default, int, "an integer", ValueError)

    def setting_decimal(self, key: str, default: str) -> Decimal:
        return self._setting_parsed(
            key, lambda: Decimal(default), Decimal, "a decimal", InvalidOperation
        )

    def set_setting(self, key: str, value: str, *, actor: str = "") -> None:
        """Settings writes use the same audited path as every other write.

        The detail states ``key: old->new`` like every other update;
        an unset key reads as ``<unset>`` so a first write is
        distinguishable from overwriting an empty value.
        """
        with self.transaction():
            before = self._setting_row(key)
            self.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            old = audit_value(before["value"]) if before else "<unset>"
            self.audit(actor, "settings.set", "settings", 0, f"{key}: {old}->{audit_value(value)}")

    def table_counts(self) -> dict[str, int]:
        # One set-based query: a UNION ALL count per declared table,
        # identifiers from the frozen TABLES set only.
        tables = sorted(TABLES - {"schema_meta"})
        sql = " UNION ALL ".join(
            declared_sql("SELECT '", table, "' AS name, COUNT(*) AS n FROM ", table)
            for table in tables
        )
        return {str(row["name"]): row_int(row, "n") for row in self.fetchall(sql)}
