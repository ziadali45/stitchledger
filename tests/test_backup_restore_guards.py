"""Backup restore proves shape, foreign keys and actor pre-swap."""

from __future__ import annotations

import shutil
import sqlite3
import stat
from pathlib import Path

from tests.conftest import HAS_FCHMOD, Cli


def make_backup(factory: Cli, tmp_path: Path, name: str = "backup.db") -> Path:
    target = tmp_path / name
    factory.ok("backup create", path=str(target))
    return target


def tamper(path: Path, *statements: str) -> Path:
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        for statement in statements:
            conn.execute(statement)
        conn.commit()
    return path


def test_restore_happy_path_keeps_safety_copy(factory: Cli, tmp_path: Path) -> None:
    backup = make_backup(factory, tmp_path)
    factory.buyer("B-AFTER", name="After Backup", country="FR")
    result = factory.ok("backup restore", path=str(backup))
    safety = Path(str(factory.db_path) + ".pre-restore")
    assert result["safety_copy"] == str(safety)
    assert safety.exists()
    if HAS_FCHMOD:
        assert stat.S_IMODE(safety.stat().st_mode) == 0o600
    # Restored state has no B-AFTER; the safety copy still does.
    assert factory.refused("buyer show", key="B-AFTER", expect=1)["error"] == "not_found"
    with sqlite3.connect(safety) as conn:
        codes = {row[0] for row in conn.execute("SELECT code FROM buyers")}
    assert "B-AFTER" in codes
    audit = factory.ok("audit list", entity="backup", limit=5)
    assert "backup.restore" in [row["action"] for row in audit["rows"]]


def test_restore_refuses_broken_foreign_keys(factory: Cli, tmp_path: Path) -> None:
    backup = make_backup(factory, tmp_path)
    tamper(backup, "UPDATE purchase_orders SET buyer_id = 99999")
    refused = factory.refused("backup restore", path=str(backup), expect=1)
    assert refused["error"] == "backup_foreign_keys"
    assert factory.ok("buyer show", key="B-01")["code"] == "B-01"


def test_restore_refuses_missing_and_unknown_tables(factory: Cli, tmp_path: Path) -> None:
    backup = make_backup(factory, tmp_path)
    tamper(backup, "DROP TABLE cartons")
    refused = factory.refused("backup restore", path=str(backup), expect=1)
    assert refused["error"] == "backup_shape"
    other = make_backup(factory, tmp_path, "other.db")
    tamper(other, "CREATE TABLE mystery (id INTEGER)")
    refused = factory.refused("backup restore", path=str(other), expect=1)
    assert refused["error"] == "backup_shape"


def test_restore_refuses_foreign_database(factory: Cli, tmp_path: Path) -> None:
    foreign = tmp_path / "foreign.db"
    with sqlite3.connect(foreign) as conn:
        conn.execute("CREATE TABLE notes (id INTEGER, body TEXT)")
        conn.commit()
    refused = factory.refused("backup restore", path=str(foreign), expect=1)
    assert refused["error"] == "backup_shape"
    assert factory.ok("health")["status"] == "ok"


def test_restore_refuses_actor_not_admin_in_backup(factory: Cli, tmp_path: Path) -> None:
    backup = make_backup(factory, tmp_path)
    tamper(backup, "UPDATE actors SET role = 'viewer' WHERE code = 'amina'")
    refused = factory.refused("backup restore", path=str(backup), expect=1)
    assert refused["error"] == "backup_actor"
    # Live database untouched: amina is still admin there.
    assert factory.ok("actor show", key="amina")["role"] == "admin"
    assert not Path(str(factory.db_path) + ".pre-restore").exists()


def test_restore_refuses_suspended_actor_in_backup(factory: Cli, tmp_path: Path) -> None:
    backup = make_backup(factory, tmp_path)
    copy = tmp_path / "suspended.db"
    shutil.copyfile(backup, copy)
    tamper(copy, "UPDATE actors SET status = 'suspended' WHERE code = 'amina'")
    refused = factory.refused("backup restore", path=str(copy), expect=1)
    assert refused["error"] == "backup_actor"
