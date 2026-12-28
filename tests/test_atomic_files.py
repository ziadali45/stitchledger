"""Atomic private files: one helper, declared text/bytes/copy variants.

Outcomes pinned here: 0600 from creation (the temp file is already
private when the producer first sees it, under a permissive umask),
exact content, the previous file intact and no temp litter after an
injected failure, and fsync only where the caller declares it.
"""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest

from stitchledger.atomic_files import (
    atomic_private_file,
    copy_atomic_0600,
    write_atomic_0600,
    write_atomic_bytes_0600,
)


@pytest.fixture
def permissive_umask() -> Iterator[None]:
    previous = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(previous)


_HAS_FCHMOD = hasattr(os, "fchmod")


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_text_variant_exact_content_private_and_no_litter(
    tmp_path: Path, permissive_umask: None
) -> None:
    target = tmp_path / "nested" / "bundle.json"
    write_atomic_0600(target, "rows: ünicode ✓\nsecond line\n")
    assert target.read_text(encoding="utf-8") == "rows: ünicode ✓\nsecond line\n"
    if _HAS_FCHMOD:
        assert mode(target) == 0o600
    assert list(target.parent.iterdir()) == [target]


def test_text_variant_overwrite_tightens_existing_mode(
    tmp_path: Path, permissive_umask: None
) -> None:
    target = tmp_path / "export.csv"
    target.write_text("old\n", encoding="utf-8")
    os.chmod(target, 0o644)
    write_atomic_0600(target, "new\n")
    assert target.read_text(encoding="utf-8") == "new\n"
    if _HAS_FCHMOD:
        assert mode(target) == 0o600
    assert list(tmp_path.iterdir()) == [target]


def test_bytes_variant_exact_content_and_private(tmp_path: Path, permissive_umask: None) -> None:
    target = tmp_path / "blob.bin"
    write_atomic_bytes_0600(target, b"\x00\xff\xfe binary \x00")
    assert target.read_bytes() == b"\x00\xff\xfe binary \x00"
    if _HAS_FCHMOD:
        assert mode(target) == 0o600
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.skipif(not _HAS_FCHMOD, reason="fchmod unavailable on Windows")
def test_copy_variant_streams_exact_content_without_inheriting_mode(
    tmp_path: Path, permissive_umask: None
) -> None:
    source = tmp_path / "backup.db"
    source.write_bytes(b"database bytes" * 4096)
    os.chmod(source, 0o644)
    seen_modes: list[int] = []

    def recording_copier(src: Path, dst: Path) -> None:
        seen_modes.append(mode(dst))
        shutil.copyfile(src, dst)

    target = tmp_path / "restored.db"
    copy_atomic_0600(source, target, copier=recording_copier, fsync=True)
    assert seen_modes == [0o600]
    assert target.read_bytes() == source.read_bytes()
    assert mode(target) == 0o600
    assert mode(source) == 0o644
    assert sorted(p.name for p in tmp_path.iterdir()) == ["backup.db", "restored.db"]


@pytest.mark.skipif(not _HAS_FCHMOD, reason="fchmod unavailable on Windows")
def test_producer_variant_temp_is_private_before_produce(
    tmp_path: Path, permissive_umask: None
) -> None:
    seen_modes: list[int] = []

    def produce(tmp: Path) -> None:
        seen_modes.append(mode(tmp))
        tmp.write_bytes(b"produced")

    target = tmp_path / "safety.db"
    atomic_private_file(target, produce, fsync=True)
    assert seen_modes == [0o600]
    assert target.read_bytes() == b"produced"
    assert mode(target) == 0o600
    assert list(tmp_path.iterdir()) == [target]


def test_producer_failure_keeps_previous_file_and_no_litter(tmp_path: Path) -> None:
    target = tmp_path / "backup.db"
    target.write_bytes(b"previous backup")

    def broken(tmp: Path) -> None:
        tmp.write_bytes(b"partial")
        raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        atomic_private_file(target, broken, fsync=True)
    assert target.read_bytes() == b"previous backup"
    assert list(tmp_path.iterdir()) == [target]


def test_copy_failure_leaves_no_destination_or_litter(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    source.write_bytes(b"database")

    def broken_copier(src: Path, dst: Path) -> None:
        dst.write_bytes(b"partial")
        raise OSError("disk full")

    target = tmp_path / "restored.db"
    with pytest.raises(OSError, match="disk full"):
        copy_atomic_0600(source, target, copier=broken_copier, fsync=True)
    assert not target.exists()
    assert list(tmp_path.iterdir()) == [source]


def test_replace_failure_cleans_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="replace failed"):
        write_atomic_bytes_0600(tmp_path / "out.bin", b"secret")
    assert list(tmp_path.iterdir()) == []


def test_fsync_only_where_declared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flushed: list[int] = []
    monkeypatch.setattr(os, "fsync", flushed.append)
    write_atomic_0600(tmp_path / "export.csv", "rows\n")
    assert flushed == []
    atomic_private_file(tmp_path / "backup.db", lambda tmp: tmp.write_bytes(b"db"), fsync=True)
    assert len(flushed) == 1
