"""Buyer lifetime value and churn risk, as a mode of an existing leaf.

This is the ``--lifetime-as-of`` mode of ``buyer profitability``,
not a new command.  Without it the leaf answers exactly as before
(margin, margin-forecast and style-ranking modes delegated
unchanged); with it the leaf values the whole relationship at a
stated date: what the buyer has contributed, what the horizon is
expected to add after churn and discounting, and how likely the
buyer is to stop ordering, each point stated beside its signal.

Semantics, stated once so every figure reconciles:

* Point in time: orders count when ``order_date`` is on or before
  the date and not cancelled; cancelled and future orders are
  counted as excluded.  Actuals recorded, penalties accrued and
  invoices issued after the date do not enter, so re-running a
  past date reproduces the past answer.
* Exact cents per currency: revenue, penalties, invoices and
  collections are buyer-currency cents; costs are factory USD
  cents (per order the greater of actuals and quantity x style
  target, as the forecast mode defines).  Conversion at
  ``--fx-rate`` (buyer-currency units per USD; USD defaults to 1)
  rounds half-up once per order leg, so history, windows and
  projection foot exactly.  A non-USD buyer with no rate answers
  ``mixed_currency`` -- revenue-side figures still state, no
  margin is invented from unlike units.  An order with neither
  actuals nor target is uncosted; the verdict then says
  ``incomplete_costs``.
* Annualised base: trailing 365 days when tenure reaches a year,
  else observed history over ``max(tenure_days, 90)`` days, so a
  first-week buyer does not annualise without bound.  Basis and
  denominator are stated.
* Projection: ``--lifetime-horizon-months`` (default 12, at most
  60) in annual legs plus a prorated remainder; leg ``y`` carries
  ``retention**y / (1 + discount)**y`` times its share of a year,
  from ``--annual-retention-bp``/``--annual-discount-bp``, each
  leg rounded half-up once, totals the sum of legs.  Unstated
  retention derives from the churn score (``max(500, 9500 -
  70 * score)`` bp, zero when closed) and the source is stated.
  Lifetime value is historical plus projected margin; value at
  risk is the no-churn projection minus projected margin, signed.
* Churn score, weights summing to 100: recency against the
  buyer's own mean order gap (30; an open book shipping on/after
  the date answers 0, a wholly late open book 7), trailing versus
  prior-year revenue trend (25), payment -- overdue share and
  collection rate (20), trailing-year activity (15), historical
  margin (10).  Bands under 25/50/75 are low/watch/risk, else
  critical.  On-hold never verdicts better than ``churn_watch``;
  closed verdicts ``closed``.  Precedence: ``no_history``,
  ``closed``, ``mixed_currency``, ``incomplete_costs``,
  ``loss_making`` (negative historical margin), then band.

Nothing here writes.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise

from stitchledger import validate as v
from stitchledger.domain_style_profit import buyer_profitability as _profitability
from stitchledger.errors import out_of_range
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult
from stitchledger.store import Session

_MAX_HORIZON, _DEFAULT_HORIZON, _WINDOW = 60, 12, 365
_OPEN = ("confirmed", "in_production")


def _cents(value: Decimal) -> int:
    """Exact cents, half-up (away from zero on a negative leg)."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _int(value: object) -> int:
    assert isinstance(value, int) and not isinstance(value, bool)
    return value


def _day(value: object) -> date:
    assert isinstance(value, date)
    return value


def _sum(rows: list[dict[str, object]], key: str) -> int:
    return sum(_int(row[key]) for row in rows)


def _orders(session: Session, buyer_id: int, as_of: date) -> list[dict[str, object]]:
    """Every order for the buyer, with point-in-time cost/penalty legs."""
    rows = session.fetchall(
        "SELECT p.code, p.quantity, p.unit_price_cents, p.order_date, p.ship_date,"
        " p.status, s.target_cost_cents,"
        " COALESCE((SELECT SUM(ca.amount_cents) FROM cost_actuals ca"
        "   WHERE ca.po_id = p.id AND ca.recorded_date <= ?), 0) AS actual_usd_cents,"
        " COALESCE((SELECT SUM(pa.amount_cents) FROM penalty_accruals pa"
        "   WHERE pa.po_id = p.id AND pa.accrued_date <= ?"
        "   AND pa.status IN ('accrued', 'invoiced')), 0) AS penalty_open_cents"
        " FROM purchase_orders p JOIN styles s ON s.id = p.style_id"
        " WHERE p.buyer_id = ? ORDER BY p.order_date, p.code",
        (as_of.isoformat(), as_of.isoformat(), buyer_id),
    )
    return [dict(row) for row in rows]


def _collections(session: Session, buyer_id: int, as_of: date) -> dict[str, object]:
    rows = session.fetchall(
        "SELECT amount_cents, paid_cents, due_date, status FROM invoices"
        " WHERE buyer_id = ? AND status != 'void' AND issued_date <= ?"
        " ORDER BY issued_date, code",
        (buyer_id, as_of.isoformat()),
    )
    invoiced = sum(_int(row["amount_cents"]) for row in rows)
    collected = sum(_int(row["paid_cents"]) for row in rows)
    overdue = [
        row for row in rows if str(row["due_date"]) < as_of.isoformat()
        and str(row["status"]) in ("issued", "part_paid", "overdue")
        and _int(row["amount_cents"]) > _int(row["paid_cents"])
    ]
    return {
        "invoices": len(rows), "invoiced_cents": invoiced,
        "collected_cents": collected, "outstanding_cents": invoiced - collected,
        "overdue_cents": sum(_int(r["amount_cents"]) - _int(r["paid_cents"]) for r in overdue),
        "overdue_invoices": len(overdue),
        "collection_rate_pct": None if not invoiced else v.percent_text(collected, invoiced),
    }


def _enrich(raw: list[dict[str, object]], rate: Decimal | None) -> list[dict[str, object]]:
    """Per-order revenue, USD cost and converted cost/margin legs."""
    enriched = []
    for order in raw:
        quantity = _int(order["quantity"])
        revenue = quantity * _int(order["unit_price_cents"])
        cost_usd = max(_int(order["actual_usd_cents"]),
                       quantity * _int(order["target_cost_cents"]))
        penalty = _int(order["penalty_open_cents"])
        cost = None if rate is None else _cents(Decimal(cost_usd) * rate)
        enriched.append({
            "code": str(order["code"]), "status": str(order["status"]),
            "order_date": v.parse_date(str(order["order_date"]), "order_date"),
            "ship_date": v.parse_date(str(order["ship_date"]), "ship_date"),
            "quantity": quantity, "revenue_cents": revenue,
            "cost_usd_cents": cost_usd, "cost_cents": cost,
            "penalty_open_cents": penalty,
            "margin_cents": None if cost is None else revenue - cost - penalty,
            "uncosted": cost_usd == 0,
        })
    return enriched


def _window(orders: list[dict[str, object]], rate: Decimal | None) -> dict[str, object]:
    return {"orders": len(orders), "revenue_cents": _sum(orders, "revenue_cents"),
            "margin_cents": None if rate is None else _sum(orders, "margin_cents")}


def _recency(orders: list[dict[str, object]], as_of: date, since: int,
             mean_gap: Decimal | None) -> int:
    open_orders = [o for o in orders if o["status"] in _OPEN]
    if open_orders:
        return 0 if any(_day(o["ship_date"]) >= as_of for o in open_orders) else 7
    if mean_gap is None or not mean_gap:
        # One order ever (or all on one day): judge the silence itself.
        return 30 if since > 365 else 20 if since > 180 else 10 if since > 90 else 0
    ratio = Decimal(since) / mean_gap
    return 30 if ratio >= 2 else 22 if ratio >= Decimal("1.5") else (
        14 if ratio >= 1 else 7 if ratio >= Decimal("0.75") else 0)


def _signals(orders: list[dict[str, object]], as_of: date, tenure: int, since: int,
             mean_gap: Decimal | None, trailing: dict[str, object],
             prior: dict[str, object], collections: dict[str, object],
             margin: int | None, revenue: int) -> list[dict[str, object]]:
    trailing_rev = _int(trailing["revenue_cents"])
    prior_rev = _int(prior["revenue_cents"])
    if prior_rev > 0:
        trend = (25 if trailing_rev * 2 <= prior_rev
                 else 18 if trailing_rev * 4 <= prior_rev * 3
                 else 10 if trailing_rev < prior_rev else 0)
    else:
        trend = 25 if not trailing_rev and revenue else 0
    invoiced = _int(collections["invoiced_cents"])
    overdue = _int(collections["overdue_cents"])
    collected = _int(collections["collected_cents"])
    payment = 20 if overdue and overdue * 4 >= invoiced else 12 if overdue else 0
    if invoiced and collected * 5 < invoiced * 4:
        payment = max(payment, 8)
    trailing_orders = _int(trailing["orders"])
    activity = 15 if not trailing_orders else (
        7 if trailing_orders == 1 and tenure >= _WINDOW else 0)
    margin_points = 0
    if margin is not None:
        margin_points = 10 if margin < 0 else 5 if revenue and margin * 20 < revenue else 0
    return [
        {"signal": "recency", "max_points": 30,
         "points": _recency(orders, as_of, since, mean_gap)},
        {"signal": "trend", "max_points": 25, "points": trend},
        {"signal": "payment", "max_points": 20, "points": payment},
        {"signal": "activity", "max_points": 15, "points": activity},
        {"signal": "margin", "max_points": 10, "points": margin_points},
    ]


def _project(base_annual: int | None, horizon: int, retention_bp: int,
             discount_bp: int) -> tuple[list[dict[str, object]], int | None]:
    """Annual legs plus prorated remainder; total is the sum of legs."""
    retention = Decimal(retention_bp) / Decimal(10_000)
    discount = Decimal(1) + Decimal(discount_bp) / Decimal(10_000)
    spans = [(12, year) for year in range(horizon // 12)]
    if horizon % 12:
        spans.append((horizon % 12, horizon // 12))
    legs: list[dict[str, object]] = []
    cumulative = 0
    for months, exponent in spans:
        factor = (Decimal(1) if not exponent
                  else retention**exponent / discount**exponent)
        amount = (None if base_annual is None
                  else _cents(Decimal(base_annual) * factor * months / 12))
        if amount is not None:
            cumulative += amount
        legs.append({"year": exponent + 1, "months": months,
                     "factor": str(v.quantize(factor, "0.000001")),
                     "amount_cents": amount,
                     "cumulative_cents": None if amount is None else cumulative})
    return legs, (None if base_annual is None else cumulative)


def _lifetime(session: Session, buyer_id: int, as_of: date, horizon: int,
              retention_bp: int, discount_bp: int, fx_rate: str) -> BoardResult:
    buyer = fetch_record(session, "buyer", buyer_id)
    currency, buyer_status = str(buyer["currency"]), str(buyer["status"])
    if fx_rate.strip():
        rate: Decimal | None = v.decimal_range(fx_rate, "fx_rate", "0", "1000000")
    else:
        rate = Decimal(1) if currency == "USD" else None
    every = _orders(session, buyer_id, as_of)
    stamp = as_of.isoformat()
    orders = _enrich([o for o in every if str(o["order_date"]) <= stamp
                      and o["status"] != "cancelled"], rate)
    excluded_cancelled = sum(1 for o in every if str(o["order_date"]) <= stamp
                             and o["status"] == "cancelled")
    excluded_future = sum(1 for o in every if str(o["order_date"]) > stamp)
    collections = _collections(session, buyer_id, as_of)
    revenue, cost_usd = _sum(orders, "revenue_cents"), _sum(orders, "cost_usd_cents")
    penalty = _sum(orders, "penalty_open_cents")
    cost = None if rate is None else _sum(orders, "cost_cents")
    margin = None if cost is None else revenue - cost - penalty
    uncosted = sum(1 for o in orders if o["uncosted"])
    open_orders = [o for o in orders if o["status"] in _OPEN]

    if orders:
        first, last = orders[0]["order_date"], orders[-1]["order_date"]
        assert isinstance(first, date) and isinstance(last, date)
        tenure, since = (as_of - first).days, (as_of - last).days
        gaps = [(_day(b["order_date"]) - _day(a["order_date"])).days
                for a, b in pairwise(orders)]
        mean_gap = (Decimal((last - first).days) / Decimal(len(orders) - 1)
                    if len(orders) > 1 else None)
    else:
        first = last = None
        tenure = since = 0
        gaps, mean_gap = [], None

    trailing_from = as_of - timedelta(days=_WINDOW)
    prior_from = as_of - timedelta(days=2 * _WINDOW)
    trailing_orders = [o for o in orders if _day(o["order_date"]) > trailing_from]
    prior_orders = [o for o in orders
                    if prior_from < _day(o["order_date"]) <= trailing_from]
    trailing, prior = _window(trailing_orders, rate), _window(prior_orders, rate)

    if tenure >= _WINDOW:
        basis, denominator, base_orders = "trailing_365", _WINDOW, trailing_orders
    else:
        basis, denominator, base_orders = "tenure", max(tenure, 90), orders
    base_revenue = _cents(Decimal(_sum(base_orders, "revenue_cents") * _WINDOW) / denominator)
    base_margin = (None if rate is None else _cents(
        Decimal(_sum(base_orders, "margin_cents") * _WINDOW) / denominator))

    signals = (_signals(orders, as_of, tenure, since, mean_gap, trailing, prior,
                        collections, margin, revenue) if orders else [])
    score = sum(_int(s["points"]) for s in signals)
    band = ("low" if score < 25 else "watch" if score < 50
            else "risk" if score < 75 else "critical")
    if retention_bp >= 0:
        retention, retention_source = retention_bp, "stated"
    elif buyer_status == "closed" or not orders:
        retention, retention_source = 0, "derived"
    else:
        retention, retention_source = max(500, 9500 - 70 * score), "derived"

    revenue_legs, projected_revenue = _project(base_revenue, horizon, retention, discount_bp)
    margin_legs, projected_margin = _project(base_margin, horizon, retention, discount_bp)
    _, no_churn = _project(base_margin, horizon, 10_000, discount_bp)
    legs = [{"year": leg["year"], "months": leg["months"], "factor": leg["factor"],
             "revenue_cents": rev["amount_cents"], "margin_cents": leg["amount_cents"],
             "cumulative_margin_cents": leg["cumulative_cents"]}
            for leg, rev in zip(margin_legs, revenue_legs, strict=True)]
    lifetime_value = (None if margin is None or projected_margin is None
                      else margin + projected_margin)

    if not orders:
        verdict = "no_history"
    elif buyer_status == "closed":
        verdict = "closed"
    elif rate is None:
        verdict = "mixed_currency"
    elif uncosted:
        verdict = "incomplete_costs"
    elif margin is not None and margin < 0:
        verdict = "loss_making"
    else:
        verdict = {"low": "healthy", "watch": "churn_watch",
                   "risk": "churn_risk", "critical": "churn_critical"}[band]
        if buyer_status == "on_hold" and verdict == "healthy":
            verdict = "churn_watch"

    prior_rev = _int(prior["revenue_cents"])
    return verdict, {
        "mode": "buyer_lifetime", "buyer_code": buyer["code"],
        "buyer_status": buyer_status, "currency": currency, "cost_currency": "USD",
        "fx_rate": None if rate is None else str(rate), "as_of": stamp,
        "horizon_months": horizon, "retention_bp": retention,
        "retention_source": retention_source, "discount_bp": discount_bp,
        "history": {
            "orders": len(orders), "order_codes": [o["code"] for o in orders],
            "quantity": _sum(orders, "quantity"), "revenue_cents": revenue,
            "revenue_amount": v.format_money(revenue), "cost_usd_cents": cost_usd,
            "cost_cents": cost,
            "cost_amount": None if cost is None else v.format_money(cost),
            "penalty_open_cents": penalty, "margin_cents": margin,
            "margin_amount": None if margin is None else v.format_money(margin),
            "margin_pct": None if margin is None else v.percent_text(margin, revenue),
            "avg_order_revenue_cents": (None if not orders
                                        else _cents(Decimal(revenue) / len(orders))),
            "first_order_date": None if first is None else first.isoformat(),
            "last_order_date": None if last is None else last.isoformat(),
            "tenure_days": tenure, "days_since_last_order": since if orders else None,
            "mean_gap_days": None if mean_gap is None else str(v.quantize(mean_gap)),
            "max_gap_days": max(gaps) if gaps else None,
            "recency_ratio": (None if mean_gap is None or not mean_gap
                              else str(v.quantize(Decimal(since) / mean_gap))),
            "open_orders": len(open_orders),
            "open_revenue_cents": _sum(open_orders, "revenue_cents"),
            "uncosted_orders": uncosted, "excluded_cancelled": excluded_cancelled,
            "excluded_future": excluded_future,
        },
        "windows": {
            "trailing_365": trailing, "prior_365": prior,
            "revenue_change_pct": (None if not prior_rev else v.percent_text(
                _int(trailing["revenue_cents"]) - prior_rev, prior_rev)),
            "annualisation": {"basis": basis, "denominator_days": denominator,
                              "base_annual_revenue_cents": base_revenue,
                              "base_annual_margin_cents": base_margin},
        },
        "collections": collections,
        "churn": {"score": score if orders else None,
                  "band": band if orders else None, "signals": signals},
        "projection": {
            "legs": legs, "projected_revenue_cents": projected_revenue,
            "projected_margin_cents": projected_margin,
            "no_churn_projected_margin_cents": no_churn,
            "value_at_risk_cents": (None if projected_margin is None or no_churn is None
                                    else no_churn - projected_margin),
            "lifetime_revenue_cents": (None if projected_revenue is None
                                       else revenue + projected_revenue),
            "lifetime_value_cents": lifetime_value,
            "lifetime_value_amount": (None if lifetime_value is None
                                      else v.format_money(lifetime_value)),
        },
    }


def buyer_profitability(
    session: Session, buyer_id: int, *, fx_rate: str = "",
    forecast_months: int = 0, forecast_from: str = "", fx_scenarios: str = "",
    rank_styles: bool = False, rank_by: str = "margin", top: int = 0,
    lifetime_as_of: str = "", lifetime_horizon_months: int = 0,
    annual_retention_bp: int = -1, annual_discount_bp: int = 0,
) -> BoardResult:
    """Margin across every order for a buyer, with revenue concentration.

    With ``lifetime_as_of`` the same leaf instead answers buyer
    lifetime value and churn risk at that date; the forecast and
    style-ranking modes delegate unchanged.  Modes refuse together,
    and lifetime arguments without ``lifetime_as_of`` refuse rather
    than being silently ignored.  See the module docstring.
    """
    horizon = v.require_range(
        v.parse_int(lifetime_horizon_months, "lifetime_horizon_months"),
        "lifetime_horizon_months", 0, _MAX_HORIZON)
    retention = v.require_range(
        v.parse_int(annual_retention_bp, "annual_retention_bp"),
        "annual_retention_bp", -1, 10_000)
    discount = v.bp_range(annual_discount_bp, "annual_discount_bp")
    if not lifetime_as_of.strip():
        if horizon or retention >= 0 or discount:
            raise out_of_range(
                "--lifetime-horizon-months/--annual-retention-bp/"
                "--annual-discount-bp need --lifetime-as-of", field="lifetime_as_of")
        return _profitability(
            session, buyer_id, fx_rate=fx_rate, forecast_months=forecast_months,
            forecast_from=forecast_from, fx_scenarios=fx_scenarios,
            rank_styles=rank_styles, rank_by=rank_by, top=top)
    if (forecast_months or forecast_from.strip() or fx_scenarios.strip()
            or rank_styles or rank_by != "margin" or top):
        raise out_of_range(
            "state --lifetime-as-of alone, not with --forecast-months or --rank-styles",
            field="lifetime_as_of")
    return _lifetime(session, buyer_id, v.parse_date(lifetime_as_of, "lifetime_as_of"),
                     horizon or _DEFAULT_HORIZON, retention, discount, fx_rate)
