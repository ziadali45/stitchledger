"""SQLite session: one write choke point, nested transactions, audit.

Every multi-row write runs inside ``BEGIN IMMEDIATE``; nested transaction
blocks join the outer one through savepoints. All inserts and updates go
through :meth:`Session.insert` / :meth:`Session.update`, which validate
identifiers against a closed allowlist, bind every value, and write the
audit row in the same transaction as the change it describes.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import TracebackType

from stitchledger.errors import fail, out_of_range, refuse, refused, unusable
from stitchledger.migrations import TABLES, apply_migrations, current_version
from stitchledger.sql_fragments import declared_sql
from stitchledger.store_decimal import register_decimal_sql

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


def check_column(column: str) -> str:
    if not _IDENT.match(column):
        fail("bad_column", f"unknown column {column!r}")
    return column


# The first chained row anchors to this genesis value, whether the
# log was empty or held only legacy (pre-v15, empty-hash) rows. The
# legacy segment is reported as such and never backfilled: minting
# hashes at migration time would claim protection the rows never had.
AUDIT_GENESIS_HASH = "0" * 64
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_AUDIT_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_AUDIT_STAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def audit_entry_hash(
    *,
    prev_hash: str,
    actor: str,
    action: str,
    entity: str,
    entity_id: int,
    detail: str,
    created_at: str,
) -> str:
    """Canonical SHA-256 of one audit entry and its predecessor.

    The field list is JSON-encoded under a versioned domain prefix,
    so no field content (a detail carrying separators, quotes or
    newlines) can shift a boundary and alias another entry. The row
    id is not an input: it is assigned by the insert itself, and
    the prev-hash link already fixes the entry's position.
    """
    canonical = json.dumps(
        [prev_hash, actor, action, entity, entity_id, detail, created_at],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(f"stitchledger/audit/v1\n{canonical}".encode()).hexdigest()


def _entry_hash(prev_hash: str, actor: str, action: str, entity: str,
                entity_id: int, detail: str, created_at: str) -> str:
    """Positional field order for internal callers; see audit_entry_hash."""
    return audit_entry_hash(prev_hash=prev_hash, actor=actor, action=action,
                            entity=entity, entity_id=entity_id, detail=detail,
                            created_at=created_at)


def _audit_bound(value: str, field: str, *, end: bool) -> str:
    """One since/until bound as a half-open ``created_at`` limit.

    A date names the whole UTC day; a ``...Z`` timestamp names that
    second. Both become an exclusive upper bound for ``until`` by
    stepping one unit past, so comparisons stay exact string
    comparisons against the stored second-precision stamps.
    """
    if not value:
        return ""
    try:
        if _AUDIT_DATE_RE.match(value):
            moment = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            step = timedelta(days=1)
        elif _AUDIT_STAMP_RE.match(value):
            moment = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            step = timedelta(seconds=1)
        else:
            fail("bad_date", f"{field} must be YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ", field=field)
        if end:
            moment += step
    except (ValueError, OverflowError):
        fail("bad_date", f"{field} is not a real date or timestamp", field=field)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def audit_filter(
    *,
    actor: str = "",
    entity: str = "",
    action: str = "",
    entity_id: int | None = None,
    since: str = "",
    until: str = "",
) -> tuple[str, tuple[Value, ...]]:
    """The shared audit-list/export WHERE fragment and bound values.

    One home for the filter set so list and export cannot drift:
    every value travels as a bound parameter, empty text and a
    ``None`` entity id mean "no constraint", and since/until are
    the half-open bounds :func:`_audit_bound` states.
    """
    since_bound = _audit_bound(since, "since", end=False)
    until_bound = _audit_bound(until, "until", end=True)
    if since_bound and until_bound and since_bound >= until_bound:
        raise out_of_range("since must not be after until", field="since")
    where = (
        " WHERE (? = '' OR actor = ?) AND (? = '' OR entity = ?)"
        " AND (? = '' OR action = ?) AND (? IS NULL OR entity_id = ?)"
        " AND (? = '' OR created_at >= ?) AND (? = '' OR created_at < ?)"
    )
    params: tuple[Value, ...] = (
        actor,
        actor,
        entity,
        entity,
        action,
        action,
        entity_id,
        entity_id,
        since_bound,
        since_bound,
        until_bound,
        until_bound,
    )
    return where, params


def verify_audit_rows(rows: Iterable[Row]) -> dict[str, object]:
    """Verify the hash chain over audit rows in id order.

    Leading empty-hash rows are the legacy pre-chain segment. From
    the first chained row on, every row must carry both hashes,
    link to its predecessor (the genesis value first) and hash to
    its stored entry hash; the first row that does not is the
    broken link, and verification stops there rather than
    reporting downstream rows whose links fail only in cascade.
    Counts state rows examined: ``chained_rows`` is verified
    chained rows before any break, ``total_rows`` every row seen.
    """
    total = 0
    legacy = 0
    chained = 0
    expected_prev = AUDIT_GENESIS_HASH
    head_hash = ""

    def broken(row_id: object, reason: str, **extra: object) -> dict[str, object]:
        return {
            "valid": False,
            "total_rows": total,
            "legacy_rows": legacy,
            "chained_rows": chained,
            "head_hash": head_hash,
            "broken_link": {"id": row_id, "reason": reason, **extra},
        }

    for row in rows:
        total += 1
        row_id = row.get("id")
        prev_hash = row.get("prev_hash")
        entry_hash = row.get("entry_hash")
        if prev_hash == "" and entry_hash == "":
            if chained or head_hash:
                return broken(row_id, "legacy_after_chain")
            legacy += 1
            continue
        actor = row.get("actor")
        action = row.get("action")
        entity = row.get("entity")
        entity_id = row.get("entity_id")
        detail = row.get("detail")
        created_at = row.get("created_at")
        if (
            not isinstance(row_id, int)
            or isinstance(row_id, bool)
            or not isinstance(entity_id, int)
            or isinstance(entity_id, bool)
            or not all(
                isinstance(value, str)
                for value in (prev_hash, entry_hash, actor, action, entity, detail, created_at)
            )
        ):
            return broken(row_id, "malformed_row")
        # Narrowed by the check above; stated for the type checker.
        assert isinstance(prev_hash, str) and isinstance(entry_hash, str)
        assert isinstance(actor, str) and isinstance(action, str)
        assert isinstance(entity, str) and isinstance(detail, str)
        assert isinstance(created_at, str)
        if not prev_hash or not entry_hash:
            return broken(row_id, "missing_hash")
        if not _HASH_RE.match(prev_hash) or not _HASH_RE.match(entry_hash):
            return broken(row_id, "malformed_hash")
        if prev_hash != expected_prev:
            return broken(
                row_id, "prev_mismatch", expected_prev_hash=expected_prev, prev_hash=prev_hash
            )
        recomputed = _entry_hash(prev_hash, actor, action, entity, entity_id, detail, created_at)
        if entry_hash != recomputed:
            return broken(
                row_id, "entry_hash_mismatch", expected_entry_hash=recomputed, entry_hash=entry_hash
            )
        chained += 1
        expected_prev = entry_hash
        head_hash = entry_hash
    return {
        "valid": True,
        "total_rows": total,
        "legacy_rows": legacy,
        "chained_rows": chained,
        "head_hash": head_hash,
        "broken_link": None,
    }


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
        """Append one hash-chained audit row in the write transaction.

        The predecessor is read and the entry hash computed inside
        the transaction (a savepoint when nested in the write it
        describes, ``BEGIN IMMEDIATE`` when standalone), so two
        writers cannot both chain onto the same predecessor and a
        rolled-back write leaves no orphan link. A log holding only
        legacy empty-hash rows anchors the first chained row to the
        genesis value; an unchained row after chained rows, or a
        malformed head hash, refuses the write instead of forking
        the chain around the damage.
        """
        actor = self._resolve_actor(actor)
        with self.transaction():
            last = self.fetchone("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1")
            if last is None:
                prev_hash = AUDIT_GENESIS_HASH
            elif last["entry_hash"] == "":
                if self.scalar_int("SELECT COUNT(*) AS n FROM audit_log WHERE entry_hash <> ''"):
                    refuse(
                        "audit_chain_broken",
                        "latest audit row is unchained after chained rows;"
                        " refusing to fork the audit chain",
                    )
                prev_hash = AUDIT_GENESIS_HASH
            elif isinstance(last["entry_hash"], str) and _HASH_RE.match(last["entry_hash"]):
                prev_hash = last["entry_hash"]
            else:
                refuse(
                    "audit_chain_broken",
                    "latest audit entry hash is malformed; refusing to chain onto it",
                )
            created_at = now_iso()
            entry_hash = _entry_hash(
                prev_hash, actor, action, entity, entity_id, detail, created_at
            )
            self.execute(
                "INSERT INTO audit_log(actor, action, entity, entity_id, detail,"
                " created_at, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (actor, action, entity, entity_id, detail, created_at, prev_hash, entry_hash),
            )

    def verify_audit_chain(self) -> dict[str, object]:
        """Verify the whole audit chain, first broken link stated."""
        cursor = self.execute(
            "SELECT id, actor, action, entity, entity_id, detail, created_at,"
            " prev_hash, entry_hash FROM audit_log ORDER BY id ASC"
        )
        return verify_audit_rows(dict(row) for row in cursor)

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
        sql = declared_sql("UPDATE ", table, " SET ", assignments, " WHERE ", where)
        columns = ", ".join(check_column(name) for name in sorted(values))
        with self.transaction():
            before = self.fetchone(
                declared_sql("SELECT ", columns, " FROM ", table, " WHERE id = ?"), (row_id,)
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
            declared_sql("SELECT '", table, "' AS name, COUNT(*) AS n FROM ", table)
            for table in tables
        )
        return {str(row["name"]): row_int(row, "n") for row in self.fetchall(sql)}
