"""Operations boards: cash timing, supplier quality, cartons and TNA float.

These boards read the same ledgers the transactional commands write,
aggregating in SQL and scoring in Python with stated thresholds, so
the weekly operations meeting argues from one set of numbers.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import out_of_range
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int, row_text


def cash_gap_board(session: Session, *, as_of: date, weeks: int = 8) -> BoardResult:
    """Weekly cash in from due invoices against order value shipping.

    Outstanding invoice balance lands in its due week; open order
    value lands in its ship week as the work that must be funded
    before it can invoice. A week whose shipping value exceeds cash
    due by more than the cumulative surplus is a funding gap week.
    """
    if not 1 <= weeks <= 26:
        raise out_of_range("weeks must be between 1 and 26", field="weeks")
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
        cash_gap_value = cumulative < 0
        gap_weeks += 1 if cash_gap_value else 0
        week_entries.append(
            {
                "week_start": (as_of + timedelta(days=7 * slot)).isoformat(),
                "cash_due_cents": cash_due[slot],
                "invoices_due": invoice_counts[slot],
                "shipping_value_cents": shipping_value[slot],
                "orders_shipping": shipping_orders[slot],
                "cumulative_cents": cumulative,
                "state": "gap" if cash_gap_value else "funded",
            }
        )
    return (
        as_of,
        week_entries,
        "funding_gap" if gap_weeks else "funded_horizon",
        {
            "weeks": weeks,
            "total_cash_due_cents": sum(cash_due),
            "total_shipping_value_cents": sum(shipping_value),
            "gap_weeks": gap_weeks,
        },
    )


def supplier_roll_quality(session: Session, *, as_of: date) -> BoardResult:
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
        " dec_sum(inspected_m) AS inspected_m,"
        " SUM(points) AS points,"
        " dec_sum(length_m) AS length_m"
        " FROM fabric_rolls GROUP BY supplier ORDER BY supplier",
        (),
    )
    quality_entries: list[Payload] = []
    for supplier_row in supplier_rows:
        inspected = Decimal(str(supplier_row["inspected_m"] or 0))
        points = row_int(supplier_row, "points")
        supplier_roll_rolls = row_int(supplier_row, "rolls")
        rejected = row_int(supplier_row, "rejected")
        supplier_roll_rate = Decimal(points) * 100 / inspected if inspected > 0 else None
        supplier_roll_state = (
            "review"
            if supplier_roll_rate is not None and supplier_roll_rate > 40
            else "watch"
            if rejected and Decimal(rejected) / supplier_roll_rolls > Decimal("0.1")
            else "clean"
        )
        quality_entries.append(
            {
                "supplier": supplier_row["supplier"],
                "rolls": supplier_roll_rolls,
                "rejected": rejected,
                "awaiting_inspection": row_int(supplier_row, "awaiting"),
                "inspected_m": v.quantize(inspected, "0.001"),
                "points_per_100m": v.quantize(supplier_roll_rate)
                if supplier_roll_rate is not None
                else None,
                "rejected_pct": v.percent_text(rejected, supplier_roll_rolls),
                "state": supplier_roll_state,
            }
        )
    review = sum(
        1 for supplier_roll_entry in quality_entries if supplier_roll_entry["state"] == "review"
    )
    watch = sum(
        1 for supplier_roll_entry in quality_entries if supplier_roll_entry["state"] == "watch"
    )
    return (
        as_of,
        quality_entries,
        ("supplier_review" if review else "supplier_watch" if watch else "suppliers_clean"),
        {"suppliers": len(quality_entries), "review": review, "watch": watch},
    )


def carton_cube_board(session: Session, *, as_of: date) -> BoardResult:
    """Packed carton weight discipline by open order.

    Kilograms per piece exposes cartons packed far from the order's
    own average: heavy cartons risk buyer chargebacks and light ones
    waste freight cube. Orders whose heaviest carton exceeds the
    25 kg handling limit, or with unweighed cartons, are flagged.
    """
    carton_rows = session.fetchall(
        "SELECT po.code AS po, COUNT(*) AS cartons, SUM(c.quantity) AS pieces,"
        " dec_sum(c.gross_weight_kg) AS gross_kg,"
        " dec_max(c.gross_weight_kg) AS heaviest_kg,"
        " SUM(CASE WHEN c.gross_weight_kg COLLATE DEC > '25' THEN 1 ELSE 0 END)"
        "   AS overweight,"
        " SUM(CASE WHEN c.gross_weight_kg COLLATE DEC <= '0' THEN 1 ELSE 0 END)"
        "   AS unweighed"
        " FROM cartons c JOIN purchase_orders po ON po.id = c.po_id"
        " WHERE po.status IN ('confirmed', 'in_production') AND c.status != 'held'"
        " GROUP BY po.code ORDER BY po.code",
        (),
    )
    cube_entries: list[Payload] = []
    for carton_row in carton_rows:
        carton_cube_pieces = row_int(carton_row, "pieces")
        gross = Decimal(str(carton_row["gross_kg"] or 0))
        overweight = row_int(carton_row, "overweight")
        unweighed = row_int(carton_row, "unweighed")
        carton_cube_state = (
            "overweight" if overweight else "unweighed" if unweighed else "within_limits"
        )
        cube_entries.append(
            {
                "po": carton_row["po"],
                "cartons": row_int(carton_row, "cartons"),
                "pieces": carton_cube_pieces,
                "gross_kg": v.quantize(gross, "0.001"),
                "kg_per_piece": v.quantize(gross / carton_cube_pieces, "0.0001")
                if carton_cube_pieces
                else None,
                "heaviest_kg": v.quantize(Decimal(str(carton_row["heaviest_kg"] or 0)), "0.001"),
                "overweight_cartons": overweight,
                "unweighed_cartons": unweighed,
                "state": carton_cube_state,
            }
        )
    flagged = sum(
        1 for carton_cube_entry in cube_entries if carton_cube_entry["state"] != "within_limits"
    )
    return (
        as_of,
        cube_entries,
        "carton_review" if flagged else "cartons_within_limits",
        {
            "orders_packed": len(cube_entries),
            "flagged": flagged,
            "total_cartons": sum(
                int(str(carton_cube_entry["cartons"])) for carton_cube_entry in cube_entries
            ),
        },
    )


def tna_float_board(session: Session, *, as_of: date) -> BoardResult:
    """Float left in each open order's time-and-action calendar.

    Float is days from the latest planned pending task to the ship
    date; negative float means the calendar itself already promises
    shipment after the ship date. Blocked tasks consume float first,
    so they are counted beside the float they threaten.
    """
    float_rows = session.fetchall(
        "SELECT po.code AS po, po.ship_date,"
        " COUNT(t.id) AS pending_tasks,"
        " SUM(CASE WHEN t.status = 'blocked' THEN 1 ELSE 0 END) AS blocked_tasks,"
        " MAX(t.planned_date) AS latest_planned,"
        " MIN(t.planned_date) AS next_planned,"
        " CAST(julianday(po.ship_date) - julianday(MAX(t.planned_date)) AS INTEGER)"
        "   AS float_days,"
        " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship"
        " FROM purchase_orders po JOIN tna_tasks t ON t.po_id = po.id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " AND t.status IN ('pending', 'blocked')"
        " GROUP BY po.code, po.ship_date ORDER BY float_days, po.code",
        (as_of.isoformat(),),
    )
    float_entries: list[Payload] = []
    for float_row in float_rows:
        float_days = row_int(float_row, "float_days")
        blocked = row_int(float_row, "blocked_tasks")
        tna_float_state = (
            "negative_float"
            if float_days < 0
            else "tight_float"
            if float_days <= 7 or blocked
            else "comfortable"
        )
        float_entries.append(
            {
                "po": float_row["po"],
                "ship_date": float_row["ship_date"],
                "days_to_ship": row_int(float_row, "days_to_ship"),
                "pending_tasks": row_int(float_row, "pending_tasks"),
                "blocked_tasks": blocked,
                "next_planned": float_row["next_planned"],
                "latest_planned": float_row["latest_planned"],
                "float_days": float_days,
                "state": tna_float_state,
            }
        )
    negative = sum(
        1 for tna_float_entry in float_entries if tna_float_entry["state"] == "negative_float"
    )
    tight = sum(1 for tna_float_entry in float_entries if tna_float_entry["state"] == "tight_float")
    return (
        as_of,
        float_entries,
        ("float_negative" if negative else "float_tight" if tight else "float_ok"),
        {
            "orders_with_pending_tna": len(float_entries),
            "negative_float": negative,
            "tight_float": tight,
        },
    )
