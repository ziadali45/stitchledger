"""Margin forecast by buyer and ship month, under FX scenarios.

This is the ``--forecast-months`` mode of the existing
``buyer profitability`` leaf, not a new command.  Without it the leaf
answers exactly as before (delegated, unchanged); with it the leaf
projects the buyer's open order book month by month so a quotation
season can be judged before the fabric is bought, under each stated
exchange rate rather than the one rate that happens to flatter it.

Semantics, stated once so every figure reconciles:

* Open orders are ``confirmed``/``in_production``; shipped, closed
  and cancelled orders are excluded and counted, never dropped
  silently.  An order belongs to its ship month.  The horizon is
  ``forecast_months`` consecutive months from ``forecast_from``
  (``YYYY-MM``; default the earliest open ship month), zero-filled,
  and open orders outside it are counted with their revenue.
* Revenue (quantity x unit price) and open penalty accruals are
  buyer-currency cents.  Costs are factory USD cents: per order the
  forecast cost is the greater of cost actuals to date and quantity
  x the style target cost, because early actuals are partial and a
  forecast that trusts them understates.  The split is reported as
  actual versus estimated remainder; an order with neither actuals
  nor a target cost is uncosted, and then no margin is stated for
  its month or the horizon -- an incomplete cost base must not
  present as a margin.
* A scenario rate is buyer-currency units per USD, as ``--fx-rate``
  already means on this leaf.  ``--fx-scenarios base=0.92,weak=0.85``
  states several; without it ``--fx-rate`` is the single ``base``
  scenario, a USD buyer defaults to 1, and a non-USD buyer with no
  rate answers ``mixed_currency`` with revenue and USD costs side by
  side rather than subtracting unlike units.  Stating both
  ``--fx-rate`` and ``--fx-scenarios`` refuses: which one governed
  would be ambiguous.
* Conversion rounds half-up once per month leg, in exact cents of
  the buyer's currency; scenario totals are the sum of the monthly
  legs, so the table foots exactly.  Cumulative margin runs across
  the horizon per scenario.  The break-even rate is the rate at
  which margin reaches zero, with headroom against the first
  scenario in basis points.

Nothing here writes: the mode reads orders, actuals, penalties and
style targets and answers.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

from stitchledger import validate as v
from stitchledger.domain_margin import HEALTHY_MARGIN_BP
from stitchledger.domain_margin import buyer_profitability as _profitability
from stitchledger.errors import out_of_range
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult
from stitchledger.store import Session

_MAX_MONTHS = 24
_MAX_SCENARIOS = 6
_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_SCENARIO_RE = re.compile(r"^[a-z][a-z0-9_-]{0,23}$")


def _month_index(text: str, field: str) -> int:
    """``YYYY-MM`` as a linear month index, refusing anything else."""
    match = _MONTH_RE.match(text.strip())
    if match is None or not 1900 <= int(match.group(1)) <= 2200:
        raise out_of_range(f"{field} must be YYYY-MM, got {text!r}", field=field)
    return int(match.group(1)) * 12 + int(match.group(2)) - 1


def _month_text(index: int) -> str:
    year, month = divmod(index, 12)
    return f"{year:04d}-{month + 1:02d}"


def _scenarios(fx_rate: str, fx_scenarios: str, currency: str) -> list[tuple[str, Decimal]]:
    """Stated scenarios in stated order; empty means no rate was stated."""
    if fx_scenarios.strip():
        if fx_rate.strip():
            raise out_of_range(
                "state --fx-rate or --fx-scenarios, not both", field="fx_scenarios"
            )
        parts = [part.strip() for part in fx_scenarios.split(",")]
        if len(parts) > _MAX_SCENARIOS or not all(parts):
            raise out_of_range(
                f"fx_scenarios states 1..{_MAX_SCENARIOS} name=rate pairs",
                field="fx_scenarios",
            )
        scenarios: list[tuple[str, Decimal]] = []
        for part in parts:
            name, sep, rate = part.partition("=")
            name = name.strip()
            if not sep or not _SCENARIO_RE.match(name):
                raise out_of_range(
                    f"fx_scenarios entry {part!r} must be name=rate with a "
                    "lowercase name", field="fx_scenarios",
                )
            if name in {seen for seen, _ in scenarios}:
                raise out_of_range(
                    f"fx_scenarios repeats scenario {name!r}", field="fx_scenarios"
                )
            scenarios.append(
                (name, v.decimal_range(rate.strip(), "fx_scenarios", "0", "1000000"))
            )
        return scenarios
    if fx_rate.strip():
        return [("base", v.decimal_range(fx_rate, "fx_rate", "0", "1000000"))]
    return [("base", Decimal(1))] if currency == "USD" else []


def _open_orders(session: Session, buyer_id: int) -> list[dict[str, object]]:
    """Open orders with actual, target and penalty legs in one statement."""
    rows = session.fetchall(
        "SELECT p.code, p.quantity, p.unit_price_cents, p.ship_date, p.status,"
        " s.target_cost_cents,"
        " COALESCE((SELECT SUM(ca.amount_cents) FROM cost_actuals ca"
        "   WHERE ca.po_id = p.id), 0) AS actual_usd_cents,"
        " COALESCE((SELECT SUM(pa.amount_cents) FROM penalty_accruals pa"
        "   WHERE pa.po_id = p.id AND pa.status IN ('accrued', 'invoiced')), 0)"
        "   AS penalty_open_cents"
        " FROM purchase_orders p JOIN styles s ON s.id = p.style_id"
        " WHERE p.buyer_id = ? ORDER BY p.ship_date, p.code",
        (buyer_id,),
    )
    return [dict(row) for row in rows]


def _blank_month(index: int) -> dict[str, object]:
    return {
        "month": _month_text(index),
        "orders": 0,
        "quantity": 0,
        "order_codes": [],
        "revenue_cents": 0,
        "penalty_open_cents": 0,
        "actual_usd_cents": 0,
        "estimated_usd_cents": 0,
        "cost_usd_cents": 0,
        "orders_actual": 0,
        "orders_estimated": 0,
        "uncosted_orders": 0,
        "uncosted_revenue_cents": 0,
    }


def _num(row: dict[str, object], key: str) -> int:
    return int(row[key])  # type: ignore[arg-type]


def _add_order(month: dict[str, object], order: dict[str, object]) -> None:
    quantity = _num(order, "quantity")
    revenue = quantity * _num(order, "unit_price_cents")
    actual = _num(order, "actual_usd_cents")
    target = quantity * _num(order, "target_cost_cents")
    forecast_cost = max(actual, target)
    actual_leg = min(actual, forecast_cost)
    month["orders"] = _num(month, "orders") + 1
    month["quantity"] = _num(month, "quantity") + quantity
    month["order_codes"].append(str(order["code"]))  # type: ignore[attr-defined]
    month["revenue_cents"] = _num(month, "revenue_cents") + revenue
    month["penalty_open_cents"] = (
        _num(month, "penalty_open_cents") + _num(order, "penalty_open_cents")
    )
    month["actual_usd_cents"] = _num(month, "actual_usd_cents") + actual_leg
    month["estimated_usd_cents"] = (
        _num(month, "estimated_usd_cents") + forecast_cost - actual_leg
    )
    month["cost_usd_cents"] = _num(month, "cost_usd_cents") + forecast_cost
    if forecast_cost == 0:
        month["uncosted_orders"] = _num(month, "uncosted_orders") + 1
        month["uncosted_revenue_cents"] = _num(month, "uncosted_revenue_cents") + revenue
    elif actual >= target:
        month["orders_actual"] = _num(month, "orders_actual") + 1
    else:
        month["orders_estimated"] = _num(month, "orders_estimated") + 1


def _converted(cost_usd_cents: int, rate: Decimal) -> int:
    """USD cents in buyer-currency cents, half-up once on the leg."""
    return int((Decimal(cost_usd_cents) * rate).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    ))


def _break_even(revenue: int, penalty: int, cost_usd: int) -> Decimal | None:
    if cost_usd <= 0 or revenue - penalty <= 0:
        return None
    return Decimal(revenue - penalty) / Decimal(cost_usd)


def _scenario_leg(
    revenue: int, penalty: int, cost_usd: int, uncosted: int,
    name: str, rate: Decimal, cumulative: int | None,
) -> dict[str, object]:
    """One scenario over one month (or the horizon, summed legs aside)."""
    cost = _converted(cost_usd, rate)
    margin = None if uncosted else revenue - cost - penalty
    running = None if margin is None or cumulative is None else cumulative + margin
    break_even = _break_even(revenue, penalty, cost_usd)
    return {
        "scenario": name,
        "fx_rate": str(rate),
        "cost_cents": cost,
        "cost_amount": v.format_money(cost),
        "margin_cents": margin,
        "margin_amount": None if margin is None else v.format_money(margin),
        "margin_pct": None if margin is None else v.percent_text(margin, revenue),
        "cumulative_margin_cents": running,
        "break_even_fx_rate": (
            None if break_even is None else str(v.quantize(break_even, "0.000001"))
        ),
        "fx_headroom_bp": (
            None if break_even is None
            else str(v.quantize((break_even / rate - 1) * 10_000))
        ),
    }


def _forecast(
    session: Session, buyer_id: int, months: int, forecast_from: str,
    fx_rate: str, fx_scenarios: str,
) -> BoardResult:
    buyer = fetch_record(session, "buyer", buyer_id)
    currency = str(buyer["currency"])
    scenarios = _scenarios(fx_rate, fx_scenarios, currency)
    orders = _open_orders(session, buyer_id)
    open_orders = [o for o in orders if o["status"] in ("confirmed", "in_production")]
    excluded = [o for o in orders if o["status"] not in ("confirmed", "in_production")]
    if forecast_from.strip():
        start = _month_index(forecast_from, "forecast_from")
    elif open_orders:
        start = min(_month_index(str(o["ship_date"])[:7], "ship_date") for o in open_orders)
    else:
        start = None
    horizon = (
        [_blank_month(start + offset) for offset in range(months)]
        if start is not None else []
    )
    outside = {"orders": 0, "revenue_cents": 0, "before": 0, "after": 0}
    for order in open_orders:
        index = _month_index(str(order["ship_date"])[:7], "ship_date")
        if start is not None and start <= index < start + months:
            _add_order(horizon[index - start], order)
        else:
            outside["orders"] += 1
            outside["revenue_cents"] += (
                _num(order, "quantity") * _num(order, "unit_price_cents")
            )
            outside["before" if start is not None and index < start else "after"] += 1

    # Scenario legs per month, cumulative in horizon order.
    running: dict[str, int | None] = {name: 0 for name, _ in scenarios}
    for month in horizon:
        legs = []
        for name, rate in scenarios:
            leg = _scenario_leg(
                _num(month, "revenue_cents"), _num(month, "penalty_open_cents"),
                _num(month, "cost_usd_cents"), _num(month, "uncosted_orders"),
                name, rate, running[name],
            )
            running[name] = leg["cumulative_margin_cents"]  # type: ignore[assignment]
            legs.append(leg)
        month["scenarios"] = legs
        month["revenue_amount"] = v.format_money(_num(month, "revenue_cents"))

    totals = {
        key: sum(_num(month, key) for month in horizon)
        for key in ("orders", "quantity", "revenue_cents", "penalty_open_cents",
                    "actual_usd_cents", "estimated_usd_cents", "cost_usd_cents",
                    "orders_actual", "orders_estimated", "uncosted_orders",
                    "uncosted_revenue_cents")
    }
    scenario_totals = []
    for position, (name, rate) in enumerate(scenarios):
        legs = [month["scenarios"][position] for month in horizon]  # type: ignore[index]
        cost = sum(int(leg["cost_cents"]) for leg in legs)
        margin = (None if totals["uncosted_orders"]
                  else totals["revenue_cents"] - cost - totals["penalty_open_cents"])
        break_even = _break_even(
            totals["revenue_cents"], totals["penalty_open_cents"], totals["cost_usd_cents"]
        )
        loss_months = [
            str(month["month"]) for month, leg in zip(horizon, legs, strict=True)
            if leg["margin_cents"] is not None and int(leg["margin_cents"]) < 0
        ]
        worst = min(
            (leg for month, leg in zip(horizon, legs, strict=True)
             if month["orders"] and leg["margin_cents"] is not None),
            key=lambda leg: int(leg["margin_cents"]), default=None,
        )
        scenario_totals.append({
            "scenario": name,
            "fx_rate": str(rate),
            "cost_cents": cost,
            "cost_amount": v.format_money(cost),
            "margin_cents": margin,
            "margin_amount": None if margin is None else v.format_money(margin),
            "margin_pct": (
                None if margin is None
                else v.percent_text(margin, totals["revenue_cents"])
            ),
            "loss_months": loss_months,
            "worst_month_margin_cents": (
                None if worst is None else int(worst["margin_cents"])
            ),
            "break_even_fx_rate": (
                None if break_even is None else str(v.quantize(break_even, "0.000001"))
            ),
            "fx_headroom_bp": (
                None if break_even is None
                else str(v.quantize((break_even / rate - 1) * 10_000))
            ),
        })

    if not totals["orders"]:
        verdict = "no_open_orders"
    elif not scenarios:
        verdict = "mixed_currency"
    elif totals["uncosted_orders"]:
        verdict = "incomplete_costs"
    else:
        margin = int(scenario_totals[0]["margin_cents"])  # type: ignore[arg-type]
        if margin < 0:
            verdict = "loss"
        elif margin * 10_000 < totals["revenue_cents"] * HEALTHY_MARGIN_BP:
            verdict = "thin"
        else:
            verdict = "healthy"
    return verdict, {
        "mode": "margin_forecast",
        "buyer_code": buyer["code"],
        "currency": currency,
        "cost_currency": "USD",
        "forecast_from": None if start is None else _month_text(start),
        "forecast_months": months,
        "forecast_to": None if start is None else _month_text(start + months - 1),
        "months": horizon,
        "totals": totals,
        "scenario_totals": scenario_totals,
        "outside_horizon": outside,
        "excluded_orders": len(excluded),
        "excluded_statuses": sorted({str(o["status"]) for o in excluded}),
    }


def buyer_profitability(
    session: Session, buyer_id: int, *, fx_rate: str = "",
    forecast_months: int = 0, forecast_from: str = "", fx_scenarios: str = "",
) -> BoardResult:
    """Margin across every order for a buyer, with revenue concentration.

    With ``forecast_months`` the same leaf instead forecasts margin
    by ship month under the stated FX scenarios; see the module
    docstring for the exact semantics.  Forecast arguments without
    ``forecast_months`` refuse rather than being silently ignored.
    """
    months = v.require_range(
        v.parse_int(forecast_months, "forecast_months"), "forecast_months", 0, _MAX_MONTHS
    )
    if not months:
        if forecast_from.strip() or fx_scenarios.strip():
            raise out_of_range(
                "--forecast-from/--fx-scenarios need --forecast-months",
                field="forecast_months",
            )
        return _profitability(session, buyer_id, fx_rate=fx_rate)
    return _forecast(session, buyer_id, months, forecast_from, fx_rate, fx_scenarios)
