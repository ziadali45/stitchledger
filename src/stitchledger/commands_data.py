"""Backup and bundle commands: the data-portability surface.

Kept apart from ``commands_core`` because these handlers own filesystem
effects (atomic 0600 backup/restore, schema-contract bundle files)
rather than database queries.
"""

from __future__ import annotations

import contextlib
import os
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
from stitchledger.migrations import LATEST_VERSION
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
    return {"path": str(target),
        "bytes": target.stat().st_size,
        "schema_version": session.schema_version(),
    }


def _backup_restore(ctx: Context, values: dict[str, object]) -> Payload:
    source = Path(v.require_text(values["path"], "path", max_len=500))
    if not source.exists():
        fail("backup_missing", f"backup {source} does not exist")
    refuse_live_database_path(ctx.db(), source, "backup restore source")
    probe = sqlite3.connect(f"file:{quote(str(source))}?mode=ro", uri=True)
    try:
        integrity = probe.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            refuse("backup_corrupt", "backup failed integrity check")
        backup_restore_row = probe.execute("SELECT MAX(version) FROM schema_meta").fetchone()
        version = int(backup_restore_row[0]) if backup_restore_row and backup_restore_row[0] else 0
    except sqlite3.DatabaseError as exc:
        raise refused("backup_corrupt", f"backup is not a readable database: {exc}") from exc
    finally:
        probe.close()
    if version == 0 or version > LATEST_VERSION:
        refuse("backup_version", f"backup schema version {version} is not supported")
    session = ctx.db()
    target = ctx.settings.db_path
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
        with reopened.transaction():
            reopened.audit(ctx.actor, "backup.restore", "backup", 0, str(source))
    except (OSError, sqlite3.Error, StitchError):
        # A failure mid-swap must not strand the caller sessionless:
        # reopen whatever database is at the target (the original if
        # the copy failed, the restored one if the swap landed) and
        # let the original error surface.
        if ctx.session is None:
            with contextlib.suppress(OSError, sqlite3.Error):
                ctx.session = Session.connect(target)
        raise
    return {"path": str(source), "database": str(target), "schema_version": version}


def _bundle_export(ctx: Context, values: dict[str, object]) -> Payload:
    return export_bundle(
        ctx.db(), Path(v.require_text(values["path"], "path", max_len=500)), actor=ctx.actor
    )


def _bundle_import(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    return import_bundle(
        ctx.db(), Path(v.require_text(values["path"], "path", max_len=500)), actor=ctx.actor
    )


def _bundle_check(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    result = check_bundle(load_bundle(Path(v.require_text(values["path"], "path", max_len=500))))
    return result, 0 if result["valid"] else 1


def data_commands() -> list[Command]:
    return [
        admin(
            "backup create",
            _backup_create,
            (req("path"),),
            mutation=True,
            help="write a 0600 database backup",
        ),
        admin(
            "backup restore",
            _backup_restore,
            (req("path"),),
            mutation=True,
            help="restore a verified backup",
        ),
        admin(
            "bundle export",
            _bundle_export,
            (req("path"),),
            mutation=True,
            help="export a schema-contract bundle",
        ),
        admin(
            "bundle import",
            _bundle_import,
            (req("path"),),
            mutation=True,
            help="import a bundle with per-row refusals",
        ),
        admin(
            "bundle check",
            _bundle_check,
            (req("path"),),
            help="validate a bundle contract without applying",
        ),
        admin(
            "bundle schema",
            lambda ctx, values: contract_schema(),
            help="print the bundle contract schema",
        ),
    ]
