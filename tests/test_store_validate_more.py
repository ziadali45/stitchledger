"""Store choke-point and parser branch outcomes."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

from stitchledger import validate as v
from stitchledger.errors import StitchError
from stitchledger.migrations import MIGRATIONS, check_contiguous, migration_hash
from stitchledger.store import (
    Session,
    check_column,
    check_table,
    now_iso,
    row_decimal,
    row_int,
    row_text,
)


@pytest.fixture()
def session(tmp_path: Path) -> Session:
    store = Session.connect(tmp_path / "store.db", create=True)
    store.migrate()
    return store


def test_row_accessors_fail_loudly_on_wrong_types() -> None:
    row: dict[str, object] = {"n": 7, "m": "1.25", "name": "navy", "bad": "x"}
    assert row_int(row, "n") == 7
    assert row_decimal(row, "m") == Decimal("1.25")
    assert row_text(row, "name") == "navy"
    accessors: list[tuple[Callable[[dict[str, object], str], object], str]] = [
        (row_int, "bad"),
        (row_decimal, "bad"),
        (row_text, "n"),
    ]
    for accessor, key in accessors:
        with pytest.raises(StitchError) as caught:
            accessor(row, key)
        assert caught.value.code == "bad_row_value"
    with pytest.raises(StitchError):
        row_int({"flag": True}, "flag")


def test_identifier_allowlists(session: Session) -> None:
    assert check_table("buyers") == "buyers"
    assert check_column("unit_price_cents") == "unit_price_cents"
    for bad_table in ("buyers; DROP TABLE buyers", "sqlite_master", "", "BUYERS"):
        with pytest.raises(StitchError) as caught:
            check_table(bad_table)
        assert caught.value.code == "bad_table"
    for bad_column in ("name;--", "1name", "name-name", ""):
        with pytest.raises(StitchError):
            check_column(bad_column)
    with pytest.raises(StitchError):
        session.insert("not_a_table", {"code": "X"}, actor="a", action="x.create")


def test_insert_update_audit_trail(session: Session) -> None:
    buyer_id = session.insert(
        "buyers",
        {"code": "B-1", "name": "One", "created_at": now_iso()},
        actor="amina",
        action="buyer.create",
    )
    session.update(
        "buyers",
        buyer_id,
        {"name": "One Renamed", "country": "DE"},
        actor="amina",
        action="buyer.update",
        expect={"name": "One"},
    )
    rows = session.fetchall(
        "SELECT actor, action, entity, entity_id, detail FROM audit_log ORDER BY id"
    )
    assert [row["action"] for row in rows] == ["buyer.create", "buyer.update"]
    assert all(row["actor"] == "amina" for row in rows)
    assert rows[0]["detail"] == "B-1"
    assert rows[1]["detail"] == "country,name"
    buyer = session.fetchone("SELECT name, country FROM buyers WHERE id = ?", (buyer_id,))
    assert buyer == {"name": "One Renamed", "country": "DE"}


def test_update_expect_guard_detects_stale_write(session: Session) -> None:
    buyer_id = session.insert(
        "buyers",
        {"code": "B-1", "name": "One", "status": "active", "created_at": now_iso()},
        actor="a",
        action="buyer.create",
    )
    session.update(
        "buyers",
        buyer_id,
        {"status": "on_hold"},
        actor="a",
        action="buyer.transition",
        expect={"status": "active"},
    )
    with pytest.raises(StitchError) as caught:
        session.update(
            "buyers",
            buyer_id,
            {"status": "closed"},
            actor="a",
            action="buyer.transition",
            expect={"status": "active"},
        )
    assert caught.value.code == "stale_record"
    row = session.fetchone("SELECT status FROM buyers WHERE id = ?", (buyer_id,))
    assert row == {"status": "on_hold"}


def test_nested_transaction_savepoint_rollback(session: Session) -> None:
    with session.transaction():
        session.insert(
            "buyers",
            {"code": "B-OUT", "name": "Outer", "created_at": now_iso()},
            actor="a",
            action="buyer.create",
        )
        with pytest.raises(RuntimeError), session.transaction():
            session.insert(
                "buyers",
                {"code": "B-IN", "name": "Inner", "created_at": now_iso()},
                actor="a",
                action="buyer.create",
            )
            raise RuntimeError("inner failure")
    codes = [row["code"] for row in session.fetchall("SELECT code FROM buyers ORDER BY id")]
    assert codes == ["B-OUT"]
    actions = session.fetchall("SELECT detail FROM audit_log ORDER BY id")
    assert len(actions) == 1


def test_outer_transaction_rollback_discards_audit(session: Session) -> None:
    with pytest.raises(RuntimeError), session.transaction():
        session.insert(
            "buyers",
            {"code": "B-X", "name": "Gone", "created_at": now_iso()},
            actor="a",
            action="buyer.create",
        )
        raise RuntimeError("crash")
    assert session.fetchall("SELECT * FROM buyers") == []
    assert session.fetchall("SELECT * FROM audit_log") == []
    assert session.table_counts()["buyers"] == 0


def test_settings_round_trip_and_audit(session: Session) -> None:
    assert session.get_setting("factory_name") == ""
    assert session.get_setting("factory_name", "fallback") == "fallback"
    session.set_setting("factory_name", "Acme Garments", actor="amina")
    session.set_setting("factory_name", "Acme Garments Ltd", actor="amina")
    assert session.get_setting("factory_name") == "Acme Garments Ltd"
    rows = session.fetchall("SELECT action, detail FROM audit_log ORDER BY id")
    assert [row["action"] for row in rows] == ["settings.set", "settings.set"]
    assert all(row["detail"] == "factory_name" for row in rows)


def test_migration_registry_shape() -> None:
    check_contiguous()
    versions = [version for version, _ in MIGRATIONS]
    assert versions == list(range(1, len(versions) + 1))
    for _, statements in MIGRATIONS:
        assert statements
        assert len(migration_hash(statements)) == 64
        for statement in statements:
            assert statement.strip()
            assert "DROP TABLE" not in statement.upper()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("0", 0), ("0.00", 0), ("1", 100), ("1.2", 120), ("1.23", 123), ("999999.99", 99999999)],
)
def test_money_parsing_table(raw: str, expected: int) -> None:
    assert v.parse_money_cents(raw, "amount") == expected
    assert v.format_money(expected) == f"{expected // 100}.{expected % 100:02d}"


@pytest.mark.parametrize("raw", ["1.234", "1,000", "abc", "", "1.2.3", "--5", "NaN", "inf"])
def test_money_parsing_refusals(raw: str) -> None:
    with pytest.raises(StitchError):
        v.parse_money_cents(raw, "amount")


@pytest.mark.parametrize(
    ("raw", "expected"), [("PO-1", "PO-1"), ("a.b_c/d", "a.b_c/d"), ("X" * 64, "X" * 64)]
)
def test_code_parsing_table(raw: str, expected: str) -> None:
    assert v.require_code(raw) == expected


@pytest.mark.parametrize("raw", ["", " has space", "-leading", "semi;colon", "x" * 65, "uni✓"])
def test_code_parsing_refusals(raw: str) -> None:
    with pytest.raises(StitchError):
        v.require_code(raw)


def test_like_escaping_and_quantize() -> None:
    assert v.escape_like("100%_\\") == "100\\%\\_\\\\"
    assert v.escape_like("plain") == "plain"
    assert v.quantize(Decimal("2.345")) == Decimal("2.34")
    assert v.quantize(Decimal("2.355")) == Decimal("2.36")
    assert v.quantize(Decimal("1.23456"), "0.0001") == Decimal("1.2346")
