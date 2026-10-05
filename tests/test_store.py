"""Store, migrations and transaction-boundary outcomes."""

from __future__ import annotations

import contextlib
import os
import sqlite3
import stat
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from stitchledger.migrations import LATEST_VERSION, MIGRATIONS, TABLES, check_contiguous
from stitchledger.sql_fragments import declared_sql, table_sql
from stitchledger.store import Session, now_iso
from stitchledger.store_ident import check_column, check_table
from tests.conftest import HAS_FCHMOD, Cli, migration_digest, refused_call

# Frozen DDL pin: editing shipped statements must fail here first.
MIGRATION_PINS = (
    (35, "eeec5a3c0ac9d1e5173ced118a6086188f63296441450ccfc8d3475c0cde64a4"),
    (15, "e942743917ac0b3ac2b171672b7188b2927efb6c9122dd1cb11bed5562d34f5d"),
    (4, "e2f37385e02948b0f53491ef1750af7ce3259e38abaf0ba090d25b311345e182"),
    (4, "5b1d2142b41eff991ff67e4d7298bce2fc3ead6ba4b5cba75469db1d7e8f522c"),
    (4, "77d4b93ec52c48673fee37bfc39a79c68b79c67df8e8fa043861c8da024ff32a"),
    (4, "1ea4339f3df14b734c3a698a01608e6153bb06a88c81b232794cb472c681df14"),
    (4, "def9fa39e42a2d17e1936c011eda39ede34750491efada5319791378a7fa176c"),
    (4, "41b1557460259a47ff82779632cdcc1e87204ad834355dc4bdb5586b307f4e2d"),
    (2, "dfe986701c55d7ec1abc723f38515385d96a66dc74c83fb062b4aeaf35a2aeb2"),
    (4, "30c9c8b4c29ff3fc9b1c4df1544f061fb6a4d6b8135d37260a18a86e0e98add3"),
    (3, "ae984278a2591cd8c3149fde21758488cccd966365cf590db6ac46f02b79526f"),
    (3, "037d95308f2c42e0dd4c303ca0855acff59906092e9c2354bf914d32d67a02d2"),
    (3, "a2b8b886b867097f539273c7b4e4b6b0c8674b46941702511ae71e0083b7c54a"),
    (6, "42105fb87442f0afe874669cd9c1932a8825d0aed591b68e067c418fe94f7712"),
    (6, "343a7a4a99d267e2393f44f9d90a9a0b33eb75ff40b03aef950f92a49da58225"),
    (2, "c34edd457e2fee2294f0f6341b912b5d41ee79932f42bc1eb2fb9d9ae623de82"),
)


def insert_buyer(
    session: Session, code: str, name: str = "X", actor: str = "a", **extra: str
) -> int:
    """One audited buyer insert; the store tests state only what varies."""
    return session.insert(
        "buyers",
        {"code": code, "name": name, "created_at": now_iso(), **extra},
        actor=actor,
        action="buyer.create",
    )


@contextlib.contextmanager
def migrated_session(path: Path) -> Iterator[Session]:
    """A created, migrated session on ``path``, closed on exit."""
    with Session.connect(path, create=True) as session:
        session.migrate()
        yield session


def update_buyer(session: Session, row_id: int, status: str, expect_status: str) -> None:
    """One audited buyer status transition guarded on the prior status."""
    session.update(
        "buyers",
        row_id,
        {"status": status},
        actor="a",
        action="buyer.transition",
        expect={"status": expect_status},
    )


def test_migration_frozen_and_contiguous() -> None:
    check_contiguous()
    assert MIGRATIONS[0][0] == 1
    assert [(len(stmts), migration_digest(stmts)) for _, stmts in MIGRATIONS] == list(
        MIGRATION_PINS
    )
    assert LATEST_VERSION == 16


def test_connect_missing_refused(tmp_path: Path) -> None:
    error = refused_call(Session.connect, tmp_path / "nope.db")
    assert error.code == "db_missing"
    assert error.exit_code == 2


def test_create_migrate_permissions_and_audit(tmp_path: Path) -> None:
    path = tmp_path / "factory.db"
    with Session.connect(path, create=True) as session:
        assert session.migrate() == 16
        assert session.migrate() == 16  # idempotent
        assert session.schema_version() == 16
        row_id = insert_buyer(session, "B-1", "Buyer", actor="amina")
        assert row_id == 1
        audit = session.fetchall("SELECT actor, action, entity FROM audit_log")
        assert audit == [{"actor": "amina", "action": "buyer.create", "entity": "buyers"}]
        counts = session.table_counts()
        assert counts["buyers"] == 1
        assert set(counts) == TABLES - {"schema_meta"}
    if HAS_FCHMOD:
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_concurrent_migrators_apply_once(tmp_path: Path) -> None:
    path = tmp_path / "race.db"
    barrier = threading.Barrier(2, timeout=30)
    versions: list[int] = []
    failures: list[BaseException] = []

    def migrate() -> None:
        for _attempt in range(3):
            try:
                with Session.connect(path, create=True) as session:
                    barrier.wait(timeout=30)
                    versions.append(session.migrate())
                return
            except sqlite3.OperationalError:
                import time

                time.sleep(0.1)
            except BaseException as exc:
                failures.append(exc)
                return
        failures.append(RuntimeError("sqlite lock not released after retries"))

    threads = [threading.Thread(target=migrate) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert failures == [], failures
    assert sorted(versions) == [LATEST_VERSION, LATEST_VERSION]
    with Session.connect(path) as session:
        assert session.scalar_int("SELECT COUNT(*) AS n FROM schema_meta") == LATEST_VERSION


def test_init_migrate_and_bootstrap_roll_back_together(tmp_path: Path) -> None:
    runner = Cli(tmp_path / "fresh.db")
    refused = runner.unusable("init", actor_name="amina", name="x" * 201)
    assert refused["error"] == "field_too_long"
    with sqlite3.connect(runner.db_path) as conn:
        tables = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()
    assert tables[0] == 0
    created = runner.ok("init", actor_name="amina", name="Amina")
    assert created["actor_created"] is True


def test_transaction_rollback_and_savepoint(tmp_path: Path) -> None:
    with migrated_session(tmp_path / "f.db") as session:
        with pytest.raises(RuntimeError), session.transaction():
            insert_buyer(session, "B-1", "X")
            raise RuntimeError("crash mid-write")
        assert session.fetchall("SELECT * FROM buyers") == []
        assert session.fetchall("SELECT * FROM audit_log") == []
        with session.transaction():
            insert_buyer(session, "B-2", "Y")
            with pytest.raises(RuntimeError), session.transaction():
                insert_buyer(session, "B-3", "Z")
                raise RuntimeError("inner crash")
        codes = [row["code"] for row in session.fetchall("SELECT code FROM buyers ORDER BY id")]
        assert codes == ["B-2"]


def test_commit_failure_rolls_back_and_restores_depth(tmp_path: Path) -> None:
    with migrated_session(tmp_path / "f.db") as session:
        session.execute("CREATE TABLE probe_parent (id INTEGER PRIMARY KEY)")
        session.execute(
            "CREATE TABLE probe_child (parent_id INTEGER REFERENCES probe_parent(id)"
            " DEFERRABLE INITIALLY DEFERRED)"
        )
        assert session.in_transaction is False
        with pytest.raises(sqlite3.IntegrityError), session.transaction():
            assert session.in_transaction is True
            session.execute("INSERT INTO probe_child(parent_id) VALUES (999)")
        # The deferred constraint fails at COMMIT; the session must
        # not sit at depth zero over a still-live transaction.
        assert session.in_transaction is False
        assert session.fetchall("SELECT * FROM probe_child") == []
        with session.transaction():
            session.execute("INSERT INTO probe_parent(id) VALUES (999)")
            session.execute("INSERT INTO probe_child(parent_id) VALUES (999)")
        assert session.in_transaction is False
        assert session.scalar_int("SELECT COUNT(*) AS n FROM probe_child") == 1


def test_update_expect_guard_and_identifiers(tmp_path: Path) -> None:
    with migrated_session(tmp_path / "f.db") as session:
        row_id = insert_buyer(session, "B-1", "X", status="active")
        update_buyer(session, row_id, "on_hold", "active")
        error = refused_call(update_buyer, session, row_id, "closed", "active")
        assert error.code == "stale_record"
        buyer = session.fetchone("SELECT status FROM buyers WHERE id = ?", (row_id,))
        assert buyer == {"status": "on_hold"}
        refused_call(session.update, "buyers", row_id, {}, actor="a", action="x")
        refused_call(check_table, "buyers; DROP TABLE buyers")
        refused_call(check_column, "name = 'x'")
        error = refused_call(insert_buyer, session, "B-1", "Dupe")
        assert error.code == "integrity_error"


def test_settings_audited_and_closed_session(tmp_path: Path) -> None:
    session = Session.connect(tmp_path / "f.db", create=True)
    session.migrate()
    assert session.get_setting("factory_name", "unset") == "unset"
    for value in ("Acme", "Acme 2"):
        session.set_setting("factory_name", value, actor="amina")
    assert session.get_setting("factory_name") == "Acme 2"
    actions = [r["action"] for r in session.fetchall("SELECT action FROM audit_log ORDER BY id")]
    assert actions == ["settings.set", "settings.set"]
    session.close()
    session.close()  # idempotent
    error = refused_call(session.fetchall, "SELECT 1")
    assert error.code == "session_closed"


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
        assert session.schema_version() == 16


def test_declared_sql_assembly_and_allowlist(tmp_path: Path) -> None:
    """Fragments join in order; smuggled syntax and tables refuse."""
    assert declared_sql("SELECT code FROM ", "buyers", " WHERE code = ?") == (
        "SELECT code FROM buyers WHERE code = ?"
    )
    assert table_sql("SELECT * FROM {table} ORDER BY id", "buyers") == (
        "SELECT * FROM buyers ORDER BY id"
    )
    for fragment in ("SELECT 1; SELECT 2", "SELECT 1 -- note", "SELECT {code}"):
        error = refused_call(declared_sql, fragment)
        assert error.code == "bad_sql_fragment"
        assert error.exit_code == 2
    assert refused_call(table_sql, "SELECT * FROM {table}", "buyers; DROP").code == "bad_table"
    assert refused_call(table_sql, "SELECT * FROM buyers", "buyers").code == "bad_sql_fragment"
    # Bound parameters stay bound: the value never enters the SQL text.
    with migrated_session(tmp_path / "declared.db") as session:
        insert_buyer(session, "B-1", "Bound", actor="amina")
        row = session.fetchone(
            declared_sql("SELECT name FROM ", "buyers", " WHERE code = ?"), ("B-1",)
        )
        assert row == {"name": "Bound"}
