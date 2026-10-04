"""Backup and bundle commands: the data-portability surface.

Kept apart from ``commands_core`` because these handlers own filesystem
effects (atomic 0600 backup/restore, schema-contract bundle files)
rather than database queries.
"""

from __future__ import annotations

import contextlib
import re
import shutil
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

from stitchledger import validate as v
from stitchledger.atomic_files import (
    atomic_private_file,
    copy_atomic_0600,
    refuse_live_database_path,
)
from stitchledger.bundle import (
    check_bundle,
    contract_schema,
    export_bundle,
    import_bundle,
    load_bundle,
)
from stitchledger.command_types import Arg, Command, Context, bound, req
from stitchledger.errors import StitchError, fail, refuse, refused
from stitchledger.migrations import LATEST_VERSION, MIGRATIONS, TABLES
from stitchledger.render import Payload
from stitchledger.specs import BY_TABLE
from stitchledger.sql_fragments import table_sql
from stitchledger.store import Session
from stitchledger.store_audit import AUDIT_SELECT, verify_audit_rows

admin = bound("admin")

# Table names a database declares, system tables aside; the backup
# gate, the verify probe and the live side all read the same set.
_TABLES_SQL = "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"


def _path(values: dict[str, object]) -> Path:
    """The --path argument as a bounded text path."""
    return Path(v.require_text(values["path"], "path", max_len=500))


def _backup_create(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    target = _path(values)
    refuse_live_database_path(session, target, "backup")
    # SQLite's backup API is the producer; fsync is declared
    # because the result is a database file, not a reproducible
    # export.
    atomic_private_file(target, session.backup_to, fsync=True)
    with session.transaction():
        session.audit(ctx.actor, "backup.create", "backup", 0, str(target))
    return {
        "path": str(target),
        "bytes": target.stat().st_size,
        "schema_version": session.schema_version(),
    }


def _expected_tables(version: int) -> set[str]:
    """Tables the frozen migrations declare up to ``version``."""
    tables: set[str] = set()
    for number, statements in MIGRATIONS:
        if number > version:
            break
        for statement in statements:
            tables.update(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)", statement))
    return tables


@contextmanager
def _probe(source: Path) -> Iterator[sqlite3.Connection]:
    """A backup file opened read-only; unreadable refuses typed.

    The gate and the verify report probe the same file the same
    way: mode=ro so nothing writes, and a database error anywhere
    in the probe is the stable ``backup_corrupt`` refusal.
    """
    probe = sqlite3.connect(f"file:{quote(str(source))}?mode=ro", uri=True)
    try:
        yield probe
    except sqlite3.DatabaseError as exc:
        raise refused("backup_corrupt", f"backup is not a readable database: {exc}") from exc
    finally:
        probe.close()


def _validate_backup(source: Path, actor: str) -> int:
    """Prove a backup is a sound factory database before any swap.

    Integrity alone is not enough: a readable SQLite file from
    another application, a backup with broken foreign keys, a
    schema missing tables its version declares, or one where the
    restoring actor is not an active admin (the swap would lock
    the factory out of its own ledger) all refuse here, while the
    live database is still untouched.
    """
    with _probe(source) as probe:
        integrity = probe.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            refuse("backup_corrupt", "backup failed integrity check")
        present = {str(row[0]) for row in probe.execute(_TABLES_SQL)}
        if "schema_meta" not in present:
            refuse("backup_shape", "backup has no schema_meta table; not a factory database")
        version_row = probe.execute("SELECT MAX(version) FROM schema_meta").fetchone()
        version = int(version_row[0]) if version_row and version_row[0] else 0
        if version == 0 or version > LATEST_VERSION:
            refuse("backup_version", f"backup schema version {version} is not supported")
        missing = sorted(_expected_tables(version) - present)
        if missing:
            refuse(
                "backup_shape",
                f"backup schema v{version} is missing table(s): {', '.join(missing)}",
                missing=missing,
            )
        unknown = sorted(present - TABLES)
        if unknown:
            refuse(
                "backup_shape",
                f"backup carries unknown table(s): {', '.join(unknown)}",
                unknown=unknown,
            )
        broken = probe.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            refuse(
                "backup_foreign_keys",
                f"backup has {len(broken)} broken foreign key reference(s)",
                violations=len(broken),
            )
        actor_row = probe.execute(
            "SELECT role, status FROM actors WHERE code = ?", (actor,)
        ).fetchone()
        if actor_row is None or actor_row[0] != "admin" or actor_row[1] != "active":
            refuse(
                "backup_actor",
                f"actor {actor!r} is not an active admin in the backup;"
                " restoring would lock the factory out",
                actor=actor,
            )
        return version


# Bookkeeping tables whose live counts move without the ledger
# diverging: ``backup create`` audits into the live database after
# the backup file is written, so a just-taken backup always trails
# live ``audit_log`` by that entry, and an idempotency reservation
# for the verify request itself lands in ``idempotency_keys``
# before the handler runs. Their deltas are reported, but they
# never make a sound backup "diverged" on their own.
_VOLATILE_TABLES = frozenset({"audit_log", "idempotency_keys"})


def _row_counts(present: set[str], count: Callable[[str], int]) -> dict[str, int]:
    """Per-table row counts; ``table_sql`` allowlists every name.

    Callers pass only tables ``_validate_backup`` (backup side) or
    the frozen migrations (live side) have already vouched for, so
    a name read from an untrusted file never reaches SQL unchecked.
    """
    return {table: count(table) for table in sorted(present)}


def _count_deltas(
    backup_counts: dict[str, int], live_counts: dict[str, int], tables: set[str]
) -> dict[str, dict[str, int | None]]:
    """Count deltas for ``tables``; ``delta`` is live minus backup.

    A table present on one side only reports ``None`` for the
    absent side and for the delta: inventing a zero would state a
    count nobody measured.
    """
    deltas: dict[str, dict[str, int | None]] = {}
    for table in sorted(tables):
        backup = backup_counts.get(table)
        live = live_counts.get(table)
        if backup == live:
            continue
        delta = live - backup if backup is not None and live is not None else None
        deltas[table] = {"backup": backup, "live": live, "delta": delta}
    return deltas


def _backup_verify(ctx: Context, source: Path) -> tuple[Payload, int]:
    """Verify a backup against the live database, swapping nothing.

    ``_validate_backup`` is the gate, exactly as for a restore:
    corrupt, truncated, foreign, wrong-version, foreign-key-broken
    or actor-locking files refuse typed with its stable codes
    before any answer is composed. A file that passes is then
    probed read-only for the report itself — integrity and
    foreign-key results restated, schema version against
    ``LATEST_VERSION``, the audit hash chain walked by the shared
    ``verify_audit_rows``, per-table row counts, and a diff
    against live. Nothing writes: the probe is ``mode=ro``, the
    live side is only counted, and no audit entry is appended, so
    verifying cannot move the counts it reports.

    Exit contract mirrors ``bundle check``'s partial answer: 0
    when the backup is sound and matches live (volatile
    bookkeeping aside, see ``_VOLATILE_TABLES``), 1 when it is
    sound but diverged — or readable yet unsound, which in
    practice means a broken audit chain, the one soundness check
    the restore gate does not already refuse on. The payload
    states which: ``sound``, ``diverged`` and the diff itself.
    """
    version = _validate_backup(source, ctx.actor)
    session = ctx.db()
    with _probe(source) as probe:
        probe.row_factory = sqlite3.Row
        integrity = [str(row[0]) for row in probe.execute("PRAGMA integrity_check")]
        foreign_key_violations = len(probe.execute("PRAGMA foreign_key_check").fetchall())
        present = {str(row[0]) for row in probe.execute(_TABLES_SQL)}
        backup_counts = _row_counts(
            present,
            lambda table: int(
                probe.execute(table_sql("SELECT COUNT(*) FROM {table}", table)).fetchone()[0]
            ),
        )
        # The gate passed moments ago, so a database error here is
        # the file changing under the probe; _probe refuses it with
        # the same stable code the gate uses, never a bare crash.
        audit_rows = [dict(row) for row in probe.execute(AUDIT_SELECT + " ORDER BY id ASC")]
    live_present = {str(row["name"]) for row in session.fetchall(_TABLES_SQL)}
    live_counts = _row_counts(
        live_present,
        lambda table: session.scalar_int(table_sql("SELECT COUNT(*) AS n FROM {table}", table)),
    )
    chain = verify_audit_rows(audit_rows)
    only_in_backup = sorted((present - live_present) - _VOLATILE_TABLES)
    only_in_live = sorted((live_present - present) - _VOLATILE_TABLES)
    deltas = _count_deltas(backup_counts, live_counts, (present & live_present) - _VOLATILE_TABLES)
    volatile_deltas = _count_deltas(
        backup_counts, live_counts, (present | live_present) & _VOLATILE_TABLES
    )
    sound = integrity == ["ok"] and foreign_key_violations == 0 and chain["valid"] is True
    diverged = bool(only_in_backup or only_in_live or deltas)
    payload: Payload = {
        "path": str(source),
        "valid": sound and not diverged,
        "sound": sound,
        "diverged": diverged,
        "integrity_check": "; ".join(integrity),
        "foreign_key_violations": foreign_key_violations,
        "schema_version": version,
        "latest_schema_version": LATEST_VERSION,
        "schema_current": version == LATEST_VERSION,
        "audit_chain": chain,
        "row_counts": backup_counts,
        "live_row_counts": live_counts,
        "total_rows": sum(backup_counts.values()),
        "live_total_rows": sum(live_counts.values()),
        "diff": {
            "tables_only_in_backup": only_in_backup,
            "tables_only_in_live": only_in_live,
            "row_count_deltas": deltas,
            "differing_tables": sorted(deltas),
            # Entity kinds behind the differing tables, so the
            # answer names the record kind that moved (buyers ->
            # buyer); non-entity tables state their own name.
            "differing_kinds": [
                BY_TABLE[table].name if table in BY_TABLE else table for table in sorted(deltas)
            ],
            "volatile_deltas": volatile_deltas,
        },
    }
    return payload, 0 if payload["valid"] else 1


def _safety_copy(session: Session, target: Path) -> Path:
    """Copy the live database aside before a restore replaces it."""
    safety = target.with_suffix(target.suffix + ".pre-restore")
    atomic_private_file(safety, session.backup_to, fsync=True)
    return safety


def _backup_restore(ctx: Context, values: dict[str, object]) -> Payload | tuple[Payload, int]:
    source = _path(values)
    if not source.exists():
        fail("backup_missing", f"backup {source} does not exist")
    refuse_live_database_path(ctx.db(), source, "backup restore source")
    if values.get("verify") is True:
        # Verify is a mode of this leaf, not a new one: it shares
        # the path argument, the admin permission and the actor
        # gate, and short-circuits before the safety copy and swap
        # below, so nothing is written on either side.
        return _backup_verify(ctx, source)
    version = _validate_backup(source, ctx.actor)
    session = ctx.db()
    target = ctx.settings.db_path
    safety = _safety_copy(session, target)
    session.close()
    ctx.session = None
    try:
        # Streaming copy variant, fsync declared: the swap installs
        # a database, so it flushes before replacing like a backup.
        copy_atomic_0600(source, target, copier=shutil.copyfile, fsync=True)
        for suffix in ("-wal", "-shm"):
            side = Path(str(target) + suffix)
            if side.exists():
                side.unlink()
        reopened = Session.connect(target)
        ctx.session = reopened
        reopened.migrate()
        with reopened.transaction():
            reopened.audit(ctx.actor, "backup.restore", "backup", 0, str(source))
    except (OSError, sqlite3.Error, StitchError):
        # A failure mid-swap must not strand the caller sessionless:
        # reopen whatever database is at the target (the original if
        # the copy failed, the restored one if the swap landed) and
        # let the original error surface. The pre-restore safety
        # copy beside the database is the way back either way.
        if ctx.session is None:
            with contextlib.suppress(OSError, sqlite3.Error):
                ctx.session = Session.connect(target)
        raise
    return {
        "path": str(source),
        "database": str(target),
        "schema_version": version,
        "safety_copy": str(safety),
    }


def _bundle_export(ctx: Context, values: dict[str, object]) -> Payload:
    return export_bundle(ctx.db(), _path(values), actor=ctx.actor)


def _bundle_import(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    return import_bundle(ctx.db(), _path(values), actor=ctx.actor)


def _bundle_check(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    # A true simulation against the live database, staged in a
    # transaction that rolls back: the exit code mirrors the import
    # it predicts, and nothing (rows, audit, bundle_imports) lands.
    path = _path(values)
    result = check_bundle(ctx.db(), load_bundle(path))
    return result, 0 if result["valid"] else 1


def data_commands() -> list[Command]:
    # Admin rows: path, handler, arguments, help, mutation.
    rows = (
        ("backup create", _backup_create, (req("path"),), "write a 0600 database backup", True),
        (
            "backup restore",
            _backup_restore,
            (
                req("path"),
                Arg(
                    "verify",
                    kind="bool",
                    help="verify the backup against the live database without restoring",
                ),
            ),
            "restore a verified backup, or verify only with --verify",
            True,
        ),
        ("bundle export", _bundle_export, (req("path"),), "export a schema-contract bundle", True),
        (
            "bundle import",
            _bundle_import,
            (req("path"),),
            "import a bundle with per-row refusals",
            True,
        ),
        (
            "bundle check",
            _bundle_check,
            (req("path"),),
            "validate a bundle contract without applying",
            False,
        ),
        (
            "bundle schema",
            lambda ctx, values: contract_schema(),
            (),
            "print the bundle contract schema",
            False,
        ),
    )
    return [
        admin(path, handler, args, help=help, mutation=mutation)
        for path, handler, args, help, mutation in rows
    ]
