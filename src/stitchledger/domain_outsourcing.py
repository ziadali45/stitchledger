"""Outsourcing analytics: vendor scorecards, exposure, process yield.

The subcontract board lists open orders. This module judges the
vendor relationship: a declared scorecard combining reject quality,
overdue delivery and completion of work already due; the open
exposure concentrated with each vendor; and the effective cost per
accepted piece by process once rejected pieces carry a stated
handling cost. Weights and thresholds are stated in the payloads so
a vendor can be argued about from evidence, not anecdote.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.domain_analysis_common import (
    band_of,
    decimal_fields,
    field_totals,
    has_value,
    names_where,
    q2,
    quotient_text,
    total,
    verdict_of,
)
from stitchledger.domain_incentives import validate_period
from stitchledger.render import BoardResult, Payload, field_tuple, field_values, picked
from stitchledger.store import Session, row_int


def vendor_scorecard_board(session: Session, *, as_of: date) -> BoardResult:
    """Per-vendor score from quality, delivery and due completion.

    Quality carries fifty points scaled by the accepted share of
    accounted pieces, delivery thirty points less ten per overdue
    open order, and completion twenty points scaled by the accounted
    share of pieces whose due date has arrived. Work not yet due
    cannot lower the completion component, and a vendor with no
    accounted pieces earns half the quality points: unproven is not
    the same as flawless.
    """
    day = as_of.isoformat()
    vendor_scorecard_rows = session.fetchall(
        "SELECT vendor, COUNT(*) AS orders, SUM(quantity) AS sent,"
        " SUM(received_qty) AS received, SUM(rejected_qty) AS rejected,"
        " SUM(quantity - received_qty - rejected_qty) AS outstanding,"
        " SUM(received_qty * rate_cents_per_piece) AS payable_cents,"
        " SUM(CASE WHEN status IN ('sent', 'partially_received') AND due_date < ?"
        "   THEN 1 ELSE 0 END)"
        "   AS overdue_orders,"
        " SUM(CASE WHEN due_date <= ? THEN quantity ELSE 0 END) AS due_sent,"
        " SUM(CASE WHEN due_date <= ? THEN received_qty + rejected_qty ELSE 0 END)"
        "   AS due_accounted,"
        " MAX(CASE WHEN status IN ('sent', 'partially_received') AND due_date < ?"
        "   THEN julianday(?) - julianday(due_date) END) AS max_days_late"
        + rt.SUBCONTRACT_FROM
        + " GROUP BY vendor ORDER BY vendor",
        (day, day, day, day, day),
    )
    vendor_scorecard_entries: list[Payload] = []
    for row in vendor_scorecard_rows:
        received, rejected, overdue, due_sent, due_accounted = field_tuple(
            row, row_int, "received", "rejected", "overdue_orders", "due_sent", "due_accounted"
        )
        accounted = received + rejected
        quality = Decimal(50) * (Decimal(received) / accounted) if accounted else Decimal(25)
        delivery = Decimal(max(30 - 10 * overdue, 0))
        completion = Decimal(20) * Decimal(due_accounted) / due_sent if due_sent else Decimal(20)
        components = decimal_fields(
            quality_points=quality, delivery_points=delivery, completion_points=completion
        )
        vendor_scorecard_score = sum(
            (Decimal(points) for points in components.values() if points), Decimal(0)
        )
        band = band_of(vendor_scorecard_score, ((85, "preferred"), (70, "acceptable")), "probation")
        vendor_scorecard_entries.append(
            {
                **picked(row, "vendor"),
                **field_values(row, row_int, "orders", "sent"),
                "received": received,
                "rejected": rejected,
                **field_values(row, row_int, "outstanding", "payable_cents"),
                "reject_rate_pct": v.percent_text(rejected, accounted),
                "overdue_orders": overdue,
                "max_days_late": (
                    int(Decimal(str(row["max_days_late"])))
                    if row["max_days_late"] is not None
                    else 0
                ),
                "due_completion_pct": (
                    v.percent_text(due_accounted, due_sent) if due_sent else "100.00"
                ),
                "components": components,
                "score": q2(vendor_scorecard_score),
                "band": band,
            }
        )
    vendor_scorecard_entries.sort(
        key=lambda item: (-Decimal(str(item["score"])), str(item["vendor"]))
    )
    vendor_scorecard_verdict = verdict_of(
        (has_value(vendor_scorecard_entries, "band", "probation"), "probation_present"),
        (has_value(vendor_scorecard_entries, "band", "acceptable"), "acceptable_present"),
        (bool(vendor_scorecard_entries), "preferred_vendors"),
        default="no_vendors",
    )
    return vendor_scorecard_verdict, {
        "as_of": day,
        "weights": {"quality": 50, "delivery": 30, "completion": 20},
        "vendors": len(vendor_scorecard_entries),
        "probation": names_where(vendor_scorecard_entries, "band", "probation", "vendor"),
        "rows": vendor_scorecard_entries,
    }


def subcontract_exposure_board(session: Session, *, as_of: date) -> BoardResult:
    """Open pieces and value at risk by vendor, with concentration.

    Outstanding value prices unreturned pieces at the contracted
    rate: it is the amount of work whose return the factory is
    waiting on, separate from the payable already earned on accepted
    pieces.
    """
    day = as_of.isoformat()
    subcontract_exposure_rows = session.fetchall(
        "SELECT vendor, COUNT(*) AS open_orders, SUM(quantity) AS sent,"
        " SUM(quantity - received_qty - rejected_qty) AS outstanding,"
        " SUM(received_qty * rate_cents_per_piece) AS payable_cents,"
        " SUM((quantity - received_qty - rejected_qty) * rate_cents_per_piece)"
        "   AS outstanding_value_cents,"
        " SUM(CASE WHEN due_date < ? THEN 1 ELSE 0 END) AS overdue_orders,"
        " SUM(CASE WHEN due_date < ?"
        "   THEN quantity - received_qty - rejected_qty ELSE 0 END)"
        "   AS overdue_outstanding,"
        " MIN(due_date) AS oldest_due,"
        " MIN(CASE WHEN due_date >= ? THEN due_date END) AS next_due"
        " FROM subcontract_orders"
        " WHERE status IN ('sent', 'partially_received')"
        " GROUP BY vendor ORDER BY outstanding DESC, vendor",
        (day, day, day),
    )
    total_outstanding = sum(row_int(row, "outstanding") for row in subcontract_exposure_rows)
    subcontract_exposure_entries: list[Payload] = []
    for row in subcontract_exposure_rows:
        outstanding = row_int(row, "outstanding")
        subcontract_exposure_entries.append(
            {
                **picked(row, "vendor"),
                **field_values(row, row_int, "open_orders", "sent"),
                "outstanding": outstanding,
                "share_pct": v.percent_text(outstanding, total_outstanding),
                **field_values(
                    row,
                    row_int,
                    "payable_cents",
                    "outstanding_value_cents",
                    "overdue_orders",
                    "overdue_outstanding",
                ),
                **picked(row, "oldest_due", "next_due"),
            }
        )
    overdue_outstanding = total(subcontract_exposure_entries, "overdue_outstanding")
    top = subcontract_exposure_entries[0] if subcontract_exposure_entries else None
    subcontract_exposure_verdict = verdict_of(
        (not total_outstanding, "no_exposure"),
        (bool(overdue_outstanding), "overdue_exposure"),
        (top is not None and Decimal(str(top["share_pct"])) >= 60, "concentrated_exposure"),
        default="spread_exposure",
    )
    return subcontract_exposure_verdict, {
        "as_of": day,
        "vendors": len(subcontract_exposure_entries),
        "total_outstanding": total_outstanding,
        "overdue_outstanding": overdue_outstanding,
        **field_totals(subcontract_exposure_entries, "payable_cents", "outstanding_value_cents"),
        "top_vendor": top["vendor"] if top else None,
        "top_share_pct": top["share_pct"] if top else "0.00",
        "rows": subcontract_exposure_entries,
    }


def process_yield_board(
    session: Session, *, period: str, reject_handling_cents_per_piece: int = 0
) -> BoardResult:
    """Yield and effective cost per accepted piece by process.

    Orders are grouped by the month they were sent. The contracted
    rate is paid only on accepted pieces; the effective cost adds a
    caller-stated handling cost for each rejected piece, so a cheap
    rate with a high reject rate stops looking cheap.
    """
    yield_period = validate_period(period)
    handling = v.int_range(
        reject_handling_cents_per_piece, "reject_handling_cents_per_piece", 0, 100_000
    )
    process_yield_rows = session.fetchall(
        "SELECT process, COUNT(*) AS orders, SUM(quantity) AS sent,"
        " SUM(received_qty) AS received, SUM(rejected_qty) AS rejected,"
        " SUM(quantity - received_qty - rejected_qty) AS outstanding,"
        " SUM(received_qty * rate_cents_per_piece) AS payable_cents"
        + rt.SUBCONTRACT_FROM
        + " AND substr(sent_date, 1, 7) = ? GROUP BY process ORDER BY process",
        (yield_period,),
    )
    process_yield_entries: list[Payload] = []
    for row in process_yield_rows:
        sent, received, rejected, payable = field_tuple(
            row, row_int, "sent", "received", "rejected", "payable_cents"
        )
        accounted = received + rejected
        reject_rate = Decimal(rejected * 100) / accounted if accounted else Decimal(0)
        process_yield_state = verdict_of(
            (accounted >= 50 and reject_rate >= 5, "high_reject"),
            (accounted >= 50 and reject_rate >= 2, "watch"),
            (bool(accounted), "yield_ok"),
            default="no_receipts",
        )
        process_yield_entries.append(
            {
                **picked(row, "process"),
                **field_values(row, row_int, "orders"),
                "sent": sent,
                "received": received,
                "rejected": rejected,
                **field_values(row, row_int, "outstanding"),
                "accounted_pct": v.percent_text(accounted, sent),
                "yield_pct": v.percent_text(received, sent),
                "reject_rate_pct": v.percent_text(rejected, accounted),
                "payable_cents": payable,
                "contracted_cents_per_accepted": quotient_text(payable, received),
                "effective_cents_per_accepted": quotient_text(
                    payable + rejected * handling, received
                ),
                "state": process_yield_state,
            }
        )
    process_yield_entries.sort(
        key=lambda item: (-Decimal(str(item["reject_rate_pct"])), str(item["process"]))
    )
    process_yield_verdict = verdict_of(
        (has_value(process_yield_entries, "state", "high_reject"), "high_reject_present"),
        (has_value(process_yield_entries, "state", "watch"), "watch_present"),
        (bool(process_yield_entries), "yield_ok"),
        default="no_orders",
    )
    return process_yield_verdict, {
        "period": yield_period,
        "reject_handling_cents_per_piece": handling,
        "processes": len(process_yield_entries),
        **field_totals(process_yield_entries, "sent", "received", "rejected", "payable_cents"),
        "rows": process_yield_entries,
    }
