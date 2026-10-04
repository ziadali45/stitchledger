"""Trade finance: LC milestones, cost-actual variance, buyer scorecard.

An LC milestone amount is derived from the purchase-order value and its
basis-point share at creation; generic create cannot write the amount.
Milestone shares for one order can never exceed 100% in total, and the
final milestone absorbs rounding so scheduled amounts sum exactly to
the order value when shares total 100%.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple

from stitchledger import validate as v
from stitchledger.errors import bad_transition, fail, refuse
from stitchledger.records import create_record, fetch_record, resolve_ref
from stitchledger.render import BoardResult, Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int


def po_value_cents(po: dict[str, object]) -> int:
    return row_int(po, "quantity") * row_int(po, "unit_price_cents")


def _milestone_rows(session: Session, po_id: int) -> list[Payload]:
    return session.fetchall(
        "SELECT id, code, name, pct_bp, amount_cents, due_date, status FROM lc_milestones"
        " WHERE po_id = ? ORDER BY due_date, id",
        (po_id,),
    )


def create_lc_milestone(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Create one milestone with amount derived from PO value and share."""
    with session.transaction():
        po_id = resolve_ref(session, "purchase_orders", raw.get("po_id"), "po_id")
        create_lc_order = fetch_record(session, "purchase-order", po_id)
        pct_bp = v.bp_range(raw.get("pct_bp", 0), "pct_bp")
        existing = _milestone_rows(session, po_id)
        allocated_bp = sum(row_int(row, "pct_bp") for row in existing)
        if allocated_bp + pct_bp > 10000:
            refuse(
                "lc_over_allocated",
                f"milestone shares would total {allocated_bp + pct_bp} bp, over 10000",
                allocated_bp=allocated_bp,
            )
        create_lc_value = po_value_cents(create_lc_order)
        allocated_cents = sum(row_int(row, "amount_cents") for row in existing)
        if allocated_bp + pct_bp == 10000:
            # Final milestone absorbs rounding: schedule sums to order value.
            create_lc_amount = create_lc_value - allocated_cents
        else:
            create_lc_amount = int(
                (Decimal(create_lc_value) * Decimal(pct_bp) / Decimal(10000)).to_integral_value(
                    rounding=ROUND_HALF_UP
                )
            )
        record = create_record(
            session,
            entity("lc-milestone"),
            {**raw, "po_id": po_id, "pct_bp": pct_bp, "amount_cents": create_lc_amount},
            internal=True,
        )
        record["po_value_cents"] = create_lc_value
        record["allocated_bp"] = allocated_bp + pct_bp
        return record


def lc_schedule(session: Session, po_id: int, *, as_of: date) -> BoardResult:
    """Milestone schedule with due/overdue derivation as of a date."""
    lc_schedule_order = fetch_record(session, "purchase-order", po_id)
    lc_schedule_rows = _milestone_rows(session, po_id)
    lc_schedule_value = po_value_cents(lc_schedule_order)
    scheduled = sum(row_int(row, "amount_cents") for row in lc_schedule_rows)
    paid = sum(row_int(row, "amount_cents") for row in lc_schedule_rows if row["status"] == "paid")
    claimed = sum(
        row_int(row, "amount_cents") for row in lc_schedule_rows if row["status"] == "claimed"
    )
    overdue = [
        row
        for row in lc_schedule_rows
        if row["status"] in {"pending", "due", "overdue"}
        and v.parse_date(row["due_date"], "due_date") < as_of
    ]
    return ("overdue" if overdue else "scheduled" if lc_schedule_rows else "none"), {
        "po": lc_schedule_order["code"],
        "po_value_cents": lc_schedule_value,
        "scheduled_cents": scheduled,
        "unscheduled_cents": lc_schedule_value - scheduled,
        "allocated_bp": sum(row_int(row, "pct_bp") for row in lc_schedule_rows),
        "claimed_cents": claimed,
        "paid_cents": paid,
        "outstanding_cents": scheduled - paid,
        "overdue": [row["code"] for row in overdue],
        "rows": lc_schedule_rows,
    }


def move_lc_milestone(session: Session, key: object, *, to_status: str, actor: str) -> Payload:
    """Claim or pay a milestone through its guarded transitions."""
    allowed = {"claimed": {"due", "overdue"}, "paid": {"claimed"}}
    if to_status not in allowed:
        raise bad_transition(f"milestone cannot move to {to_status} here")
    with session.transaction():
        milestone = fetch_record(session, "lc-milestone", key)
        if milestone["status"] not in allowed[to_status]:
            raise bad_transition(
                f"lc-milestone is {milestone['status']}, cannot move to {to_status}"
            )
        session.transition(
            "lc_milestones",
            row_int(milestone, "id"),
            to_status,
            action=f"lc-milestone.{to_status}",
            expect_status=str(milestone["status"]),
        )
        return fetch_record(session, "lc-milestone", row_int(milestone, "id"))


def cost_variance(session: Session, po_id: int) -> BoardResult:
    """Actual cost by category versus target cost and order value."""
    cost_variance_order = fetch_record(session, "purchase-order", po_id)
    variance_style = fetch_record(session, "style", row_int(cost_variance_order, "style_id"))
    cost_variance_rows = session.fetchall(
        "SELECT category, SUM(amount_cents) AS total, COUNT(*) AS entries"
        " FROM cost_actuals WHERE po_id = ? GROUP BY category ORDER BY category",
        (po_id,),
    )
    actual = sum(row_int(row, "total") for row in cost_variance_rows)
    cost_variance_quantity = row_int(cost_variance_order, "quantity")
    target_per_garment = row_int(variance_style, "target_cost_cents")
    target_total = target_per_garment * cost_variance_quantity
    cost_variance_value = po_value_cents(cost_variance_order)
    per_garment = (
        Decimal(actual) / Decimal(cost_variance_quantity) if cost_variance_quantity else Decimal(0)
    )
    return ("over_target" if target_total and actual > target_total else "within_target"), {
        "po": cost_variance_order["code"],
        "quantity": cost_variance_quantity,
        "po_value_cents": cost_variance_value,
        "target_cost_cents_per_garment": target_per_garment,
        "target_total_cents": target_total,
        "actual_total_cents": actual,
        "actual_per_garment_cents": str(v.quantize(per_garment, "0.01")),
        "variance_cents": actual - target_total,
        "variance_pct": str(
            v.quantize(Decimal(actual - target_total) * 100 / Decimal(target_total), "0.01")
        )
        if target_total
        else "0",
        "margin_cents": cost_variance_value - actual,
        "margin_pct": str(
            v.quantize(
                Decimal(cost_variance_value - actual) * 100 / Decimal(cost_variance_value), "0.01"
            )
        )
        if cost_variance_value
        else "0",
        "rows": cost_variance_rows,
    }


def buyer_scorecard(session: Session, buyer_id: int, *, as_of: date) -> BoardResult:
    """Orders, shipment punctuality, payment behaviour and findings."""
    scorecard_buyer = fetch_record(session, "buyer", buyer_id)
    buyer_scorecard_orders = session.fetchall(
        "SELECT id, code, quantity, unit_price_cents, ship_date, status FROM purchase_orders"
        " WHERE buyer_id = ? ORDER BY ship_date",
        (buyer_id,),
    )
    order_value = sum(po_value_cents(order) for order in buyer_scorecard_orders)
    open_orders = [
        o for o in buyer_scorecard_orders if o["status"] in {"confirmed", "in_production"}
    ]
    late_open = [o for o in open_orders if v.parse_date(o["ship_date"], "ship_date") < as_of]
    buyer_scorecard_invoices = session.fetchall(
        "SELECT amount_cents, paid_cents, due_date, status FROM invoices WHERE buyer_id = ?",
        (buyer_id,),
    )
    invoiced = sum(
        row_int(row, "amount_cents") for row in buyer_scorecard_invoices if row["status"] != "void"
    )
    paid = sum(
        row_int(row, "paid_cents") for row in buyer_scorecard_invoices if row["status"] != "void"
    )
    overdue_invoices = [
        row
        for row in buyer_scorecard_invoices
        if row["status"] in {"issued", "part_paid", "overdue"}
        and v.parse_date(row["due_date"], "due_date") < as_of
        and row_int(row, "paid_cents") < row_int(row, "amount_cents")
    ]
    findings = session.fetchall(
        "SELECT severity, status FROM audit_findings WHERE buyer_id = ?", (buyer_id,)
    )
    open_findings = [f for f in findings if f["status"] != "closed"]
    critical_open = [f for f in open_findings if f["severity"] == "critical"]
    return ("attention" if late_open or overdue_invoices or critical_open else "healthy"), {
        "buyer": scorecard_buyer["code"],
        "status": scorecard_buyer["status"],
        "orders": len(buyer_scorecard_orders),
        "open_orders": len(open_orders),
        "late_open_orders": [o["code"] for o in late_open],
        "order_value_cents": order_value,
        "invoiced_cents": invoiced,
        "paid_cents": paid,
        "outstanding_cents": invoiced - paid,
        "overdue_invoices": len(overdue_invoices),
        "open_findings": len(open_findings),
        "critical_open_findings": len(critical_open),
    }


class _LandedRoute(NamedTuple):
    code: str
    mode: str
    currency: str
    goods_cents: int
    freight_cents: int
    insurance_cents: int
    cif_cents: int
    duty_bp: int
    duty_cents: int
    transit_days: int
    late_days: int
    expected_penalty_cents: int
    landed_cents: int


def _route_cents(
    raw: Mapping[str, object], field: str, label: str, *, positive: bool = False
) -> int:
    # Shipment values dwarf the generic 10m-cent helper cap, so state the
    # bound here; parse_int still refuses bools and non-integers typed.
    return v.require_range(
        v.parse_int(raw.get(field), f"{label}.{field}"),
        f"{label}.{field}",
        1 if positive else 0,
        10**12,
    )


def _parse_route(raw: object, index: int, deadline_days: int) -> _LandedRoute:
    if not isinstance(raw, Mapping):
        fail("bad_route", f"routes[{index}] must be a mapping of route terms", index=index)
    label = f"routes[{index}]"
    code = v.require_code(raw.get("code"), f"{label}.code")
    currency = v.require_text(raw.get("currency"), f"{label}.currency", max_len=3)
    if len(currency) != 3 or not all("A" <= char <= "Z" for char in currency):
        fail(
            "bad_currency",
            f"{label}.currency {currency!r} must be a 3-letter code",
            field=f"{label}.currency",
        )
    goods = _route_cents(raw, "goods_cents", label, positive=True)
    freight = _route_cents(raw, "freight_cents", label)
    insurance = _route_cents(raw, "insurance_cents", label)
    # Duty may exceed 100% on punitive tariffs, so bp_range's cap is too low.
    duty_bp = v.require_range(
        v.parse_int(raw.get("duty_bp"), f"{label}.duty_bp"), f"{label}.duty_bp", 0, 20_000
    )
    transit = v.positive_int(raw.get("transit_days"), f"{label}.transit_days", high=3_650)
    late_prob_bp = v.bp_range(raw.get("late_probability_bp", 0), f"{label}.late_probability_bp")
    penalty_per_day = (
        _route_cents(raw, "late_penalty_cents_per_day", label)
        if "late_penalty_cents_per_day" in raw
        else 0
    )
    # Duty is charged on CIF (goods + freight + insurance), so a freight
    # rise also raises duty; that coupling drives the sensitivity below.
    cif = goods + freight + insurance
    duty = int(v.quantize(Decimal(cif) * duty_bp / 10_000, "1"))
    late_days = max(0, transit - deadline_days)
    # Penalty risk is an expected value, not the worst case: probability
    # times the per-day penalty over the days past the deadline. Each
    # component rounds half-up to an exact cent before summing, so the
    # landed total is reproducible from the stated components.
    penalty = int(v.quantize(Decimal(late_prob_bp) / 10_000 * late_days * penalty_per_day, "1"))
    return _LandedRoute(
        code,
        v.require_text(raw.get("mode"), f"{label}.mode", max_len=64),
        currency,
        goods,
        freight,
        insurance,
        cif,
        duty_bp,
        duty,
        transit,
        late_days,
        penalty,
        cif + duty + penalty,
    )


def _route_row(route: _LandedRoute) -> dict[str, object]:
    duty_factor = 1 + Decimal(route.duty_bp) / 10_000
    return {
        "code": route.code,
        "mode": route.mode,
        "currency": route.currency,
        "goods_cents": route.goods_cents,
        "freight_cents": route.freight_cents,
        "insurance_cents": route.insurance_cents,
        "cif_cents": route.cif_cents,
        "duty_bp": route.duty_bp,
        "duty_cents": route.duty_cents,
        "transit_days": route.transit_days,
        "late_days": route.late_days,
        "expected_penalty_cents": route.expected_penalty_cents,
        "landed_cents": route.landed_cents,
        # Sensitivity deltas: +100bp duty costs 1% of CIF; +10% freight
        # costs the freight rise grossed up by duty on the higher CIF.
        "duty_plus_100bp_delta_cents": str(v.quantize(Decimal(route.cif_cents) / 100)),
        "freight_plus_10pct_delta_cents": str(
            v.quantize(Decimal(route.freight_cents) / 10 * duty_factor)
        ),
    }


def _break_even(ranked: list[_LandedRoute], fastest: _LandedRoute) -> dict[str, object]:
    cheapest = ranked[0]
    result: dict[str, object] = {
        "duty_bp_headroom_vs_runner_up": None,
        "freight_cents_headroom_vs_runner_up": None,
        "freight_headroom_pct": None,
        "uniform_duty_delta_bp_vs_fastest": None,
    }
    if len(ranked) > 1:
        gap = Decimal(ranked[1].landed_cents - cheapest.landed_cents)
        # Route-specific duty rise on the cheapest route alone: each bp
        # costs CIF/10000, so headroom is the gap scaled by that rate.
        result["duty_bp_headroom_vs_runner_up"] = str(v.quantize(gap * 10_000 / cheapest.cif_cents))
        # Freight headroom divides by (1 + duty rate): extra freight is
        # itself dutiable, so a cent of freight costs more than a cent.
        headroom = gap / (1 + Decimal(cheapest.duty_bp) / 10_000)
        result["freight_cents_headroom_vs_runner_up"] = str(v.quantize(headroom))
        if cheapest.freight_cents:
            result["freight_headroom_pct"] = str(
                v.quantize(headroom * 100 / cheapest.freight_cents)
            )
    if fastest.code != cheapest.code and cheapest.cif_cents > fastest.cif_cents:
        # A uniform duty rise only closes the gap when the cheapest route
        # has the larger CIF; otherwise it widens the gap and no positive
        # break-even exists, stated as None rather than a negative bp.
        gap = Decimal(fastest.landed_cents - cheapest.landed_cents)
        result["uniform_duty_delta_bp_vs_fastest"] = str(
            v.quantize(gap * 10_000 / (cheapest.cif_cents - fastest.cif_cents))
        )
    return result


def landed_cost_comparison(
    routes: Sequence[Mapping[str, object]], *, deadline_days: int
) -> dict[str, object]:
    """Rank routes/modes by total landed cost, per currency, no writes.

    Landed cost is CIF (goods + freight + insurance) plus duty at
    ``duty_bp`` on CIF plus expected late-arrival penalty. Routes in
    different currencies are grouped and ranked separately: cents are
    never summed or compared across currencies, since no FX rate is
    stated. Each group names its cheapest and fastest route, the saving
    and extra transit days of cheapest versus fastest, and break-even
    duty/freight headroom before the cheapest route loses its lead.
    """
    if isinstance(routes, (str, bytes)) or not routes:
        refuse("no_routes", "at least one route is required to compare landed cost")
    deadline = v.positive_int(deadline_days, "deadline_days", high=3_650)
    parsed = [_parse_route(raw, index, deadline) for index, raw in enumerate(routes)]
    codes = [route.code for route in parsed]
    if len(set(codes)) != len(codes):
        refuse("duplicate_route", "route codes must be unique", codes=codes)
    groups: dict[str, list[_LandedRoute]] = {}
    for route in parsed:
        groups.setdefault(route.currency, []).append(route)
    currencies: dict[str, object] = {}
    for currency in sorted(groups):
        ranked = sorted(groups[currency], key=lambda r: (r.landed_cents, r.transit_days, r.code))
        fastest = min(ranked, key=lambda r: (r.transit_days, r.landed_cents, r.code))
        cheapest = ranked[0]
        currencies[currency] = {
            "cheapest": cheapest.code,
            "fastest": fastest.code,
            "cheapest_is_fastest": cheapest.code == fastest.code,
            "saving_vs_fastest_cents": fastest.landed_cents - cheapest.landed_cents,
            "extra_days_vs_fastest": cheapest.transit_days - fastest.transit_days,
            "routes": [_route_row(route) for route in ranked],
            "break_even": _break_even(ranked, fastest),
        }
    return {"deadline_days": deadline, "route_count": len(parsed), "currencies": currencies}


def landed_cost_board(session: Session, *, routes: str, deadline_days: int) -> BoardResult:
    """Landed-cost comparison board over stated route terms.

    Routes state as ``code:mode:currency:goods:freight:insurance:
    duty_bp:transit_days:late_probability_bp:penalty_cents_per_day``
    separated by semicolons, money in exact cents. The board is a
    pure comparison: it reads no rows and writes nothing, so the
    session only anchors it in the command surface.
    """
    parsed: list[dict[str, object]] = []
    for chunk in routes.split(";"):
        parts = [part.strip() for part in chunk.split(":")]
        if len(parts) != 10:
            fail(
                "bad_route",
                "each route states code:mode:currency:goods:freight:"
                "insurance:duty_bp:transit:late_probability_bp:penalty",
                route=chunk,
            )
        keys = (
            "code",
            "mode",
            "currency",
            "goods_cents",
            "freight_cents",
            "insurance_cents",
            "duty_bp",
            "transit_days",
            "late_probability_bp",
            "late_penalty_cents_per_day",
        )
        parsed.append(dict(zip(keys, parts, strict=True)))
    result = landed_cost_comparison(parsed, deadline_days=deadline_days)
    groups = result["currencies"]
    assert isinstance(groups, dict)
    rows = [
        {"currency": currency, **row}
        for currency, group in groups.items()
        if isinstance(group, dict)
        for row in group["routes"]
        if isinstance(row, dict)
    ]
    verdict = (
        "cheapest_is_fastest"
        if all(group["cheapest_is_fastest"] for group in groups.values() if isinstance(group, dict))
        else "trade_off"
    )
    return verdict, {**result, "rows": rows}
