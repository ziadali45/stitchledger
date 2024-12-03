"""Forward-looking risk boards over orders, fabric, lines and defects.

Each board aggregates in SQL and scores in Python with the weights
stated in its docstring, so a merchandiser can see why an order or
line is flagged instead of trusting a colour. Verdicts name the
worst band present; negative verdicts answer exit 1 at the CLI.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.render import Payload
from stitchledger.store import Session, row_int, row_text


def order_risk_scoreboard(session: Session, *, as_of: date) -> Payload:
    """Open orders scored by time, production, packing and TNA slippage.

    Score is 0-100: up to 40 for ship-date pressure inside thirty
    days, 30 for the unproduced share, 20 for the unpacked share and
    10 for overdue TNA tasks capped at five. Bands: 70+ critical,
    45+ watch, otherwise steady. Produced and packed come from the
    entry and carton ledgers, never from order status text.
    """
    day = as_of.isoformat()
    order_rows = session.fetchall(
        "SELECT po.code AS po, b.code AS buyer, po.quantity, po.ship_date,"
        " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship,"
        " COALESCE((SELECT SUM(produced) FROM production_entries pe"
        "   WHERE pe.po_id = po.id), 0) AS produced,"
        " COALESCE((SELECT SUM(quantity) FROM cartons c"
        "   WHERE c.po_id = po.id AND c.status != 'held'), 0) AS packed,"
        " (SELECT COUNT(*) FROM tna_tasks t WHERE t.po_id = po.id"
        "   AND t.status IN ('pending', 'blocked') AND t.planned_date < ?) AS tna_overdue"
        " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code",
        (day, day),
    )
    risk_entries: list[Payload] = []
    for order_row in order_rows:
        order_risk_quantity = row_int(order_row, "quantity")
        days_to_ship = row_int(order_row, "days_to_ship")
        produced = row_int(order_row, "produced")
        packed = row_int(order_row, "packed")
        overdue_tasks = row_int(order_row, "tna_overdue")
        time_pressure = (
            Decimal(40)
            if days_to_ship <= 0
            else max(Decimal(0), Decimal(40) * (30 - days_to_ship) / 30)
        )
        unproduced_share = (
            Decimal(max(order_risk_quantity - produced, 0)) / order_risk_quantity
            if order_risk_quantity
            else Decimal(0)
        )
        unpacked_share = (
            Decimal(max(order_risk_quantity - packed, 0)) / order_risk_quantity
            if order_risk_quantity
            else Decimal(0)
        )
        order_risk_score = (
            time_pressure + 30 * unproduced_share + 20 * unpacked_share + 2 * min(overdue_tasks, 5)
        )
        band = (
            "critical"
            if order_risk_score >= 70
            else "watch"
            if order_risk_score >= 45
            else "steady"
        )
        risk_entries.append(
            {
                "po": order_row["po"],
                "buyer": order_row["buyer"],
                "quantity": order_risk_quantity,
                "ship_date": order_row["ship_date"],
                "days_to_ship": days_to_ship,
                "produced": produced,
                "packed": packed,
                "tna_overdue": overdue_tasks,
                "risk_score": v.quantize(order_risk_score),
                "band": band,
            }
        )
    critical = sum(1 for order_risk_entry in risk_entries if order_risk_entry["band"] == "critical")
    watch = sum(1 for order_risk_entry in risk_entries if order_risk_entry["band"] == "watch")
    return {
        "as_of": day,
        "open_orders": len(risk_entries),
        "critical": critical,
        "watch": watch,
        "rows": risk_entries,
        "verdict": "critical_present" if critical else "watch_present" if watch else "steady_book",
    }


def fabric_cover_horizon(session: Session, *, as_of: date) -> Payload:
    """Inspected free metres against held demand, by fabric and colour.

    Cover is free inspected metres over metres already held in
    reservations for open orders. Below one means held orders alone
    exhaust inspected stock and new cutting must wait for inspection;
    uninspected length is named separately so it is never counted as
    cover it has not earned yet.
    """
    cover_rows = session.fetchall(
        "SELECT fr.fabric_code, fr.colour,"
        " SUM(CAST(fr.inspected_m AS REAL)) AS inspected_m,"
        " SUM(CASE WHEN fr.status = 'received' THEN CAST(fr.length_m AS REAL)"
        "     ELSE 0 END) AS uninspected_m,"
        " COUNT(*) AS rolls"
        " FROM fabric_rolls fr WHERE fr.status != 'rejected'"
        " GROUP BY fr.fabric_code, fr.colour"
        " ORDER BY fr.fabric_code, fr.colour",
        (),
    )
    held_rows = session.fetchall(
        "SELECT fr.fabric_code, fr.colour, SUM(CAST(r.metres AS REAL)) AS held_m,"
        " COUNT(DISTINCT r.po_id) AS held_orders"
        " FROM reservations r JOIN fabric_rolls fr ON fr.id = r.roll_id"
        " JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE r.status = 'held' AND po.status IN ('confirmed', 'in_production')"
        " GROUP BY fr.fabric_code, fr.colour",
        (),
    )
    held_by_key = {
        (row_text(held_row, "fabric_code"), row_text(held_row, "colour")): held_row
        for held_row in held_rows
    }
    cover_entries: list[Payload] = []
    for cover_row in cover_rows:
        key = (row_text(cover_row, "fabric_code"), row_text(cover_row, "colour"))
        inspected = Decimal(str(cover_row["inspected_m"] or 0))
        held_match = held_by_key.get(key)
        held = Decimal(str(held_match["held_m"])) if held_match else Decimal(0)
        free = inspected - held
        cover_ratio = free / held if held > 0 else None
        fabric_cover_state = (
            "short"
            if free < 0
            else "thin"
            if cover_ratio is not None and cover_ratio < Decimal("0.25")
            else "covered"
        )
        cover_entries.append(
            {
                "fabric_code": key[0],
                "colour": key[1],
                "rolls": row_int(cover_row, "rolls"),
                "inspected_m": v.quantize(inspected, "0.001"),
                "held_m": v.quantize(held, "0.001"),
                "free_m": v.quantize(free, "0.001"),
                "uninspected_m": v.quantize(Decimal(str(cover_row["uninspected_m"] or 0)), "0.001"),
                "held_orders": row_int(held_match, "held_orders") if held_match else 0,
                "cover_ratio": v.quantize(cover_ratio, "0.0001")
                if cover_ratio is not None
                else None,
                "state": fabric_cover_state,
            }
        )
    short = sum(1 for fabric_cover_entry in cover_entries if fabric_cover_entry["state"] == "short")
    thin = sum(1 for fabric_cover_entry in cover_entries if fabric_cover_entry["state"] == "thin")
    return {
        "as_of": as_of.isoformat(),
        "fabric_colours": len(cover_entries),
        "short": short,
        "thin": thin,
        "rows": cover_entries,
        "verdict": "cover_short" if short else "cover_thin" if thin else "cover_ok",
    }


def line_efficiency_trend(session: Session, *, as_of: date, window_days: int = 14) -> Payload:
    """Sewing-line output trend: recent window against the one before.

    Daily produced totals per line feed a least-squares slope over
    the recent window, and defects per hundred units compare across
    windows. A line is falling when its slope is negative and recent
    output is under ninety percent of the prior window, so one quiet
    day alone never flags a line.
    """
    if not 3 <= window_days <= 60:
        raise unusable("out_of_range", "window_days must be between 3 and 60", field="window_days")
    recent_start = as_of - timedelta(days=window_days - 1)
    prior_start = recent_start - timedelta(days=window_days)
    daily_rows = session.fetchall(
        "SELECT sl.code AS line, pe.entry_date, SUM(pe.produced) AS produced,"
        " SUM(pe.defects) AS defects"
        " FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id"
        " WHERE pe.entry_date >= ? AND pe.entry_date <= ?"
        " GROUP BY sl.code, pe.entry_date ORDER BY sl.code, pe.entry_date",
        (prior_start.isoformat(), as_of.isoformat()),
    )
    by_line: dict[str, list[tuple[date, int, int]]] = {}
    for daily_row in daily_rows:
        entry_day = v.parse_date(daily_row["entry_date"], "entry_date")
        by_line.setdefault(row_text(daily_row, "line"), []).append(
            (entry_day, row_int(daily_row, "produced"), row_int(daily_row, "defects"))
        )
    trend_entries: list[Payload] = []
    for line_code in sorted(by_line):
        series = by_line[line_code]
        recent = [point for point in series if point[0] >= recent_start]
        prior = [point for point in series if point[0] < recent_start]
        recent_produced = sum(point[1] for point in recent)
        prior_produced = sum(point[1] for point in prior)
        recent_defects = sum(point[2] for point in recent)
        slope = Decimal(0)
        if len(recent) >= 2:
            xs = [Decimal((point[0] - recent_start).days) for point in recent]
            ys = [Decimal(point[1]) for point in recent]
            mean_x = sum(xs, Decimal(0)) / len(xs)
            mean_y = sum(ys, Decimal(0)) / len(ys)
            denominator = sum(((x - mean_x) ** 2 for x in xs), Decimal(0))
            if denominator:
                slope = (
                    sum(
                        ((xs[slot] - mean_x) * (ys[slot] - mean_y) for slot in range(len(xs))),
                        Decimal(0),
                    )
                    / denominator
                )
        falling = slope < 0 and prior_produced > 0 and recent_produced * 10 < prior_produced * 9
        trend_entries.append(
            {
                "line": line_code,
                "recent_produced": recent_produced,
                "prior_produced": prior_produced,
                "recent_dhu": v.quantize(Decimal(recent_defects) * 100 / recent_produced)
                if recent_produced
                else None,
                "slope_pieces_per_day": v.quantize(slope),
                "state": "falling" if falling else "rising" if slope > 0 else "flat",
            }
        )
    falling_lines = sum(
        1 for line_efficiency_entry in trend_entries if line_efficiency_entry["state"] == "falling"
    )
    return {
        "as_of": as_of.isoformat(),
        "window_days": window_days,
        "lines": len(trend_entries),
        "falling": falling_lines,
        "rows": trend_entries,
        "verdict": "line_falling" if falling_lines else "lines_steady",
    }


def defect_cusum_board(session: Session, *, as_of: date, months: int = 6) -> Payload:
    """Cumulative-sum drift per defect code over recent inspected months.

    The first half of the window sets each code's baseline monthly
    mean; later months accumulate deviations from that baseline. A
    CUSUM above twice the baseline means recent months run
    persistently hot, not one bad lot. Codes with under three months
    of history are named but cannot drift against themselves.
    """
    if not 2 <= months <= 24:
        raise unusable("out_of_range", "months must be between 2 and 24", field="months")
    since = (as_of.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    monthly_rows = session.fetchall(
        "SELECT dr.defect_code, substr(i.inspected_date, 1, 7) AS month,"
        " SUM(dr.count) AS defects"
        " FROM defect_records dr JOIN inspections i ON i.id = dr.inspection_id"
        " WHERE i.inspected_date >= ? AND i.inspected_date <= ?"
        " AND i.inspected_date != ''"
        " GROUP BY dr.defect_code, month ORDER BY dr.defect_code, month",
        (since.isoformat(), as_of.isoformat()),
    )
    by_code: dict[str, list[tuple[str, int]]] = {}
    for monthly_row in monthly_rows:
        by_code.setdefault(row_text(monthly_row, "defect_code"), []).append(
            (row_text(monthly_row, "month"), row_int(monthly_row, "defects"))
        )
    cusum_entries: list[Payload] = []
    for defect_code in sorted(by_code):
        series = by_code[defect_code]
        counts = [Decimal(defect_cusum_count) for _, defect_cusum_count in series]
        baseline_months = max(1, len(counts) // 2)
        mean_count = sum(counts[:baseline_months], Decimal(0)) / baseline_months
        running = Decimal(0)
        peak = Decimal(0)
        for defect_cusum_count in counts[baseline_months:]:
            running += defect_cusum_count - mean_count
            peak = max(peak, running)
        drifting = len(counts) >= 3 and running > 2 * mean_count and mean_count > 0
        cusum_entries.append(
            {
                "defect_code": defect_code,
                "months_seen": len(series),
                "total_defects": int(sum(counts, Decimal(0))),
                "baseline_monthly_mean": v.quantize(mean_count),
                "cusum_end": v.quantize(running),
                "cusum_peak": v.quantize(peak),
                "latest_month": series[-1][0],
                "latest_count": series[-1][1],
                "state": "drifting" if drifting else "stable",
            }
        )
    drifting_codes = sum(
        1 for defect_cusum_entry in cusum_entries if defect_cusum_entry["state"] == "drifting"
    )
    return {
        "as_of": as_of.isoformat(),
        "months": months,
        "defect_codes": len(cusum_entries),
        "drifting": drifting_codes,
        "rows": cusum_entries,
        "verdict": "defect_drift" if drifting_codes else "defects_stable",
    }
