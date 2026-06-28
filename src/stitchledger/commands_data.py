"""Backup and bundle commands: the data-portability surface.

Kept apart from ``commands_core`` because these handlers own filesystem
effects (atomic 0600 backup/restore, schema-contract bundle files)
rather than database queries.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import sqlite3
from pathlib import Path
from urllib.parse import quote

from stitchledger import validate as v
from stitchledger.bundle import (
    check_bundle,
    contract_schema,
    export_bundle,
    import_bundle,
    load_bundle,
    refuse_live_database_path,
)
from stitchledger.command_types import Command, Context, bound, req
from stitchledger.errors import StitchError, fail, refuse, refused
from stitchledger.migrations import LATEST_VERSION, MIGRATIONS, TABLES
from stitchledger.render import Payload
from stitchledger.store import Session

admin = bound("admin")


def _private_tmp(path: Path) -> Path:
    """Create ``path`` empty at 0600 so no copy window is world-readable."""
    if path.exists() or path.is_symlink():
        path.unlink()
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    return path


def _fsync_file(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _backup_create(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    target = Path(v.require_text(values["path"], "path", max_len=500))
    refuse_live_database_path(session, target, "backup")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = _private_tmp(target.with_suffix(target.suffix + ".tmp"))
    try:
        session.backup_to(tmp)
        _fsync_file(tmp)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink()
    os.chmod(target, 0o600)
    with session.transaction():
        session.audit(ctx.actor, "backup.create", "backup", 0, str(target))
    return {"path": str(target), "bytes": target.stat().st_size,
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


def _validate_backup(source: Path, actor: str) -> int:
    """Prove a backup is a sound factory database before any swap.

    Integrity alone is not enough: a readable SQLite file from
    another application, a backup with broken foreign keys, a
    schema missing tables its version declares, or one where the
    restoring actor is not an active admin (the swap would lock
    the factory out of its own ledger) all refuse here, while the
    live database is still untouched.
    """
    probe = sqlite3.connect(f"file:{quote(str(source))}?mode=ro", uri=True)
    try:
        integrity = probe.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            refuse("backup_corrupt", "backup failed integrity check")
        present = {
            str(row[0])
            for row in probe.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
                " AND name NOT LIKE 'sqlite_%'"
            )
        }
        if "schema_meta" not in present:
            refuse("backup_shape", "backup has no schema_meta table; not a factory database")
        version_row = probe.execute("SELECT MAX(version) FROM schema_meta").fetchone()
        version = int(version_row[0]) if version_row and version_row[0] else 0
        if version == 0 or version > LATEST_VERSION:
            refuse("backup_version", f"backup schema version {version} is not supported")
        missing = sorted(_expected_tables(version) - present)
        if missing:
            refuse("backup_shape",
                f"backup schema v{version} is missing table(s): {', '.join(missing)}",
                missing=missing,
            )
        unknown = sorted(present - TABLES)
        if unknown:
            refuse("backup_shape", f"backup carries unknown table(s): {', '.join(unknown)}",
                unknown=unknown,
            )
        broken = probe.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            refuse("backup_foreign_keys",
                f"backup has {len(broken)} broken foreign key reference(s)",
                violations=len(broken),
            )
        actor_row = probe.execute(
            "SELECT role, status FROM actors WHERE code = ?", (actor,)
        ).fetchone()
        if actor_row is None or actor_row[0] != "admin" or actor_row[1] != "active":
            refuse("backup_actor",
                f"actor {actor!r} is not an active admin in the backup;"
                " restoring would lock the factory out", actor=actor,
            )
        return version
    except sqlite3.DatabaseError as exc:
        raise refused("backup_corrupt", f"backup is not a readable database: {exc}") from exc
    finally:
        probe.close()


def _safety_copy(session: Session, target: Path) -> Path:
    """Copy the live database aside before a restore replaces it."""
    safety = target.with_suffix(target.suffix + ".pre-restore")
    tmp = _private_tmp(safety.with_suffix(safety.suffix + ".tmp"))
    try:
        session.backup_to(tmp)
        _fsync_file(tmp)
        os.replace(tmp, safety)
    finally:
        if tmp.exists():
            tmp.unlink()
    os.chmod(safety, 0o600)
    return safety


def _backup_restore(ctx: Context, values: dict[str, object]) -> Payload:
    source = Path(v.require_text(values["path"], "path", max_len=500))
    if not source.exists():
        fail("backup_missing", f"backup {source} does not exist")
    refuse_live_database_path(ctx.db(), source, "backup restore source")
    version = _validate_backup(source, ctx.actor)
    session = ctx.db()
    target = ctx.settings.db_path
    safety = _safety_copy(session, target)
    session.close()
    ctx.session = None
    tmp = target.with_suffix(target.suffix + ".restore-tmp")
    try:
        _private_tmp(tmp)
        shutil.copyfile(source, tmp)
        _fsync_file(tmp)
        os.replace(tmp, target)
        os.chmod(target, 0o600)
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
    finally:
        if tmp.exists():
            tmp.unlink()
    return {"path": str(source),
        "database": str(target),
        "schema_version": version,
        "safety_copy": str(safety),
    }


def _bundle_export(ctx: Context, values: dict[str, object]) -> Payload:
    return export_bundle(
        ctx.db(), Path(v.require_text(values["path"], "path", max_len=500)), actor=ctx.actor
    )


def _bundle_import(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    return import_bundle(
        ctx.db(), Path(v.require_text(values["path"], "path", max_len=500)), actor=ctx.actor
    )


def _bundle_check(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    # A true simulation against the live database, staged in a
    # transaction that rolls back: the exit code mirrors the import
    # it predicts, and nothing (rows, audit, bundle_imports) lands.
    path = Path(v.require_text(values["path"], "path", max_len=500))
    result = check_bundle(ctx.db(), load_bundle(path))
    return result, 0 if result["valid"] else 1


def data_commands() -> list[Command]:
    return [ admin( "backup create",
            _backup_create,
            (req("path"),), mutation=True,
            help="write a 0600 database backup",
        ),
        admin( "backup restore",
            _backup_restore,
            (req("path"),), mutation=True,
            help="restore a verified backup",
        ),
        admin( "bundle export",
            _bundle_export,
            (req("path"),), mutation=True,
            help="export a schema-contract bundle",
        ),
        admin( "bundle import",
            _bundle_import,
            (req("path"),), mutation=True,
            help="import a bundle with per-row refusals",
        ),
        admin( "bundle check",
            _bundle_check,
            (req("path"),),
            help="validate a bundle contract without applying",
        ),
        admin( "bundle schema",
            lambda ctx, values: contract_schema(),
            help="print the bundle contract schema",
        ),
    ]
