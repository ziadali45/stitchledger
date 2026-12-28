"""Atomic private file output: the one home for files the tool emits.

Bundle and CSV exports, database backups and the restore swap all
land through here, so creation mode, atomic replace and temp cleanup
are stated once; callers declare only how the content is produced
and whether it must be fsynced before the swap. The live-database
guard sits beside the writers because every file output that is not
the restore itself must refuse that target.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from stitchledger.errors import fail
from stitchledger.store import Session


def refuse_live_database_path(session: Session, path: Path, what: str) -> None:
    """Refuse a file output aimed at the live database or its sidecars.

    A backup, bundle or CSV written over the database file (or its
    ``-wal``/``-shm``) destroys the ledger it was meant to copy.
    Paths compare resolved, so a symlink or ``..`` spelling of the
    database is caught; an existing hard link is caught by inode.
    """
    live = session.path.resolve()
    target = path.resolve()
    sidecars = {Path(str(live) + suffix) for suffix in ("-wal", "-shm")}
    if target == live or target in sidecars:
        fail(
            "output_is_database",
            f"{what} path {path} is the live database or its wal/shm sidecar",
            path=str(path),
        )
    if path.exists() and live.exists() and os.path.samefile(path, live):
        fail(
            "output_is_database",
            f"{what} path {path} is a hard link to the live database",
            path=str(path),
        )


def atomic_private_file(
    path: Path, produce: Callable[[Path], None], *, fsync: bool = False
) -> None:
    """Write ``path`` atomically at 0600; ``produce`` fills the temp file.

    The one home for every private file the tool emits — bundle and
    CSV exports, database backups, the restore swap. The temp file
    is created in the destination directory at 0600 before any
    content exists, so no copy of the ledger ever sits at
    default-umask permissions, and ``os.replace`` swaps it in whole:
    a reader never sees a half-written file, and a failed write
    leaves the previous file untouched. ``produce`` receives the
    temp path because the producers genuinely differ (in-memory
    text or bytes, a streaming copy, SQLite's backup API writing
    the file itself) while creation mode, replace, post-replace
    chmod and temp cleanup do not. ``fsync`` is declared per
    caller: database-bearing files flush before the swap so a
    crash cannot install a hollow database, while text exports are
    reproducible from the ledger and skip it. Refusing the live
    database and auditing stay with callers — restore legitimately
    targets the live database, and each caller audits its own
    action after the write lands.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".stitchledger-")
    tmp = Path(tmp_name)
    replaced = False
    try:
        # mkstemp already creates 0600; fchmod states the invariant
        # rather than relying on that detail, before produce writes
        # a single byte. Producers reopen the temp path, which
        # truncates it in place and keeps the mode.
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        produce(tmp)
        if fsync:
            try:
                flush_fd = os.open(str(tmp), os.O_RDONLY)
                try:
                    os.fsync(flush_fd)
                finally:
                    os.close(flush_fd)
            except OSError:
                pass
        os.replace(tmp, path)
        replaced = True
        if hasattr(os, "fchmod"):
            os.chmod(path, 0o600)
    finally:
        # The temp file never outlives the write, success or failure:
        # a stranded .stitchledger-* copy is a second, unaudited
        # copy of whatever was being written.
        if not replaced and tmp.exists():
            tmp.unlink()


def write_atomic_0600(path: Path, text: str) -> None:
    """Text variant: UTF-8 content already in memory (bundle, CSV)."""

    def produce(tmp: Path) -> None:
        tmp.write_text(text, encoding="utf-8")

    atomic_private_file(path, produce)


def write_atomic_bytes_0600(path: Path, data: bytes) -> None:
    """Bytes variant: binary content already in memory."""

    def produce(tmp: Path) -> None:
        tmp.write_bytes(data)

    atomic_private_file(path, produce)


def copy_atomic_0600(
    source: Path,
    path: Path,
    *,
    copier: Callable[[Path, Path], object] = shutil.copyfile,
    fsync: bool = False,
) -> None:
    """Copy variant: stream ``source`` in without loading it whole.

    The copier truncates the pre-created 0600 temp in place, so the
    copy is private from its first byte and the source's mode is
    never inherited. ``copier`` is declared by the caller so the
    one place a database file is copied byte-for-byte names its
    mechanism at the call site.
    """

    def produce(tmp: Path) -> None:
        copier(source, tmp)

    atomic_private_file(path, produce, fsync=fsync)
