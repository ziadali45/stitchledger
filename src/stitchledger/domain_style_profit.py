"""Style profitability ranking for one buyer, in exact cents.

This is the ``--rank-styles`` mode of the existing
``buyer profitability`` leaf, not a new command.  Without it the
leaf answers exactly as before (delegated, unchanged, forecast
mode included); with it the leaf breaks the buyer's book down by
style and ranks the styles, so the next quotation season can push
the styles that actually earn and reprice or drop the ones that
only look busy.

Semantics, stated once so every figure reconciles:

* Cancelled orders are excluded and counted with their revenue,
  never dropped silently; every other status counts, as on the
  base leaf.  Revenue (quantity x unit price), open penalty
  accruals (``accrued``/``invoiced``), collected invoice money and
  outstanding debit notes are buyer-currency cents.
* Costs are factory USD cents.  Per order the cost basis is the
  greater of cost actuals to date and quantity x the style target
  cost, because early actuals are partial and a ranking that
  trusts them crowns the least-costed style.  The split is
  reported as actual versus estimated remainder; an order with
  neither actuals nor a target cost is uncosted, and then its
  style states no profit at all -- an incomplete cost base must
  not present as a margin, and uncosted styles rank last under
  every profit metric (they still rank by revenue, which is
  known).
* ``--fx-rate`` is buyer-currency units per USD, as it already
  means on this leaf.  A USD buyer converts at 1 (stating any
  other rate refuses rather than silently repricing); a non-USD
  buyer with no rate answers ``mixed_currency`` with revenue and
  USD costs side by side rather than subtracting unlike units.
  Conversion rounds half-up once per style leg, in exact cents of
  the buyer's currency; totals are the sum of the style legs, so
  the table foots exactly even when ``--top`` truncates it (the
  omitted styles are summed, not vanished).
* ``--rank-by`` is ``margin`` (profit cents), ``margin_pct``
  (profit over revenue), ``per_garment`` (profit over quantity)
  or ``revenue``.  Ratio metrics compare as exact fractions, so
  two styles tie only when the ratios are truly equal, never
  because a rounded percentage collided; tied styles share a
  competition rank.  Remaining order is deterministic: profit,
  then revenue, then style code.
* Profit share and the Pareto prefix are stated against costed
  profit only: the smallest set of profit-making styles covering
  at least 80% of the sum of positive style profits.  The gap to
  a healthy margin is exact cents: the smallest profit reaching
  the healthy threshold on that style's revenue, less the profit
  it made, floored at zero.

Nothing here writes: the mode reads orders, actuals, penalties,
invoices, debit notes and style targets and answers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from stitchledger import validate as v
from stitchledger.domain_margin import HEALTHY_MARGIN_BP
from stitchledger.domain_margin_forecast import buyer_profitability as _profitability
from stitchledger.errors import out_of_range
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult
from stitchledger.store import Session

_RANK_BY = ("margin", "margin_pct", "per_garment", "revenue")
_MAX_TOP = 100


@dataclass
class _Style:
    """One style's accumulated legs, all integer cents."""

    code: str
    name: str
    category: str
    target_cost_cents: int
    orders: int = 0
    order_codes: list[str] = field(default_factory=list)
    quantity: int = 0
    revenue_cents: int = 0
    actual_usd_cents: int = 0
    estimated_usd_cents: int = 0
    cost_usd_cents: int = 0
    penalty_open_cents: int = 0
    collected_cents: int = 0
    debit_outstanding_cents: int = 0
    orders_actual: int = 0
    orders_estimated: int = 0
    uncosted_orders: int = 0
    uncosted_revenue_cents: int = 0
    # Filled once the rate is known; None states no figure.
    cost_cents: int | None = None
    profit_cents: int | None = None


def _rate(currency: str, fx_rate: str) -> Decimal | None:
    """Buyer-currency units per USD; None means no rate was stated."""
    if not fx_rate.strip():
        return Decimal(1) if currency == "USD" else None
    rate = v.decimal_range(fx_rate, "fx_rate", "0", "1000000")
    if currency == "USD" and rate != 1:
        raise out_of_range(
            "fx_rate for a USD buyer must be 1; costs are already USD",
            field="fx_rate",
        )
    return rate


def _orders(session: Session, buyer_id: int) -> list[dict[str, object]]:
    """The buyer's orders with every money leg in one statement."""
    rows = session.fetchall(
        "SELECT p.code, p.quantity, p.unit_price_cents, p.status,"
        " s.code AS style_code, s.name AS style_name, s.category,"
        " s.target_cost_cents,"
        " COALESCE((SELECT SUM(ca.amount_cents) FROM cost_actuals ca"
        "   WHERE ca.po_id = p.id), 0) AS actual_usd_cents,"
        " COALESCE((SELECT SUM(pa.amount_cents) FROM penalty_accruals pa"
        "   WHERE pa.po_id = p.id AND pa.status IN ('accrued', 'invoiced')), 0)"
        "   AS penalty_open_cents,"
        " COALESCE((SELECT SUM(i.paid_cents) FROM invoices i"
        "   WHERE i.po_id = p.id AND i.status != 'void'), 0) AS collected_cents,"
        " COALESCE((SELECT SUM(d.amount_cents - d.paid_cents) FROM debit_notes d"
        "   WHERE d.po_id = p.id"
        "   AND d.status IN ('issued', 'accepted', 'disputed')), 0)"
        "   AS debit_outstanding_cents"
        " FROM purchase_orders p JOIN styles s ON s.id = p.style_id"
        " WHERE p.buyer_id = ? ORDER BY p.ship_date, p.code",
        (buyer_id,),
    )
    return [dict(row) for row in rows]


def _add(style: _Style, order: dict[str, object]) -> None:
    quantity = int(order["quantity"])  # type: ignore[arg-type]
    revenue = quantity * int(order["unit_price_cents"])  # type: ignore[arg-type]
    actual = int(order["actual_usd_cents"])  # type: ignore[arg-type]
    target = quantity * style.target_cost_cents
    basis = max(actual, target)
    style.orders += 1
    style.order_codes.append(str(order["code"]))
    style.quantity += quantity
    style.revenue_cents += revenue
    style.actual_usd_cents += min(actual, basis)
    style.estimated_usd_cents += basis - min(actual, basis)
    style.cost_usd_cents += basis
    style.penalty_open_cents += int(order["penalty_open_cents"])  # type: ignore[arg-type]
    style.collected_cents += int(order["collected_cents"])  # type: ignore[arg-type]
    style.debit_outstanding_cents += int(  # type: ignore[arg-type]
        order["debit_outstanding_cents"]
    )
    if basis == 0:
        style.uncosted_orders += 1
        style.uncosted_revenue_cents += revenue
    elif actual >= target:
        style.orders_actual += 1
    else:
        style.orders_estimated += 1


def _converted(cost_usd_cents: int, rate: Decimal) -> int:
    """USD cents in buyer-currency cents, half-up once on the leg."""
    return int(
        (Decimal(cost_usd_cents) * rate).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )


def _metric(style: _Style, rank_by: str) -> Fraction | None:
    """The exact ranking value; None ranks last under profit metrics."""
    if rank_by == "revenue":
        return Fraction(style.revenue_cents)
    if style.profit_cents is None:
        return None
    if rank_by == "margin":
        return Fraction(style.profit_cents)
    if rank_by == "margin_pct":
        if not style.revenue_cents:
            return None
        return Fraction(style.profit_cents, style.revenue_cents)
    return Fraction(style.profit_cents, style.quantity)


def _verdict(style: _Style) -> str:
    if style.profit_cents is None:
        return "mixed_currency" if not style.uncosted_orders else "uncosted"
    if style.profit_cents < 0:
        return "loss"
    if style.revenue_cents and (
        style.profit_cents * 10_000 < style.revenue_cents * HEALTHY_MARGIN_BP
    ):
        return "thin"
    return "healthy"


def _healthy_gap(style: _Style) -> int | None:
    """Exact cents of extra profit to reach the healthy threshold."""
    if style.profit_cents is None:
        return None
    # Smallest profit with profit * 10000 >= revenue * threshold.
    needed = -(-style.revenue_cents * HEALTHY_MARGIN_BP // 10_000)
    return max(needed - style.profit_cents, 0)


def _per_garment(cents: int | None, quantity: int) -> str | None:
    if cents is None or not quantity:
        return None
    return str(v.quantize(Decimal(cents) / Decimal(quantity)))


def _row(
    style: _Style, rank: int | None, tied: bool, total_revenue: int,
    positive_profit: int, cumulative: int | None, costed_profit: int,
) -> dict[str, object]:
    profit = style.profit_cents
    return {
        "rank": rank,
        "tied": tied,
        "style_code": style.code,
        "style_name": style.name,
        "category": style.category,
        "orders": style.orders,
        "order_codes": style.order_codes,
        "quantity": style.quantity,
        "revenue_cents": style.revenue_cents,
        "revenue_amount": v.format_money(style.revenue_cents),
        "revenue_share_pct": v.percent_text(style.revenue_cents, total_revenue),
        "avg_price_cents": _per_garment(style.revenue_cents, style.quantity),
        "target_cost_cents": style.target_cost_cents,
        "actual_usd_cents": style.actual_usd_cents,
        "estimated_usd_cents": style.estimated_usd_cents,
        "cost_usd_cents": style.cost_usd_cents,
        "cost_cents": style.cost_cents,
        "cost_per_garment_cents": _per_garment(style.cost_cents, style.quantity),
        "penalty_open_cents": style.penalty_open_cents,
        "collected_cents": style.collected_cents,
        "debit_outstanding_cents": style.debit_outstanding_cents,
        "orders_actual": style.orders_actual,
        "orders_estimated": style.orders_estimated,
        "uncosted_orders": style.uncosted_orders,
        "uncosted_revenue_cents": style.uncosted_revenue_cents,
        "profit_cents": profit,
        "profit_amount": None if profit is None else v.format_money(profit),
        "margin_pct": (
            None if profit is None else v.percent_text(profit, style.revenue_cents)
        ),
        "profit_per_garment_cents": _per_garment(profit, style.quantity),
        "profit_share_pct": (
            None
            if profit is None or not positive_profit
            else v.percent_text(profit, positive_profit)
        ),
        "cumulative_profit_cents": cumulative,
        "cumulative_profit_share_pct": (
            None
            if cumulative is None or not costed_profit
            else v.percent_text(cumulative, costed_profit)
        ),
        "healthy_gap_cents": _healthy_gap(style),
        "verdict": _verdict(style),
    }


def _ranking(
    session: Session, buyer_id: int, fx_rate: str, rank_by: str, top: int
) -> BoardResult:
    buyer = fetch_record(session, "buyer", buyer_id)
    currency = str(buyer["currency"])
    rate = _rate(currency, fx_rate)
    styles: dict[str, _Style] = {}
    excluded = {"orders": 0, "revenue_cents": 0, "order_codes": []}
    for order in _orders(session, buyer_id):
        revenue = int(order["quantity"]) * int(order["unit_price_cents"])  # type: ignore[arg-type]
        if order["status"] == "cancelled":
            excluded["orders"] += 1  # type: ignore[operator]
            excluded["revenue_cents"] += revenue  # type: ignore[operator]
            excluded["order_codes"].append(str(order["code"]))  # type: ignore[attr-defined]
            continue
        code = str(order["style_code"])
        style = styles.get(code)
        if style is None:
            style = styles[code] = _Style(
                code=code,
                name=str(order["style_name"]),
                category=str(order["category"]),
                target_cost_cents=int(order["target_cost_cents"]),  # type: ignore[arg-type]
            )
        _add(style, order)

    ranked = list(styles.values())
    for style in ranked:
        if rate is not None:
            style.cost_cents = _converted(style.cost_usd_cents, rate)
            if not style.uncosted_orders:
                style.profit_cents = (
                    style.revenue_cents - style.cost_cents
                    - style.penalty_open_cents
                )

    metrics = {style.code: _metric(style, rank_by) for style in ranked}
    ranked.sort(
        key=lambda s: (
            metrics[s.code] is None,
            -metrics[s.code] if metrics[s.code] is not None else Fraction(0),
            -(s.profit_cents if s.profit_cents is not None else 0),
            s.profit_cents is None,
            -s.revenue_cents,
            s.code,
        )
    )

    total_revenue = sum(s.revenue_cents for s in ranked)
    costed = [s for s in ranked if s.profit_cents is not None]
    costed_profit = sum(s.profit_cents or 0 for s in costed)
    positive_profit = sum(
        s.profit_cents or 0 for s in costed if (s.profit_cents or 0) > 0
    )
    incomplete = any(s.uncosted_orders for s in ranked)
    total_profit = (
        None if rate is None or incomplete else costed_profit
    )

    rows: list[dict[str, object]] = []
    cumulative: int | None = 0
    for style in ranked:
        metric = metrics[style.code]
        if metric is None:
            rank = None
        else:
            rank = 1 + sum(
                1 for other in metrics.values()
                if other is not None and other > metric
            )
        tied = metric is not None and (
            sum(1 for other in metrics.values() if other == metric) > 1
        )
        if style.profit_cents is None:
            cumulative = None
        elif cumulative is not None:
            cumulative += style.profit_cents
        rows.append(
            _row(style, rank, tied, total_revenue, positive_profit,
                 cumulative, costed_profit)
        )

    shown = rows[:top] if top else rows
    omitted_styles = ranked[len(shown):]
    omitted = {
        "styles": len(omitted_styles),
        "style_codes": [s.code for s in omitted_styles],
        "revenue_cents": sum(s.revenue_cents for s in omitted_styles),
        "profit_cents": (
            None
            if any(s.profit_cents is None for s in omitted_styles)
            else sum(s.profit_cents or 0 for s in omitted_styles)
        ),
    }

    # Pareto prefix over positive profits, exact 80% comparison.
    pareto: list[str] = []
    if positive_profit:
        running = 0
        for style in sorted(
            (s for s in costed if (s.profit_cents or 0) > 0),
            key=lambda s: (-(s.profit_cents or 0), s.code),
        ):
            pareto.append(style.code)
            running += style.profit_cents or 0
            if running * 100 >= 80 * positive_profit:
                break

    verdicts = [_verdict(s) for s in ranked]
    if not ranked:
        verdict = "no_orders"
    elif rate is None:
        verdict = "mixed_currency"
    elif incomplete:
        verdict = "incomplete_costs"
    elif costed_profit < 0:
        verdict = "loss"
    elif total_revenue and (
        costed_profit * 10_000 < total_revenue * HEALTHY_MARGIN_BP
    ):
        verdict = "thin"
    else:
        verdict = "healthy"

    totals = {
        "styles": len(ranked),
        "orders": sum(s.orders for s in ranked),
        "quantity": sum(s.quantity for s in ranked),
        "revenue_cents": total_revenue,
        "revenue_amount": v.format_money(total_revenue),
        "actual_usd_cents": sum(s.actual_usd_cents for s in ranked),
        "estimated_usd_cents": sum(s.estimated_usd_cents for s in ranked),
        "cost_usd_cents": sum(s.cost_usd_cents for s in ranked),
        "cost_cents": (
            None if rate is None else sum(s.cost_cents or 0 for s in ranked)
        ),
        "penalty_open_cents": sum(s.penalty_open_cents for s in ranked),
        "collected_cents": sum(s.collected_cents for s in ranked),
        "debit_outstanding_cents": sum(
            s.debit_outstanding_cents for s in ranked
        ),
        "uncosted_orders": sum(s.uncosted_orders for s in ranked),
        "uncosted_revenue_cents": sum(
            s.uncosted_revenue_cents for s in ranked
        ),
        "costed_profit_cents": costed_profit if rate is not None else None,
        "positive_profit_cents": positive_profit if rate is not None else None,
        "loss_profit_cents": (
            sum(s.profit_cents or 0 for s in costed if (s.profit_cents or 0) < 0)
            if rate is not None else None
        ),
        "profit_cents": total_profit,
        "profit_amount": (
            None if total_profit is None else v.format_money(total_profit)
        ),
        "margin_pct": (
            None if total_profit is None
            else v.percent_text(total_profit, total_revenue)
        ),
        "profit_per_garment_cents": _per_garment(
            total_profit, sum(s.quantity for s in ranked)
        ),
        "healthy_gap_cents": (
            None if total_profit is None
            else sum(_healthy_gap(s) or 0 for s in ranked)
        ),
        "healthy_styles": verdicts.count("healthy"),
        "thin_styles": verdicts.count("thin"),
        "loss_styles": verdicts.count("loss"),
        "uncosted_styles": verdicts.count("uncosted"),
        "revenue_hhi": (
            None if not total_revenue else str(v.quantize(
                Decimal(sum(s.revenue_cents ** 2 for s in ranked) * 10_000)
                / Decimal(total_revenue ** 2)
            ))
        ),
        "pareto_style_codes": pareto,
        "pareto_styles": len(pareto),
    }
    return verdict, {
        "mode": "style_profit_ranking",
        "buyer_code": buyer["code"],
        "currency": currency,
        "cost_currency": "USD",
        "fx_rate": "" if rate is None else str(rate),
        "rank_by": rank_by,
        "top": top,
        "styles": shown,
        "shown_styles": len(shown),
        "omitted": omitted,
        "totals": totals,
        "excluded_cancelled": excluded,
    }


def buyer_profitability(
    session: Session, buyer_id: int, *, fx_rate: str = "",
    forecast_months: int = 0, forecast_from: str = "", fx_scenarios: str = "",
    rank_styles: bool = False, rank_by: str = "margin", top: int = 0,
) -> BoardResult:
    """Margin across every order for a buyer, with revenue concentration.

    With ``forecast_months`` the same leaf forecasts margin by ship
    month; with ``rank_styles`` it instead ranks the buyer's styles
    by profitability (see the module docstring for the exact
    semantics).  The two modes refuse together, and ranking
    arguments without ``rank_styles`` refuse rather than being
    silently ignored.
    """
    top = v.require_range(v.parse_int(top, "top"), "top", 0, _MAX_TOP)
    rank_by = v.require_choice(rank_by, "rank_by", _RANK_BY)
    if not rank_styles:
        if top or rank_by != "margin":
            raise out_of_range(
                "--rank-by/--top need --rank-styles", field="rank_styles"
            )
        return _profitability(
            session, buyer_id, fx_rate=fx_rate,
            forecast_months=forecast_months, forecast_from=forecast_from,
            fx_scenarios=fx_scenarios,
        )
    if forecast_months or forecast_from.strip() or fx_scenarios.strip():
        raise out_of_range(
            "--rank-styles and the forecast mode answer different "
            "questions; state one", field="rank_styles",
        )
    return _ranking(session, buyer_id, fx_rate, rank_by, top)
