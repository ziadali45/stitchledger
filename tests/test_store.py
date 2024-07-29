"""Store, migrations and transaction-boundary outcomes."""

from __future__ import annotations

import os
import sqlite3
import stat
from pathlib import Path

import pytest

from stitchledger.errors import StitchError
from stitchledger.migrations import (
    LATEST_VERSION,
    MIGRATIONS,
    TABLES,
    check_contiguous,
    migration_hash,
)
from stitchledger.store import Session, check_column, check_table, now_iso

# Frozen DDL pin: editing shipped statements must fail here first.
V1_HASH = "eeec5a3c0ac9d1e5173ced118a6086188f63296441450ccfc8d3475c0cde64a4"
V2_HASH = "e942743917ac0b3ac2b171672b7188b2927efb6c9122dd1cb11bed5562d34f5d"
V3_HASH = "e2f37385e02948b0f53491ef1750af7ce3259e38abaf0ba090d25b311345e182"
V4_HASH = "5b1d2142b41eff991ff67e4d7298bce2fc3ead6ba4b5cba75469db1d7e8f522c"
V5_HASH = "77d4b93ec52c48673fee37bfc39a79c68b79c67df8e8fa043861c8da024ff32a"
V6_HASH = "1ea4339f3df14b734c3a698a01608e6153bb06a88c81b232794cb472c681df14"
V7_HASH = "def9fa39e42a2d17e1936c011eda39ede34750491efada5319791378a7fa176c"
V8_HASH = "41b1557460259a47ff82779632cdcc1e87204ad834355dc4bdb5586b307f4e2d"
V9_HASH = "dfe986701c55d7ec1abc723f38515385d96a66dc74c83fb062b4aeaf35a2aeb2"
V10_HASH = "30c9c8b4c29ff3fc9b1c4df1544f061fb6a4d6b8135d37260a18a86e0e98add3"
V11_HASH = "ae984278a2591cd8c3149fde21758488cccd966365cf590db6ac46f02b79526f"
V12_HASH = "037d95308f2c42e0dd4c303ca0855acff59906092e9c2354bf914d32d67a02d2"
V13_HASH = "a2b8b886b867097f539273c7b4e4b6b0c8674b46941702511ae71e0083b7c54a"


def test_migration_frozen_and_contiguous() -> None:
    check_contiguous()
    assert MIGRATIONS[0][0] == 1
    assert len(MIGRATIONS[0][1]) == 35
    assert migration_hash(MIGRATIONS[0][1]) == V1_HASH
    assert len(MIGRATIONS[1][1]) == 15
    assert migration_hash(MIGRATIONS[1][1]) == V2_HASH
    assert len(MIGRATIONS[2][1]) == 4
    assert migration_hash(MIGRATIONS[2][1]) == V3_HASH
    assert len(MIGRATIONS[3][1]) == 4
    assert migration_hash(MIGRATIONS[3][1]) == V4_HASH
    assert len(MIGRATIONS[4][1]) == 4
    assert migration_hash(MIGRATIONS[4][1]) == V5_HASH
    assert len(MIGRATIONS[5][1]) == 4
    assert migration_hash(MIGRATIONS[5][1]) == V6_HASH
    assert len(MIGRATIONS[6][1]) == 4
    assert migration_hash(MIGRATIONS[6][1]) == V7_HASH
    assert len(MIGRATIONS[7][1]) == 4
    assert migration_hash(MIGRATIONS[7][1]) == V8_HASH
    assert len(MIGRATIONS[8][1]) == 2
    assert migration_hash(MIGRATIONS[8][1]) == V9_HASH
    assert len(MIGRATIONS[9][1]) == 4
    assert migration_hash(MIGRATIONS[9][1]) == V10_HASH
    assert len(MIGRATIONS[10][1]) == 3
    assert migration_hash(MIGRATIONS[10][1]) == V11_HASH
    assert len(MIGRATIONS[11][1]) == 3
    assert migration_hash(MIGRATIONS[11][1]) == V12_HASH
    assert len(MIGRATIONS[12][1]) == 3
    assert migration_hash(MIGRATIONS[12][1]) == V13_HASH
    assert LATEST_VERSION == 13


def test_connect_missing_refused(tmp_path: Path) -> None:
    with pytest.raises(StitchError) as caught:
        Session.connect(tmp_path / "nope.db")
    assert caught.value.code == "db_missing"
    assert caught.value.exit_code == 2


def test_create_migrate_permissions_and_audit(tmp_path: Path) -> None:
    path = tmp_path / "factory.db"
    with Session.connect(path, create=True) as session:
        assert session.migrate() == 13
        assert session.migrate() == 13  # idempotent
        assert session.schema_version() == 13
        row_id = session.insert(
            "buyers",
            {"code": "B-1", "name": "Buyer", "created_at": now_iso()},
            actor="amina",
            action="buyer.create",
        )
        assert row_id == 1
        audit = session.fetchall("SELECT actor, action, entity FROM audit_log")
        assert audit == [{"actor": "amina", "action": "buyer.create", "entity": "buyers"}]
        counts = session.table_counts()
        assert counts["buyers"] == 1
        assert set(counts) == TABLES - {"schema_meta"}
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_transaction_rollback_and_savepoint(tmp_path: Path) -> None:
    with Session.connect(tmp_path / "f.db", create=True) as session:
        session.migrate()
        with pytest.raises(RuntimeError), session.transaction():
            session.insert(
                "buyers",
                {"code": "B-1", "name": "X", "created_at": now_iso()},
                actor="a",
                action="buyer.create",
            )
            raise RuntimeError("crash mid-write")
        assert session.fetchall("SELECT * FROM buyers") == []
        assert session.fetchall("SELECT * FROM audit_log") == []
        with session.transaction():
            session.insert(
                "buyers",
                {"code": "B-2", "name": "Y", "created_at": now_iso()},
                actor="a",
                action="buyer.create",
            )
            with pytest.raises(RuntimeError), session.transaction():
                session.insert(
                    "buyers",
                    {"code": "B-3", "name": "Z", "created_at": now_iso()},
                    actor="a",
                    action="buyer.create",
                )
                raise RuntimeError("inner crash")
        codes = [row["code"] for row in session.fetchall("SELECT code FROM buyers ORDER BY id")]
        assert codes == ["B-2"]


def test_update_expect_guard_and_identifiers(tmp_path: Path) -> None:
    with Session.connect(tmp_path / "f.db", create=True) as session:
        session.migrate()
        row_id = session.insert(
            "buyers",
            {"code": "B-1", "name": "X", "status": "active", "created_at": now_iso()},
            actor="a",
            action="buyer.create",
        )
        session.update(
            "buyers",
            row_id,
            {"status": "on_hold"},
            actor="a",
            action="buyer.transition",
            expect={"status": "active"},
        )
        with pytest.raises(StitchError) as caught:
            session.update(
                "buyers",
                row_id,
                {"status": "closed"},
                actor="a",
                action="buyer.transition",
                expect={"status": "active"},
            )
        assert caught.value.code == "stale_record"
        with pytest.raises(StitchError):
            session.update("buyers", row_id, {}, actor="a", action="x")
        with pytest.raises(StitchError):
            check_table("buyers; DROP TABLE buyers")
        with pytest.raises(StitchError):
            check_column("name = 'x'")
        with pytest.raises(StitchError) as caught:
            session.insert(
                "buyers",
                {"code": "B-1", "name": "Dupe", "created_at": now_iso()},
                actor="a",
                action="buyer.create",
            )
        assert caught.value.code == "integrity_error"


def test_settings_audited_and_closed_session(tmp_path: Path) -> None:
    session = Session.connect(tmp_path / "f.db", create=True)
    session.migrate()
    assert session.get_setting("factory_name", "unset") == "unset"
    session.set_setting("factory_name", "Acme", actor="amina")
    session.set_setting("factory_name", "Acme 2", actor="amina")
    assert session.get_setting("factory_name") == "Acme 2"
    actions = [r["action"] for r in session.fetchall("SELECT action FROM audit_log ORDER BY id")]
    assert actions == ["settings.set", "settings.set"]
    session.close()
    session.close()  # idempotent
    with pytest.raises(StitchError) as caught:
        session.fetchall("SELECT 1")
    assert caught.value.code == "session_closed"


def test_upgrade_from_frozen_v1_preserves_rows(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    conn = sqlite3.connect(str(path))
    for statement in MIGRATIONS[0][1]:
        conn.execute(statement)
    conn.execute("INSERT INTO schema_meta(version) VALUES (1)")
    conn.execute(
        "INSERT INTO buyers(code, name, created_at) VALUES ('B-9', 'Legacy', '2026-01-01')"
    )
    conn.commit()
    conn.close()
    with Session.connect(path) as session:
        assert session.migrate() == LATEST_VERSION
        rows = session.fetchall("SELECT code, name FROM buyers")
        assert rows == [{"code": "B-9", "name": "Legacy"}]
        assert session.fetchall("SELECT * FROM grade_rules") == []
        assert session.schema_version() == 13
