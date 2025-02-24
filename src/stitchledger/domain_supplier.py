"""Fabric supplier scorecard: inspection outcomes by supplier.

A supplier is judged by what inspection finds, not by quoted price:
rolls rejected at four-point inspection, average defect points on
rolls that passed, and laboratory test verdicts on their fabric.
The scorecard answers for one supplier; the board ranks every
supplier by rejection rate so purchasing sees the worst first.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.render import Payload, verdict_payload
from stitchledger.store import Session, row_int


def _supplier_rows(session: Session, supplier: str = "") -> list[Payload]:
    _supplier_rows_rows = session.fetchall(
        "SELECT supplier, COUNT(*) AS rolls,"
        " COALESCE(dec_sum(length_m), '0') AS metres,"
        " SUM(CASE WHEN status IN ('inspected','reserved','issued','exhausted')"
        " THEN 1 ELSE 0 END) AS passed_rolls,"
        " SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_rolls,"
        " SUM(CASE WHEN status = 'received' THEN 1 ELSE 0 END) AS awaiting_rolls,"
        " COALESCE(SUM(CASE WHEN status IN ('inspected','reserved','issued','exhausted')"
        " THEN points ELSE 0 END), 0) AS points"
        " FROM fabric_rolls WHERE (? = '' OR supplier = ?)"
        " GROUP BY supplier",
        (supplier, supplier),
    )
    tests = session.fetchall(
        "SELECT r.supplier AS supplier,"
        " SUM(CASE WHEN t.verdict = 'pass' THEN 1 ELSE 0 END) AS tests_passed,"
        " SUM(CASE WHEN t.verdict = 'fail' THEN 1 ELSE 0 END) AS tests_failed"
        " FROM fabric_tests t JOIN fabric_rolls r ON r.id = t.roll_id"
        " WHERE t.status = 'closed' AND (? = '' OR r.supplier = ?)"
        " GROUP BY r.supplier",
        (supplier, supplier),
    )
    tests_by_supplier = {str(row["supplier"]): row for row in tests}
    out: list[Payload] = []
    for row in _supplier_rows_rows:
        name = str(row["supplier"])
        supplier_rows_rolls = row_int(row, "rolls")
        passed = row_int(row, "passed_rolls")
        rejected = row_int(row, "rejected_rolls")
        decided = passed + rejected
        test_row = tests_by_supplier.get(name)
        tests_passed = row_int(test_row, "tests_passed") if test_row else 0
        tests_failed = row_int(test_row, "tests_failed") if test_row else 0
        rejection_rate = Decimal(rejected * 100) / Decimal(decided) if decided else Decimal(0)
        if rejection_rate >= 20 or (tests_failed and tests_failed > tests_passed):
            supplier_rows_verdict = "quality_risk"
        elif rejected or tests_failed:
            supplier_rows_verdict = "watch"
        else:
            supplier_rows_verdict = "reliable"
        out.append(
            {
                "supplier": name or "unspecified",
                "rolls": supplier_rows_rolls,
                "metres": str(v.quantize(Decimal(str(row["metres"])), "0.01")),
                "passed_rolls": passed,
                "rejected_rolls": rejected,
                "awaiting_rolls": row_int(row, "awaiting_rolls"),
                "rejection_rate_pct": v.percent_text(rejected, decided),
                "avg_points_per_passed_roll": str(
                    v.quantize(Decimal(row_int(row, "points")) / Decimal(passed), "0.01")
                )
                if passed
                else "0.00",
                "tests_passed": tests_passed,
                "tests_failed": tests_failed,
                "verdict": supplier_rows_verdict,
            }
        )
    out.sort(key=lambda item: (-Decimal(str(item["rejection_rate_pct"])), str(item["supplier"])))
    return out


def supplier_scorecard(session: Session, *, supplier: object) -> Payload:
    """Inspection and lab-test record for one fabric supplier."""
    name = v.require_text(supplier, "supplier", max_len=200)
    supplier_scorecard_rows = _supplier_rows(session, name)
    if not supplier_scorecard_rows:
        raise refused("unknown_supplier", f"no fabric rolls from supplier {name!r}", supplier=name)
    return {"supplier": name, **supplier_scorecard_rows[0]}


def supplier_board(session: Session) -> Payload:
    """Every supplier ranked by roll rejection rate, worst first."""
    supplier_board_rows = _supplier_rows(session)
    risks = [row["supplier"] for row in supplier_board_rows if row["verdict"] == "quality_risk"]
    return verdict_payload(
        "risk_present" if risks else "no_quality_risk",
        suppliers=len(supplier_board_rows),
        quality_risk_suppliers=risks,
        rows=supplier_board_rows,
    )
