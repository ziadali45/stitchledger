"""Operations boards: cash timing, supplier quality, cartons and TNA float.

These boards read the same ledgers the transactional commands write,
aggregating in SQL and scoring in Python with stated thresholds, so
the weekly operations meeting argues from one set of numbers.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.render import Payload
from stitchledger.store import Session, row_int, row_text


def cash_gap_board(session: Session, *, as_of: date, weeks: int = 8) -> Payload:
    """Weekly cash in from due invoices against order value shipping.

    Outstanding invoice balance lands in its due week; open order
    value lands in its ship week as the work that must be funded
    before it can invoice. A week whose shipping value exceeds cash
    due by more than the cumulative surplus is a funding gap week.
    """
    if not 1 <= weeks <= 26:
        raise unusable("out_of_range", "weeks must be between 1 and 26", field="weeks")
    horizon_end = as_of + timedelta(days=7 * weeks)
    invoice_rows = session.fetchall(
        "SELECT due_date, SUM(amount_cents - paid_cents) AS outstanding_cents,"
        " COUNT(*) AS invoices FROM invoices"
        " WHERE status IN ('issued', 'part_paid', 'overdue')"
        " AND due_date < ? GROUP BY due_date ORDER BY due_date",
        (horizon_end.isoformat(),),
    )
    shipping_rows = session.fetchall(
        "SELECT ship_date, SUM(quantity * unit_price_cents) AS value_cents,"
        " COUNT(*) AS orders FROM purchase_orders"
        " WHERE status IN ('confirmed', 'in_production') AND ship_date < ?"
        " GROUP BY ship_date ORDER BY ship_date",
        (horizon_end.isoformat(),),
    )

    def week_index(day_text: str) -> int:
        due = v.parse_date(day_text, "date")
        return max(0, (due - as_of).days // 7)

    cash_due = [0] * weeks
    invoice_counts = [0] * weeks
    for invoice_row in invoice_rows:
        slot = week_index(row_text(invoice_row, "due_date"))
        if slot < weeks:
            cash_due[slot] += row_int(invoice_row, "outstanding_cents")
            invoice_counts[slot] += row_int(invoice_row, "invoices")
    shipping_value = [0] * weeks
    shipping_orders = [0] * weeks
    for shipping_row in shipping_rows:
        slot = week_index(row_text(shipping_row, "ship_date"))
        if slot < weeks:
            shipping_value[slot] += row_int(shipping_row, "value_cents")
            shipping_orders[slot] += row_int(shipping_row, "orders")
    week_entries: list[Payload] = []
    cumulative = 0
    gap_weeks = 0
    for slot in range(weeks):
        cumulative += cash_due[slot] - shipping_value[slot]
        gap = cumulative < 0
        gap_weeks += 1 if gap else 0
        week_entries.append(
            {
                "week_start": (as_of + timedelta(days=7 * slot)).isoformat(),
                "cash_due_cents": cash_due[slot],
                "invoices_due": invoice_counts[slot],
                "shipping_value_cents": shipping_value[slot],
                "orders_shipping": shipping_orders[slot],
                "cumulative_cents": cumulative,
                "state": "gap" if gap else "funded",
            }
        )
    return {
        "as_of": as_of.isoformat(),
        "weeks": weeks,
        "total_cash_due_cents": sum(cash_due),
        "total_shipping_value_cents": sum(shipping_value),
        "gap_weeks": gap_weeks,
        "rows": week_entries,
        "verdict": "funding_gap" if gap_weeks else "funded_horizon",
    }


def supplier_roll_quality(session: Session, *, as_of: date) -> Payload:
    """Fabric supplier quality from roll inspection points and rejects.

    Points per hundred inspected metres is the four-point system's
    comparable rate; rejected share and uninspected backlog sit
    beside it so a supplier cannot look clean by shipping rolls that
    nobody has inspected yet. Above forty points is review territory.
    """
    supplier_rows = session.fetchall(
        "SELECT CASE WHEN supplier = '' THEN 'unnamed' ELSE supplier END AS supplier,"
        " COUNT(*) AS rolls,"
        " SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected,"
        " SUM(CASE WHEN status = 'received' THEN 1 ELSE 0 END) AS awaiting,"
        " SUM(CAST(inspected_m AS REAL)) AS inspected_m,"
        " SUM(points) AS points,"
        " SUM(CAST(length_m AS REAL)) AS length_m"
        " FROM fabric_rolls GROUP BY supplier ORDER BY supplier",
        (),
    )
    quality_entries: list[Payload] = []
    for supplier_row in supplier_rows:
        inspected = Decimal(str(supplier_row["inspected_m"] or 0))
        points = row_int(supplier_row, "points")
        rolls = row_int(supplier_row, "rolls")
        rejected = row_int(supplier_row, "rejected")
        rate = Decimal(points) * 100 / inspected if inspected > 0 else None
        state = (
            "review"
            if rate is not None and rate > 40
            else "watch"
            if rejected and Decimal(rejected) / rolls > Decimal("0.1")
            else "clean"
        )
        quality_entries.append(
            {
                "supplier": supplier_row["supplier"],
                "rolls": rolls,
                "rejected": rejected,
                "awaiting_inspection": row_int(supplier_row, "awaiting"),
                "inspected_m": v.quantize(inspected, "0.001"),
                "points_per_100m": v.quantize(rate) if rate is not None else None,
                "rejected_pct": v.percent_text(rejected, rolls),
                "state": state,
            }
        )
    review = sum(1 for entry in quality_entries if entry["state"] == "review")
    watch = sum(1 for entry in quality_entries if entry["state"] == "watch")
    return {
        "as_of": as_of.isoformat(),
        "suppliers": len(quality_entries),
        "review": review,
        "watch": watch,
        "rows": quality_entries,
        "verdict": "supplier_review"
        if review
        else "supplier_watch"
        if watch
        else "suppliers_clean",
    }
