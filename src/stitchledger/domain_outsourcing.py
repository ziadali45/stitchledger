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

from stitchledger import validate as v
from stitchledger.domain_incentives import validate_period
from stitchledger.render import BoardResult, Payload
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
        " FROM subcontract_orders WHERE status != 'cancelled'"
        " GROUP BY vendor ORDER BY vendor",
        (day, day, day, day, day),
    )
    vendor_scorecard_entries: list[Payload] = []
    for row in vendor_scorecard_rows:
        received = row_int(row, "received")
        rejected = row_int(row, "rejected")
        accounted = received + rejected
        overdue = row_int(row, "overdue_orders")
        due_sent = row_int(row, "due_sent")
        due_accounted = row_int(row, "due_accounted")
        quality = Decimal(50) * (Decimal(received) / accounted) if accounted else Decimal(25)
        delivery = Decimal(max(30 - 10 * overdue, 0))
        completion = Decimal(20) * Decimal(due_accounted) / due_sent if due_sent else Decimal(20)
        components = {
            "quality_points": v.quantize(quality),
            "delivery_points": v.quantize(delivery),
            "completion_points": v.quantize(completion),
        }
        vendor_scorecard_score = sum(components.values(), Decimal(0))
        if vendor_scorecard_score >= 85:
            band = "preferred"
        elif vendor_scorecard_score >= 70:
            band = "acceptable"
        else:
            band = "probation"
        vendor_scorecard_entries.append(
            {
                "vendor": row["vendor"],
                "orders": row_int(row, "orders"),
                "sent": row_int(row, "sent"),
                "received": received,
                "rejected": rejected,
                "outstanding": row_int(row, "outstanding"),
                "payable_cents": row_int(row, "payable_cents"),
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
                "components": {
                    key: str(vendor_scorecard_value)
                    for key, vendor_scorecard_value in components.items()
                },
                "score": str(v.quantize(vendor_scorecard_score)),
                "band": band,
            }
        )
    vendor_scorecard_entries.sort(
        key=lambda item: (-Decimal(str(item["score"])), str(item["vendor"]))
    )
    if any(row["band"] == "probation" for row in vendor_scorecard_entries):
        vendor_scorecard_verdict = "probation_present"
    elif any(row["band"] == "acceptable" for row in vendor_scorecard_entries):
        vendor_scorecard_verdict = "acceptable_present"
    elif vendor_scorecard_entries:
        vendor_scorecard_verdict = "preferred_vendors"
    else:
        vendor_scorecard_verdict = "no_vendors"
    return vendor_scorecard_verdict, {
        "as_of": day,
        "weights": {"quality": 50, "delivery": 30, "completion": 20},
        "vendors": len(vendor_scorecard_entries),
        "probation": [
            row["vendor"] for row in vendor_scorecard_entries if row["band"] == "probation"
        ],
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
                "vendor": row["vendor"],
                "open_orders": row_int(row, "open_orders"),
                "sent": row_int(row, "sent"),
                "outstanding": outstanding,
                "share_pct": v.percent_text(outstanding, total_outstanding),
                "payable_cents": row_int(row, "payable_cents"),
                "outstanding_value_cents": row_int(row, "outstanding_value_cents"),
                "overdue_orders": row_int(row, "overdue_orders"),
                "overdue_outstanding": row_int(row, "overdue_outstanding"),
                "oldest_due": row["oldest_due"],
                "next_due": row["next_due"],
            }
        )
    overdue_outstanding = sum(
        int(str(row["overdue_outstanding"])) for row in subcontract_exposure_entries
    )
    top = subcontract_exposure_entries[0] if subcontract_exposure_entries else None
    if not total_outstanding:
        subcontract_exposure_verdict = "no_exposure"
    elif overdue_outstanding:
        subcontract_exposure_verdict = "overdue_exposure"
    elif top is not None and Decimal(str(top["share_pct"])) >= 60:
        subcontract_exposure_verdict = "concentrated_exposure"
    else:
        subcontract_exposure_verdict = "spread_exposure"
    return subcontract_exposure_verdict, {
        "as_of": day,
        "vendors": len(subcontract_exposure_entries),
        "total_outstanding": total_outstanding,
        "overdue_outstanding": overdue_outstanding,
        "total_payable_cents": sum(
            int(str(row["payable_cents"])) for row in subcontract_exposure_entries
        ),
        "total_outstanding_value_cents": sum(
            int(str(row["outstanding_value_cents"])) for row in subcontract_exposure_entries
        ),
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
    period = validate_period(period)
    handling = v.require_range(
        v.parse_int(reject_handling_cents_per_piece, "reject_handling_cents_per_piece"),
        "reject_handling_cents_per_piece",
        0,
        100_000,
    )
    process_yield_rows = session.fetchall(
        "SELECT process, COUNT(*) AS orders, SUM(quantity) AS sent,"
        " SUM(received_qty) AS received, SUM(rejected_qty) AS rejected,"
        " SUM(quantity - received_qty - rejected_qty) AS outstanding,"
        " SUM(received_qty * rate_cents_per_piece) AS payable_cents"
        " FROM subcontract_orders WHERE status != 'cancelled'"
        " AND substr(sent_date, 1, 7) = ? GROUP BY process ORDER BY process",
        (period,),
    )
    process_yield_entries: list[Payload] = []
    for row in process_yield_rows:
        sent = row_int(row, "sent")
        received = row_int(row, "received")
        rejected = row_int(row, "rejected")
        accounted = received + rejected
        payable = row_int(row, "payable_cents")
        reject_rate = Decimal(rejected * 100) / accounted if accounted else Decimal(0)
        if accounted >= 50 and reject_rate >= 5:
            process_yield_state = "high_reject"
        elif accounted >= 50 and reject_rate >= 2:
            process_yield_state = "watch"
        elif accounted:
            process_yield_state = "yield_ok"
        else:
            process_yield_state = "no_receipts"
        process_yield_entries.append(
            {
                "process": row["process"],
                "orders": row_int(row, "orders"),
                "sent": sent,
                "received": received,
                "rejected": rejected,
                "outstanding": row_int(row, "outstanding"),
                "accounted_pct": v.percent_text(accounted, sent),
                "yield_pct": v.percent_text(received, sent),
                "reject_rate_pct": v.percent_text(rejected, accounted),
                "payable_cents": payable,
                "contracted_cents_per_accepted": (
                    str(v.quantize(Decimal(payable) / received)) if received else None
                ),
                "effective_cents_per_accepted": (
                    str(v.quantize(Decimal(payable + rejected * handling) / received))
                    if received
                    else None
                ),
                "state": process_yield_state,
            }
        )
    process_yield_entries.sort(
        key=lambda item: (-Decimal(str(item["reject_rate_pct"])), str(item["process"]))
    )
    if any(row["state"] == "high_reject" for row in process_yield_entries):
        process_yield_verdict = "high_reject_present"
    elif any(row["state"] == "watch" for row in process_yield_entries):
        process_yield_verdict = "watch_present"
    elif process_yield_entries:
        process_yield_verdict = "yield_ok"
    else:
        process_yield_verdict = "no_orders"
    return process_yield_verdict, {
        "period": period,
        "reject_handling_cents_per_piece": handling,
        "processes": len(process_yield_entries),
        "total_sent": sum(int(str(row["sent"])) for row in process_yield_entries),
        "total_received": sum(int(str(row["received"])) for row in process_yield_entries),
        "total_rejected": sum(int(str(row["rejected"])) for row in process_yield_entries),
        "total_payable_cents": sum(int(str(row["payable_cents"])) for row in process_yield_entries),
        "rows": process_yield_entries,
    }
