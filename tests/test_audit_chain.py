"""Audit hash chain: migration v15, canonical hash, verify, filters."""

from __future__ import annotations

import csv
import io
import sqlite3
import stat
import threading
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path

import pytest
from tests.conftest import Cli, migration_digest, refused_call

from stitchledger.migrations import LATEST_VERSION, MIGRATIONS, check_contiguous
from stitchledger.store import Session, now_iso
from stitchledger.store_audit import AUDIT_GENESIS_HASH, audit_entry_hash

# Frozen-DDL pin for v15: editing the shipped statements must fail
# here first, exactly as the earlier pins in test_store guard v1-v14.
V15_PIN = (6, "343a7a4a99d267e2393f44f9d90a9a0b33eb75ff40b03aef950f92a49da58225")
V16_PIN = (2, "c34edd457e2fee2294f0f6341b912b5d41ee79932f42bc1eb2fb9d9ae623de82")


def chained_session(tmp_path: Path) -> Session:
    session = Session.connect(tmp_path / "factory.db", create=True)
    session.migrate()
    session.actor = "amina"
    return session


def test_migration_v15_frozen_and_latest() -> None:
    check_contiguous()
    assert LATEST_VERSION == 16
    by_version = dict(MIGRATIONS)
    assert (len(by_version[15]), migration_digest(by_version[15])) == V15_PIN
    assert (len(by_version[16]), migration_digest(by_version[16])) == V16_PIN


def test_canonical_hash_vector_and_field_boundaries() -> None:
    digest = audit_entry_hash(
        prev_hash=AUDIT_GENESIS_HASH,
        actor="amina",
        action="buyer.create",
        entity="buyers",
        entity_id=1,
        detail="B-1",
        created_at="2026-01-01T00:00:00Z",
    )
    assert digest == "2673b384653746f52fc65f00f2a8e06d13507c1be969c56652f9f9fec68b4dea"
    # Separator-bearing content cannot shift a field boundary: the
    # same characters split differently across fields hash apart.
    shifted = audit_entry_hash(
        prev_hash=AUDIT_GENESIS_HASH,
        actor="amina",
        action="buyer.create",
        entity="buyers",
        entity_id=1,
        detail='B-1", "2026-01-01T00:00:00Z',
        created_at="",
    )
    assert shifted != digest


def test_chain_links_and_verify(cli: Cli) -> None:
    cli.buyer("B-01", name="Northwind")
    listed = cli.ok("audit list", verify=True, limit=50)
    verification = listed["verification"]
    assert verification["valid"] is True
    assert verification["legacy_rows"] == 0
    assert verification["chained_rows"] == listed["total"]
    assert verification["broken_link"] is None
    rows = sorted(listed["rows"], key=lambda row: row["id"])
    assert rows[0]["prev_hash"] == AUDIT_GENESIS_HASH
    for previous, row in pairwise(rows):
        assert row["prev_hash"] == previous["entry_hash"]
    assert verification["head_hash"] == rows[-1]["entry_hash"]
    # Every stored hash recomputes from the row's own fields.
    for row in rows:
        assert row["entry_hash"] == audit_entry_hash(
            prev_hash=row["prev_hash"],
            actor=row["actor"],
            action=row["action"],
            entity=row["entity"],
            entity_id=row["entity_id"],
            detail=row["detail"],
            created_at=row["created_at"],
        )


def test_legacy_segment_anchors_to_genesis_and_append_only(tmp_path: Path) -> None:
    path = tmp_path / "legacy.db"
    with Session.connect(path, create=True) as session:
        for version, statements in MIGRATIONS[:14]:
            for statement in statements:
                session.execute(statement)
            session.execute("INSERT INTO schema_meta(version) VALUES (?)", (version,))
        for action in ("buyer.create", "buyer.update"):
            session.execute(
                "INSERT INTO audit_log(actor, action, entity, entity_id, detail, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                ("amina", action, "buyers", 1, "B-1", "2025-06-01T00:00:00Z"),
            )
        assert session.migrate() == 16
        assert session.migrate() == 16  # idempotent
        legacy = session.fetchall("SELECT prev_hash, entry_hash FROM audit_log ORDER BY id")
        assert legacy == [{"prev_hash": "", "entry_hash": ""}, {"prev_hash": "", "entry_hash": ""}]
        session.actor = "amina"
        session.audit("", "buyer.create", "buyers", 2, "B-2")
        rows = session.fetchall("SELECT prev_hash, entry_hash FROM audit_log ORDER BY id")
        assert rows[-1]["prev_hash"] == AUDIT_GENESIS_HASH
        assert rows[-1]["entry_hash"]
        verification = session.verify_audit_chain()
        assert verification["valid"] is True
        assert verification["legacy_rows"] == 2
        assert verification["chained_rows"] == 1
        # Append-only at the database boundary.
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            session.execute("UPDATE audit_log SET detail = 'forged' WHERE id = 1")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            session.execute("DELETE FROM audit_log WHERE id = 1")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_verify_reports_first_broken_link_on_tamper(cli: Cli) -> None:
    cli.buyer("B-01", name="Northwind")
    cli.buyer("B-02", name="Southwind")
    rows = cli.ok("audit list", limit=50)["rows"]
    target = sorted(rows, key=lambda row: row["id"])[1]
    # An attacker with file access can drop the trigger; the chain
    # is what makes the edit evident, at the edited row itself.
    with sqlite3.connect(cli.db_path) as conn:
        conn.execute("DROP TRIGGER audit_log_append_only_update")
        conn.execute("UPDATE audit_log SET detail = 'forged' WHERE id = ?", (target["id"],))
    listed = cli.negative("audit list", verify=True, limit=50)
    verification = listed["verification"]
    assert verification["valid"] is False
    assert verification["broken_link"]["id"] == target["id"]
    assert verification["broken_link"]["reason"] == "entry_hash_mismatch"
    assert verification["chained_rows"] == 1


def test_verify_deleted_middle_row_and_unchained_insert(tmp_path: Path) -> None:
    with chained_session(tmp_path) as session:
        for detail in ("one", "two", "three"):
            session.audit("", "note.add", "notes", 0, detail)
        session.execute("DROP TRIGGER audit_log_append_only_delete")
        session.execute("DELETE FROM audit_log WHERE detail = 'two'")
        verification = session.verify_audit_chain()
        assert verification["valid"] is False
        assert verification["broken_link"] == {
            "id": 3,
            "reason": "prev_mismatch",
            "expected_prev_hash": session.fetchone("SELECT entry_hash FROM audit_log WHERE id = 1")[
                "entry_hash"
            ],
            "prev_hash": verification["broken_link"]["prev_hash"],
        }
    with chained_session(tmp_path / "second") as session:
        session.audit("", "note.add", "notes", 0, "chained")
        session.execute(
            "INSERT INTO audit_log(actor, action, entity, entity_id, detail, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            ("mallory", "note.add", "notes", 0, "unchained", now_iso()),
        )
        verification = session.verify_audit_chain()
        assert verification["valid"] is False
        assert verification["broken_link"]["reason"] == "legacy_after_chain"
        # Writing on past the damage would fork the chain; it refuses.
        error = refused_call(session.audit, "", "note.add", "notes", 0, "after")
        assert error.code == "audit_chain_broken"


def test_rolled_back_write_leaves_no_orphan_link(tmp_path: Path) -> None:
    with chained_session(tmp_path) as session:
        session.audit("", "note.add", "notes", 0, "kept")
        with pytest.raises(RuntimeError), session.transaction():
            session.audit("", "note.add", "notes", 0, "rolled back")
            raise RuntimeError("crash mid-write")
        session.audit("", "note.add", "notes", 0, "next")
        verification = session.verify_audit_chain()
        assert verification["valid"] is True
        assert verification["chained_rows"] == 2


def test_concurrent_audits_chain_serially(tmp_path: Path) -> None:
    path = tmp_path / "race.db"
    with Session.connect(path, create=True) as session:
        session.migrate()
    barrier = threading.Barrier(2)
    failures: list[BaseException] = []

    def write(detail: str) -> None:
        try:
            with Session.connect(path) as session:
                session.actor = "amina"
                barrier.wait(timeout=10)
                session.audit("", "note.add", "notes", 0, detail)
        except BaseException as exc:  # surfaced by the assertion below
            failures.append(exc)

    threads = [threading.Thread(target=write, args=(detail,)) for detail in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert failures == []
    with Session.connect(path) as session:
        verification = session.verify_audit_chain()
        assert verification["valid"] is True
        assert verification["chained_rows"] == 2


def test_audit_list_filters_offset_and_bounds(cli: Cli) -> None:
    cli.buyer("B-01", name="Northwind")
    cli.buyer("B-02", name="Southwind")
    creates = cli.ok("audit list", action="buyer.create", limit=50)
    assert creates["total"] == 2
    assert {row["entity_id"] for row in creates["rows"]} == {1, 2}
    one = cli.ok("audit list", action="buyer.create", entity_id=1)
    assert [row["detail"] for row in one["rows"]] == ["B-01"]
    # Bound parameters: filter text is data, never SQL.
    assert cli.ok("audit list", action="' OR 1=1 --")["total"] == 0
    stamp = one["rows"][0]["created_at"]
    day = stamp[:10]
    assert cli.ok("audit list", action="buyer.create", since=day, until=day)["total"] == 2
    assert cli.ok("audit list", action="buyer.create", since=stamp, until=stamp)["total"] >= 1
    before = (datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ") - timedelta(seconds=1)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    assert cli.ok("audit list", action="buyer.create", entity_id=1, until=before)["total"] == 0
    page = cli.ok("audit list", limit=1, offset=1)
    full = cli.ok("audit list", limit=50)
    assert page["total"] == full["total"]
    assert page["offset"] == 1
    assert page["rows"] == full["rows"][1:2]
    bad_day = cli.refused("audit list", since="2026-13-01", expect=2)
    assert bad_day["error"] == "bad_date"
    reversed_range = cli.refused("audit list", since="2026-02-01", until="2026-01-01", expect=2)
    assert reversed_range["error"] == "out_of_range"
    assert cli.refused("audit list", entity_id=-1, expect=2)["error"] == "out_of_range"
    assert cli.refused("audit list", offset=-1, expect=2)["error"] == "out_of_range"


def test_audit_export_same_filters_hash_columns_and_mode(cli: Cli, tmp_path: Path) -> None:
    cli.buyer("B-01", name="Northwind")
    cli.buyer("B-02", name="Southwind")
    target = tmp_path / "audit.csv"
    result = cli.ok(
        "audit export",
        path=str(target),
        action="buyer.create",
        entity_id=1,
        actor_filter="amina",
        since="2000-01-01",
        until="2999-12-31",
    )
    assert result["columns"][-2:] == ["prev_hash", "entry_hash"]
    assert result["rows"] == 1
    assert result["total"] == 1
    assert result["action"] == "buyer.create"
    assert result["entity_id"] == 1
    rows = list(csv.DictReader(io.StringIO(target.read_text(encoding="utf-8"))))
    assert [row["detail"] for row in rows] == ["B-01"]
    listed = cli.ok("audit list", action="buyer.create", entity_id=1)["rows"][0]
    assert rows[0]["prev_hash"] == listed["prev_hash"]
    assert rows[0]["entry_hash"] == listed["entry_hash"]
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    # The export itself is audited and chained; the chain still verifies.
    assert cli.ok("audit list", verify=True)["verification"]["valid"] is True
    exports = cli.ok("audit list", action="audit.export")
    assert "action=buyer.create" in exports["rows"][0]["detail"]
    assert "entity_id=1" in exports["rows"][0]["detail"]
    # Offset pages the same newest-first order as the list.
    paged = tmp_path / "paged.csv"
    cli.ok("audit export", path=str(paged), action="buyer.create", limit=1, offset=1)
    paged_rows = list(csv.DictReader(io.StringIO(paged.read_text(encoding="utf-8"))))
    assert [row["detail"] for row in paged_rows] == ["B-01"]
    refused = cli.refused(
        "audit export", path=str(tmp_path / "bad.csv"), since="not-a-date", expect=2
    )
    assert refused["error"] == "bad_date"
    assert not (tmp_path / "bad.csv").exists()
