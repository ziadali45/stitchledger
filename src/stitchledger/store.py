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
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from types import TracebackType
from typing import Protocol, cast

from stitchledger.errors import fail, refuse, refused, unusable
from stitchledger.migrations import TABLES, apply_migrations, current_version

_IDENT = re.compile(r"^[a-z][a-z0-9_]*$")
Value = str | int | None
Params = Sequence[Value] | dict[str, Value]


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_table(table: str) -> str:
    if table not in TABLES:
        fail("bad_table", f"unknown table {table!r}")
    return table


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


def row_int(row: Row, key: str) -> int:
    """Typed integer column access; a wrong stored type fails loudly."""
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, int):
        fail("bad_row_value", f"column {key} is not an integer", column=key)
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
        fail("bad_row_value", f"column {key} is not text", column=key)
    return value


def _audit_value(value: object) -> str:
    """One audit-detail value, quoted and bounded.

    Long text (a waiver reason, a note) truncates with its length
    stated, so one update cannot flood the trail; the row itself
    still carries the full current value.
    """
    text = repr(value)
    return text if len(text) <= 82 else f"{text[:79]}...({len(text)} chars)"


def _dec(value: object) -> Decimal | None:
    """One SQL value as an exact Decimal; NULL stays NULL.

    Decimal quantities are stored as text so no binary float ever
    enters a sum. A stored value that is not a decimal is a corrupt
    ledger: the conversion raises and the CLI boundary renders the
    typed database envelope instead of silently treating it as zero
    the way ``CAST(... AS REAL)`` would.
    """
    if value is None:
        return None
    return Decimal(str(value))


def _dec_text(value: Decimal) -> str:
    """Exact decimal as plain text, trailing zeros trimmed, never exponent."""
    if value == 0:
        return "0"
    return format(value.normalize(), "f")


class _DecimalAggregate(Protocol):
    """SQLite aggregate returning exact decimal text (or NULL).

    The typeshed aggregate protocol narrows ``finalize`` to ``int``;
    SQLite itself accepts text, which is the whole point here --
    exact decimals travel as text, never as binary floats. The cast
    at registration states the runtime contract honestly.
    """

    def step(self, value: object) -> None: ...

    def finalize(self) -> str | None: ...


class _DecSum:
    """``dec_sum(x)``: exact SUM over text decimals, NULL when no rows."""

    def __init__(self) -> None:
        self.total: Decimal | None = None

    def step(self, value: object) -> None:
        number = _dec(value)
        if number is not None:
            self.total = number if self.total is None else self.total + number

    def finalize(self) -> str | None:
        return None if self.total is None else _dec_text(self.total)


class _DecAvg(_DecSum):
    """``dec_avg(x[, places])``: exact mean, NULL when no rows.

    AVG() answers a binary float and CAST(... AS INTEGER) truncates
    the mean; this aggregate keeps the mean in Decimal end to end,
    skipping NULLs the way AVG does. Places defaults to two; a
    stated places rounds the exact mean once, never through a
    two-place intermediate.
    """

    def __init__(self) -> None:
        super().__init__()
        self.count = 0
        self.places = 2

    def step(self, value: object, places: object = 2) -> None:
        self.places = int(str(places))
        if _dec(value) is not None:
            self.count += 1
        super().step(value)

    def finalize(self) -> str | None:
        if not self.count or self.total is None:
            return None
        mean = self.total / self.count
        quantum = Decimal(1).scaleb(-self.places)
        return format(mean.quantize(quantum, rounding=ROUND_HALF_UP), "f")


class _DecExtreme:
    """``dec_max(x)`` / ``dec_min(x)``: exact extreme, NULL when no rows."""

    def __init__(self, *, largest: bool) -> None:
        self.largest = largest
        self.best: Decimal | None = None

    def step(self, value: object) -> None:
        number = _dec(value)
        if number is None:
            return
        if self.best is None or (number > self.best if self.largest else number < self.best):
            self.best = number

    def finalize(self) -> str | None:
        return None if self.best is None else _dec_text(self.best)


def _dec_mul(*values: object) -> str | None:
    """``dec_mul(a, b, ...)``: exact product, NULL if any factor is NULL."""
    product = Decimal(1)
    for value in values:
        number = _dec(value)
        if number is None:
            return None
        product *= number
    return _dec_text(product)


def _dec_div(numerator: object, denominator: object) -> str | None:
    """``dec_div(a, b)``: exact quotient; NULL for NULL or zero divisor."""
    top, bottom = _dec(numerator), _dec(denominator)
    if top is None or bottom is None or bottom == 0:
        return None
    return _dec_text(top / bottom)


def _dec_sub(left: object, right: object) -> str | None:
    """``dec_sub(a, b)``: exact difference, NULL if either side is NULL."""
    first, second = _dec(left), _dec(right)
    if first is None or second is None:
        return None
    return _dec_text(first - second)


def _dec_round(value: object, places: object) -> str | None:
    """``dec_round(x, n)``: half-up quantize keeping the stated scale."""
    number = _dec(value)
    if number is None or places is None:
        return None
    quantum = Decimal(1).scaleb(-int(str(places)))
    return format(number.quantize(quantum, rounding=ROUND_HALF_UP), "f")


def _dec_collate(left: object, right: object) -> int:
    """``COLLATE DEC``: order text decimals by value, not lexicographically."""
    first, second = Decimal(str(left)), Decimal(str(right))
    return (first > second) - (first < second)


def register_decimal_sql(conn: sqlite3.Connection) -> None:
    """Install the exact-decimal SQL surface on one connection.

    Boards and reports aggregate metres, kilograms, minutes and
    consumption with ``dec_sum``/``dec_avg``/``dec_max``/``dec_mul``/``dec_div``/
    ``dec_sub``/``dec_round`` and compare or order with
    ``COLLATE DEC``; ``CAST(... AS REAL)`` is banned because binary
    floats silently round the ledger's exact quantities.
    """
    create_aggregate = cast(
        Callable[[str, int, Callable[[], _DecimalAggregate]], None], conn.create_aggregate
    )
    create_aggregate("dec_sum", 1, _DecSum)
    create_aggregate("dec_avg", -1, _DecAvg)
    create_aggregate("dec_max", 1, lambda: _DecExtreme(largest=True))
    create_aggregate("dec_min", 1, lambda: _DecExtreme(largest=False))
    conn.create_function("dec_mul", -1, _dec_mul)
    conn.create_function("dec_div", 2, _dec_div)
    conn.create_function("dec_sub", 2, _dec_sub)
    conn.create_function("dec_round", 2, _dec_round)
    conn.create_collation("DEC", _dec_collate)


def check_column(column: str) -> str:
    if not _IDENT.match(column):
        fail("bad_column", f"unknown column {column!r}")
    return column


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
                    self._depth = 1 if self._conn.in_transaction else 0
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
                self._depth = 1 if self._conn.in_transaction else 0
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
        sql = f"UPDATE {table} SET {assignments} WHERE {where}"  # noqa: S608
        columns = ", ".join(check_column(name) for name in sorted(values))
        with self.transaction():
            before = self.fetchone(
                f"SELECT {columns} FROM {table} WHERE id = ?",  # noqa: S608
                (row_id,),
            )
            try:
                cursor = self.execute(sql, params)
            except sqlite3.IntegrityError as exc:
                raise refused("integrity_error", f"{table}: {exc}") from exc
            if cursor.rowcount == 0:
                refuse(
                    "stale_record",
                    f"{table} {row_id} changed underneath this operation",
                    entity=table,
                    id=row_id,
                )
            changes = "; ".join(
                f"{name}: {_audit_value(before.get(name) if before else None)}"
                f"->{_audit_value(values[name])}"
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

    def get_setting(self, key: str, default: str = "") -> str:
        get_setting_row = self.fetchone("SELECT value FROM settings WHERE key = ?", (key,))
        return str(get_setting_row["value"]) if get_setting_row else default

    def setting_int(self, key: str, default: int) -> int:
        """Integer setting, typed refusal when the stored value is corrupt.

        Settings validate on write, but a hand-edited or legacy row
        must fail as unusable environment (exit 2), never as a bare
        ValueError traceback at the command boundary.
        """
        raw = self.get_setting(key)
        if not raw:
            return default
        try:
            return int(raw)
        except ValueError:
            raise unusable(
                "corrupt_setting", f"setting {key} is not an integer: {raw!r}", key=key
            ) from None

    def setting_decimal(self, key: str, default: str) -> Decimal:
        """Decimal setting with the same corrupt-row contract as ints."""
        raw = self.get_setting(key)
        if not raw:
            return Decimal(default)
        try:
            return Decimal(raw)
        except InvalidOperation:
            raise unusable(
                "corrupt_setting", f"setting {key} is not a decimal: {raw!r}", key=key
            ) from None

    def set_setting(self, key: str, value: str, *, actor: str = "") -> None:
        """Settings writes use the same audited path as every other write.

        The detail states ``key: old->new`` like every other update;
        an unset key reads as ``<unset>`` so a first write is
        distinguishable from overwriting an empty value.
        """
        with self.transaction():
            before = self.fetchone("SELECT value FROM settings WHERE key = ?", (key,))
            self.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            old = _audit_value(before["value"]) if before else "<unset>"
            self.audit(actor, "settings.set", "settings", 0, f"{key}: {old}->{_audit_value(value)}")

    def table_counts(self) -> dict[str, int]:
        # One set-based query: a UNION ALL count per declared table,
        # identifiers from the frozen TABLES set only.
        tables = sorted(TABLES - {"schema_meta"})
        sql = " UNION ALL ".join(
            f"SELECT '{table}' AS name, COUNT(*) AS n FROM {table}"  # noqa: S608
            for table in tables
        )
        return {str(row["name"]): row_int(row, "n") for row in self.fetchall(sql)}
