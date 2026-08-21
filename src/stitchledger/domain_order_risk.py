"""Composite order-risk simulation riding the order-risk leaf.

The base board scores time, production and packing pressure. With
``--risk`` the same leaf also re-scores every open order on three
stated components -- late (45), payment (30) and quality (25) --
first as the ledgers stand at ``as_of`` and then under a stated
shock: ``delay_days`` pass with no production, packing, payment or
milestone progress, and the observed defect rate rises by
``defect_rate_shock_bp``. Baseline and simulation share one scoring
definition, so their delta is exactly the shock and nothing else.
Nothing is written; the base rows and verdict are unchanged.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_risk_boards import order_risk_scoreboard
from stitchledger.errors import fail
from stitchledger.render import Payload
from stitchledger.store import Session, row_int

# Stated component weights, summing to the 100-point composite.
LATE_WEIGHT = Decimal(45)
PAYMENT_WEIGHT = Decimal(30)
QUALITY_WEIGHT = Decimal(25)
# Late splits into ship pressure, unproduced share and TNA slippage.
_PRESSURE_POINTS = Decimal(20)
_UNPRODUCED_POINTS = Decimal(15)
_TNA_POINTS = Decimal(10)
_PRESSURE_WINDOW_DAYS = 30
_TNA_CAP = 5
# Payment splits into the buyer's overdue share of billed value and
# this order's overdue letter-of-credit share.
_OVERDUE_POINTS = Decimal(20)
_LC_POINTS = Decimal(10)
# Quality splits into the production defect rate (full points at a
# 10% rate, capped there) and the rejected share of closed lots.
_DEFECT_POINTS = Decimal(15)
_REJECT_POINTS = Decimal(10)
_DEFECT_RATE_CAP = Decimal("0.10")

_ZERO = Decimal(0)


def _share(part: int, whole: int) -> Decimal:
    """Exact part/whole, zero when there is no whole to share."""
    return Decimal(part) / Decimal(whole) if whole > 0 else _ZERO


def _late(days_to_ship: int, produced: int, quantity: int, tna_overdue: int) -> Decimal:
    """Late points: pressure inside thirty days, work not yet made."""
    if days_to_ship <= 0:
        pressure = Decimal(1)
    else:
        pressure = max(
            _ZERO,
            Decimal(_PRESSURE_WINDOW_DAYS - days_to_ship) / _PRESSURE_WINDOW_DAYS,
        )
    unproduced = _share(max(quantity - produced, 0), quantity)
    tna = Decimal(min(tna_overdue, _TNA_CAP)) / _TNA_CAP
    return v.quantize(
        _PRESSURE_POINTS * pressure + _UNPRODUCED_POINTS * unproduced + _TNA_POINTS * tna
    )


def _payment(overdue_cents: int, billed_cents: int, lc_overdue_bp: int) -> Decimal:
    """Payment points from the buyer ledger and this order's LC terms.

    Overdue is the unpaid remainder of past-due non-void invoices
    over everything billed to the buyer, so a buyer who has never
    been billed scores zero here and is flagged as no evidence by
    the caller rather than read as proven prompt.
    """
    lc_share = Decimal(min(lc_overdue_bp, 10_000)) / 10_000
    return v.quantize(
        _OVERDUE_POINTS * _share(overdue_cents, billed_cents) + _LC_POINTS * lc_share
    )


def _quality(
    defects: int,
    produced: int,
    rejected: int,
    closed: int,
    shock_bp: int,
) -> Decimal:
    """Quality points: defect rate against its cap, rejected lots."""
    rate = _share(defects, produced) + Decimal(shock_bp) / 10_000
    capped = min(rate, _DEFECT_RATE_CAP) / _DEFECT_RATE_CAP
    return v.quantize(_DEFECT_POINTS * capped + _REJECT_POINTS * _share(rejected, closed))


def _band(composite: Decimal) -> str:
    """Composite bands, aligned with the base board's thresholds."""
    if composite >= 70:
        return "critical"
    if composite >= 45:
        return "watch"
    return "steady"


def _driver(late: Decimal, payment: Decimal, quality: Decimal) -> str:
    """Worst component by share of its own weight, late winning ties.

    Normalising by weight stops the 45-point late component from
    naming itself driver merely for being the largest allowance.
    """
    shares = (
        ("late", late / LATE_WEIGHT),
        ("payment", payment / PAYMENT_WEIGHT),
        ("quality", quality / QUALITY_WEIGHT),
    )
    name, share = max(shares, key=lambda item: item[1])
    return name if share > 0 else "none"


def _score(
    row: dict[str, object],
    *,
    days_to_ship: int,
    tna_overdue: int,
    overdue_cents: int,
    lc_overdue_bp: int,
    shock_bp: int,
) -> dict[str, Decimal]:
    """One order's components and composite at one horizon.

    Components quantize to cents of a point first and the composite
    is their exact sum, so the stated parts always reconcile to the
    stated total.
    """
    late = _late(days_to_ship, row_int(row, "produced"), row_int(row, "quantity"), tna_overdue)
    payment = _payment(overdue_cents, row_int(row, "billed_cents"), lc_overdue_bp)
    quality = _quality(
        row_int(row, "production_defects"),
        row_int(row, "produced"),
        row_int(row, "rejected_inspections"),
        row_int(row, "closed_inspections"),
        shock_bp,
    )
    return {
        "late": late,
        "payment": payment,
        "quality": quality,
        "composite": late + payment + quality,
    }


def _order_rows(session: Session, as_of: date, horizon: date) -> list[dict[str, object]]:
    """Open orders with every aggregate both horizons need, one query.

    Buyer payment history is the whole non-void invoice ledger for
    that buyer (an open order is rarely invoiced itself, but its
    buyer has a record); LC, TNA and invoice overdue states are
    taken at ``as_of`` and again at the simulated ``horizon``.
    """
    return session.fetchall(
        "SELECT po.code AS po, b.code AS buyer, b.currency, po.quantity,"
        " po.unit_price_cents, po.ship_date,"
        " COALESCE((SELECT SUM(produced) FROM production_entries pe"
        "   WHERE pe.po_id = po.id), 0) AS produced,"
        " COALESCE((SELECT SUM(defects) FROM production_entries pe"
        "   WHERE pe.po_id = po.id), 0) AS production_defects,"
        " (SELECT COUNT(*) FROM tna_tasks t WHERE t.po_id = po.id"
        "   AND t.status IN ('pending', 'blocked') AND t.planned_date < ?)"
        "   AS tna_overdue,"
        " (SELECT COUNT(*) FROM tna_tasks t WHERE t.po_id = po.id"
        "   AND t.status IN ('pending', 'blocked') AND t.planned_date < ?)"
        "   AS tna_overdue_horizon,"
        " COALESCE((SELECT SUM(i.amount_cents) FROM invoices i"
        "   WHERE i.buyer_id = b.id AND i.status <> 'void'), 0) AS billed_cents,"
        " COALESCE((SELECT SUM(i.amount_cents - i.paid_cents) FROM invoices i"
        "   WHERE i.buyer_id = b.id AND i.status <> 'void'"
        "   AND i.due_date < ? AND i.paid_cents < i.amount_cents), 0)"
        "   AS overdue_cents,"
        " COALESCE((SELECT SUM(i.amount_cents - i.paid_cents) FROM invoices i"
        "   WHERE i.buyer_id = b.id AND i.status <> 'void'"
        "   AND i.due_date < ? AND i.paid_cents < i.amount_cents), 0)"
        "   AS overdue_cents_horizon,"
        " COALESCE((SELECT SUM(m.pct_bp) FROM lc_milestones m"
        "   WHERE m.po_id = po.id AND m.status = 'pending'"
        "   AND m.due_date < ?), 0) AS lc_overdue_bp,"
        " COALESCE((SELECT SUM(m.pct_bp) FROM lc_milestones m"
        "   WHERE m.po_id = po.id AND m.status = 'pending'"
        "   AND m.due_date < ?), 0) AS lc_overdue_bp_horizon,"
        " COALESCE((SELECT SUM(m.pct_bp) FROM lc_milestones m"
        "   WHERE m.po_id = po.id), 0) AS lc_total_bp,"
        " (SELECT COUNT(*) FROM inspections ins WHERE ins.po_id = po.id"
        "   AND ins.result IN ('accept', 'reject')) AS closed_inspections,"
        " (SELECT COUNT(*) FROM inspections ins WHERE ins.po_id = po.id"
        "   AND ins.result = 'reject') AS rejected_inspections"
        " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code",
        (
            as_of.isoformat(),
            horizon.isoformat(),
            as_of.isoformat(),
            horizon.isoformat(),
            as_of.isoformat(),
            horizon.isoformat(),
        ),
    )


def _simulation(
    session: Session,
    as_of: date,
    delay_days: int,
    defect_rate_shock_bp: int,
) -> Payload:
    """Baseline beside shocked composite per open order, worst first."""
    horizon = as_of + timedelta(days=delay_days)
    entries: list[Payload] = []
    composites: list[Decimal] = []
    at_risk_by_currency: dict[str, int] = {}
    for row in _order_rows(session, as_of, horizon):
        ship_date = date.fromisoformat(str(row["ship_date"]))
        days_to_ship = (ship_date - as_of).days
        baseline = _score(
            row,
            days_to_ship=days_to_ship,
            tna_overdue=row_int(row, "tna_overdue"),
            overdue_cents=row_int(row, "overdue_cents"),
            lc_overdue_bp=row_int(row, "lc_overdue_bp"),
            shock_bp=0,
        )
        simulated = _score(
            row,
            days_to_ship=days_to_ship - delay_days,
            tna_overdue=row_int(row, "tna_overdue_horizon"),
            overdue_cents=row_int(row, "overdue_cents_horizon"),
            lc_overdue_bp=row_int(row, "lc_overdue_bp_horizon"),
            shock_bp=defect_rate_shock_bp,
        )
        order_value = row_int(row, "quantity") * row_int(row, "unit_price_cents")
        at_risk = int(
            v.quantize(Decimal(order_value) * simulated["composite"] / 100, "1")
        )
        composites.append(simulated["composite"])
        currency = str(row["currency"])
        at_risk_by_currency[currency] = at_risk_by_currency.get(currency, 0) + at_risk
        entries.append(
            {
                "po": row["po"],
                "buyer": row["buyer"],
                "currency": row["currency"],
                "ship_date": row["ship_date"],
                "days_to_ship": days_to_ship,
                "baseline": {name: str(value) for name, value in baseline.items()},
                "baseline_band": _band(baseline["composite"]),
                "simulated": {name: str(value) for name, value in simulated.items()},
                "simulated_band": _band(simulated["composite"]),
                "delta": str(v.quantize(simulated["composite"] - baseline["composite"])),
                "driver": _driver(
                    simulated["late"], simulated["payment"], simulated["quality"]
                ),
                "payment_evidence": bool(
                    row_int(row, "billed_cents") or row_int(row, "lc_total_bp")
                ),
                "quality_evidence": bool(
                    row_int(row, "produced") or row_int(row, "closed_inspections")
                ),
                "order_value_cents": order_value,
                "at_risk_cents": at_risk,
            }
        )
    entries = [
        entry
        for _composite, entry in sorted(
            zip(composites, entries, strict=True),
            key=lambda pair: (-pair[0], str(pair[1]["po"])),
        )
    ]
    bands = [str(entry["simulated_band"]) for entry in entries]
    return {
        "simulation": True,
        "as_of": as_of.isoformat(),
        "horizon": horizon.isoformat(),
        "delay_days": delay_days,
        "defect_rate_shock_bp": defect_rate_shock_bp,
        "weights": {
            "late": str(LATE_WEIGHT),
            "payment": str(PAYMENT_WEIGHT),
            "quality": str(QUALITY_WEIGHT),
        },
        "rows": entries,
        "open_orders": len(entries),
        "critical": bands.count("critical"),
        "watch": bands.count("watch"),
        "steady": bands.count("steady"),
        "mean_simulated_composite": str(
            v.quantize(sum(composites, _ZERO) / len(composites)) if composites else "0.00"
        ),
        "at_risk_cents_by_currency": dict(sorted(at_risk_by_currency.items())),
        "verdict": (
            "composite_critical_present"
            if "critical" in bands
            else "composite_watch_present"
            if "watch" in bands
            else "composite_steady"
            if entries
            else "no_open_orders"
        ),
    }


def order_risk_board(
    session: Session,
    *,
    as_of: date,
    risk: bool = False,
    delay_days: int = 0,
    defect_rate_shock_bp: int = 0,
) -> Payload:
    """Open orders scored by time, production, packing and TNA slippage.

    ``--risk`` adds the composite late/payment/quality simulation of
    this module under the stated delay and defect-rate shock; its
    terms are stated arguments, never silently ignored without the
    switch. The base rows, verdict and exit answer are unchanged,
    and nothing is written.
    """
    if not isinstance(risk, bool):
        fail("bad_boolean", "risk must be a switch", field="risk")
    delay = v.nonnegative_int(delay_days, "delay_days", high=180)
    shock = v.nonnegative_int(defect_rate_shock_bp, "defect_rate_shock_bp", high=10_000)
    if not risk and (delay or shock):
        fail(
            "risk_terms_without_risk",
            "delay and defect-rate shock terms apply only with --risk",
        )
    payload = order_risk_scoreboard(session, as_of=as_of)
    if risk:
        payload["risk_simulation"] = _simulation(session, as_of, delay, shock)
    return payload
