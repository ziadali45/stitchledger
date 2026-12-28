"""File outputs refuse the live database; atomic writes clean up."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from stitchledger.atomic_files import write_atomic_0600
from tests.conftest import Cli


def test_backup_bundle_and_csv_refuse_live_database(factory: Cli, tmp_path: Path) -> None:
    live = factory.db_path
    for command, fields in (
        ("backup create", {}),
        ("bundle export", {}),
        ("report export", {"name": "orders-by-status", "as_of": "2026-03-20"}),
        ("audit export", {}),
    ):
        for target in (live, Path(str(live) + "-wal"), Path(str(live) + "-shm")):
            refused = factory.refused(command, path=str(target), expect=2, **fields)
            assert refused["error"] == "output_is_database", (command, target)
    # The ledger survived every refused overwrite attempt.
    assert factory.ok("buyer show", key="B-01")["code"] == "B-01"


@pytest.mark.skipif(os.name == "nt", reason="symlinks need admin on Windows")
def test_symlink_and_hardlink_to_live_database_refused(factory: Cli, tmp_path: Path) -> None:
    link = tmp_path / "link.db"
    link.symlink_to(factory.db_path)
    refused = factory.refused("backup create", path=str(link), expect=2)
    assert refused["error"] == "output_is_database"
    hard = tmp_path / "hard.db"
    os.link(factory.db_path, hard)
    refused = factory.refused("bundle export", path=str(hard), expect=2)
    assert refused["error"] == "output_is_database"


def test_restore_refuses_live_database_as_source(factory: Cli) -> None:
    refused = factory.refused("backup restore", path=str(factory.db_path), expect=2)
    assert refused["error"] == "output_is_database"
    assert factory.ok("health")["status"] == "ok"


def test_atomic_write_cleans_temp_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: object) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="replace failed"):
        write_atomic_0600(tmp_path / "out.txt", "secret rows")
    assert list(tmp_path.iterdir()) == []
