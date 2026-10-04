"""Exact-decimal SQL surface: aggregates, arithmetic, collation.

Decimal quantities are stored as text; these tests pin that board and
report SQL can sum, maximise, multiply, divide, round and order them
without a binary float ever rounding the ledger.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from stitchledger.store import Session


@pytest.fixture()
def session(tmp_path: Path) -> Session:
    with Session.connect(tmp_path / "dec.db", create=True) as opened:
        opened.migrate()
        yield opened


def scalar(session: Session, sql: str) -> object:
    row = session.fetchone(sql)
    assert row is not None
    return next(iter(row.values()))


def test_dec_sum_is_exact_where_real_would_round(session: Session) -> None:
    session.execute("CREATE TEMP TABLE qty(metres TEXT)")
    for value in ("0.1", "0.2", "123456789.123456789", "0.000000001"):
        session.execute("INSERT INTO qty VALUES (?)", (value,))
    assert scalar(session, "SELECT dec_sum(metres) AS total FROM qty") == "123456789.42345679"
    assert scalar(session, "SELECT dec_sum(metres) AS total FROM qty WHERE 0") is None
    coalesced = "SELECT COALESCE(dec_sum(metres), '0') AS total FROM qty WHERE 0"
    assert scalar(session, coalesced) == "0"


def test_dec_sum_skips_nulls_and_keeps_sign(session: Session) -> None:
    session.execute("CREATE TEMP TABLE qty(metres TEXT)")
    for value in ("10.50", None, "-2.25", "0.00"):
        session.execute("INSERT INTO qty VALUES (?)", (value,))
    assert scalar(session, "SELECT dec_sum(metres) AS total FROM qty") == "8.25"


def test_dec_max_and_min_compare_by_value_not_text(session: Session) -> None:
    session.execute("CREATE TEMP TABLE qty(kg TEXT)")
    for value in ("9.5", "10.25", "2.75", None):
        session.execute("INSERT INTO qty VALUES (?)", (value,))
    assert scalar(session, "SELECT dec_max(kg) AS peak FROM qty") == "10.25"
    assert scalar(session, "SELECT dec_min(kg) AS low FROM qty") == "2.75"
    assert scalar(session, "SELECT dec_max(kg) AS peak FROM qty WHERE 0") is None


def test_dec_mul_prices_consumption_exactly(session: Session) -> None:
    # 1.005 metres at 333 cents: REAL gives 334.664999..., exact is 334.665.
    assert scalar(session, "SELECT dec_mul('1.005', 333) AS cents") == "334.665"
    assert scalar(session, "SELECT dec_mul('2.5', '8', '2.5') AS dose") == "50"
    assert scalar(session, "SELECT dec_mul('2.5', NULL) AS dose") is None


def test_dec_div_and_sub_null_and_zero_rules(session: Session) -> None:
    assert scalar(session, "SELECT dec_div('10', '4') AS rate") == "2.5"
    assert scalar(session, "SELECT dec_div('10', '0') AS rate") is None
    assert scalar(session, "SELECT dec_div(NULL, '4') AS rate") is None
    assert scalar(session, "SELECT dec_sub('1500.00', '0.005') AS free_m") == "1499.995"
    assert scalar(session, "SELECT dec_sub('5', NULL) AS free_m") is None


def test_dec_round_is_half_up_and_keeps_scale(session: Session) -> None:
    assert scalar(session, "SELECT dec_round('2.345', 2) AS kg") == "2.35"
    assert scalar(session, "SELECT dec_round('-2.345', 2) AS kg") == "-2.35"
    assert scalar(session, "SELECT dec_round('12.5', 3) AS kg") == "12.500"
    assert scalar(session, "SELECT dec_round(NULL, 2) AS kg") is None


def test_dec_collation_orders_and_compares_by_value(session: Session) -> None:
    session.execute("CREATE TEMP TABLE qty(metres TEXT)")
    for value in ("9.5", "100", "10.25", "2.75"):
        session.execute("INSERT INTO qty VALUES (?)", (value,))
    rows = session.fetchall("SELECT metres FROM qty ORDER BY metres COLLATE DEC DESC")
    assert [row["metres"] for row in rows] == ["100", "10.25", "9.5", "2.75"]
    heavy = session.fetchall("SELECT metres FROM qty WHERE metres COLLATE DEC > '25'")
    assert [row["metres"] for row in heavy] == ["100"]
    exact = session.fetchall("SELECT metres FROM qty WHERE metres COLLATE DEC = '10.250'")
    assert [row["metres"] for row in exact] == ["10.25"]


def test_dec_sum_refuses_corrupt_text_loudly(session: Session) -> None:
    session.execute("CREATE TEMP TABLE qty(metres TEXT)")
    session.execute("INSERT INTO qty VALUES ('not-a-number')")
    with pytest.raises(sqlite3.OperationalError):
        session.fetchall("SELECT dec_sum(metres) AS total FROM qty")


def test_no_cast_as_real_remains_in_source_sql() -> None:
    """The exact-decimal invariant is pinned: REAL casts do not return."""
    root = Path(__file__).resolve().parent.parent / "src" / "stitchledger"
    offenders = [
        path.name
        for path in sorted(root.glob("*.py"))
        if path.name not in ("store.py", "store_decimal.py")
        and "AS REAL" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []
