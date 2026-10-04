"""Fabric supplier scorecard: inspection outcomes by supplier.

A supplier is judged by what inspection finds, not by quoted price:
rolls rejected at four-point inspection, average defect points on
rolls that passed, and laboratory test verdicts on their fabric.
The scorecard answers for one supplier; the board ranks every
supplier by rejection rate so purchasing sees the worst first.
Both are one declared row query: lab verdicts pre-aggregate in a
subquery so the join cannot fan roll counts out per test.
"""

from __future__ import annotations

from typing import cast

from stitchledger import validate as v
from stitchledger.boards import declared_rows
from stitchledger.errors import refuse
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session

_SUPPLIER_SQL = (
    "SELECT r.supplier AS supplier_name, COUNT(*) AS rolls,"
    " COALESCE(dec_sum(r.length_m), '0') AS metres,"
    " SUM(CASE WHEN r.status IN ('inspected','reserved','issued','exhausted')"
    " THEN 1 ELSE 0 END) AS passed_rolls,"
    " SUM(CASE WHEN r.status = 'rejected' THEN 1 ELSE 0 END) AS rejected_rolls,"
    " SUM(CASE WHEN r.status = 'received' THEN 1 ELSE 0 END) AS awaiting_rolls,"
    " COALESCE(SUM(CASE WHEN r.status IN ('inspected','reserved','issued','exhausted')"
    " THEN r.points ELSE 0 END), 0) AS points,"
    " COALESCE(t.tests_passed, 0) AS tests_passed,"
    " COALESCE(t.tests_failed, 0) AS tests_failed"
    " FROM fabric_rolls r LEFT JOIN ("
    "  SELECT fr.supplier AS supplier,"
    "  SUM(CASE WHEN ft.verdict = 'pass' THEN 1 ELSE 0 END) AS tests_passed,"
    "  SUM(CASE WHEN ft.verdict = 'fail' THEN 1 ELSE 0 END) AS tests_failed"
    "  FROM fabric_tests ft JOIN fabric_rolls fr ON fr.id = ft.roll_id"
    "  WHERE ft.status = 'closed' GROUP BY fr.supplier"
    " ) t ON t.supplier = r.supplier"
    " WHERE (? = '' OR r.supplier = ?)"
    " GROUP BY r.supplier"
    " ORDER BY COALESCE(dec_div(rejected_rolls * 100, passed_rolls + rejected_rolls), '0')"
    " COLLATE DEC DESC,"
    " CASE WHEN r.supplier = '' THEN 'unspecified' ELSE r.supplier END"
)

_SUPPLIER_FIELDS = (
    "supplier=supplier_name or 'unspecified';rolls;"
    "metres=str(q(dec(metres)));passed_rolls;rejected_rolls;awaiting_rolls;"
    "_decided=passed_rolls + rejected_rolls;"
    "rejection_rate_pct=pct_text(rejected_rolls, _decided);"
    "avg_points_per_passed_roll=str(q(dec(points) / passed_rolls))"
    " if passed_rolls else '0.00';"
    "tests_passed;tests_failed;"
    "verdict='quality_risk' if (_decided and rejected_rolls * 5 >= _decided)"
    " or (tests_failed and tests_failed > tests_passed)"
    " else 'watch' if rejected_rolls or tests_failed else 'reliable'"
)


def supplier_scorecard(session: Session, *, supplier: object) -> Payload:
    """Inspection and lab-test record for one fabric supplier."""
    name = v.require_text(supplier, "supplier", max_len=200)
    result = declared_rows(
        session,
        _SUPPLIER_SQL,
        (name, name),
        _SUPPLIER_FIELDS,
        "'scorecard'",
        "suppliers=len(entries)",
    )
    rows = cast("list[Payload]", cast("tuple[str, Payload]", result)[1]["rows"])
    if not rows:
        refuse("unknown_supplier", f"no fabric rolls from supplier {name!r}", supplier=name)
    return {"supplier": name, **rows[0]}


def supplier_board(session: Session) -> BoardResult:
    """Every supplier ranked by roll rejection rate, worst first."""
    return declared_rows(
        session,
        _SUPPLIER_SQL,
        ("", ""),
        _SUPPLIER_FIELDS,
        "'risk_present' if n_where('verdict', 'quality_risk') else 'no_quality_risk'",
        "suppliers=len(entries);"
        "quality_risk_suppliers=[e['supplier'] for e in entries"
        " if e['verdict'] == 'quality_risk']",
    )
