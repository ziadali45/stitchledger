"""Order margin: full P&L per order and buyer, plus the price bridge.

Cost variance alone flatters an order that is late: penalty accruals
and debit notes are real margin leakage, and invoiced revenue is not
collected cash. Order margin therefore states three numbers side by
side — gross margin on order value after direct costs and open
penalty, cash margin on collected invoice money, and the bridge to a
target margin as either a price increase or a cost reduction, so the
next quotation starts from arithmetic rather than hope.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, require_row, row_int

HEALTHY_MARGIN_BP = 1500


def _order_financials(session: Session, po_id: int) -> dict[str, int]:
    """One set-based aggregate row for an order's money state."""
    row = session.fetchone(
        "SELECT"
        " COALESCE((SELECT SUM(amount_cents) FROM cost_actuals WHERE po_id = ?), 0)"
        "   AS actual_cents,"
        " COALESCE((SELECT SUM(amount_cents) FROM invoices"
        "   WHERE po_id = ? AND status != 'void'), 0) AS invoiced_cents,"
        " COALESCE((SELECT SUM(paid_cents) FROM invoices"
        "   WHERE po_id = ? AND status != 'void'), 0) AS collected_cents,"
        " COALESCE((SELECT SUM(amount_cents) FROM penalty_accruals"
        "   WHERE po_id = ? AND status IN ('accrued', 'invoiced')), 0) AS penalty_open_cents,"
        " COALESCE((SELECT SUM(amount_cents - paid_cents) FROM debit_notes"
        "   WHERE po_id = ? AND status IN ('issued', 'accepted', 'disputed')), 0)"
        "   AS debit_outstanding_cents",
        (po_id, po_id, po_id, po_id, po_id),
    )
    row = require_row(row, "aggregate")
    return {key: row_int(row, key) for key in row}


def _margin_verdict(margin_cents: int, revenue_cents: int) -> str:
    if margin_cents < 0:
        return "loss"
    if revenue_cents and margin_cents * 10_000 < revenue_cents * HEALTHY_MARGIN_BP:
        return "thin"
    return "healthy"


def order_margin(session: Session, po_id: int) -> Payload:
    """Gross and cash margin for one order after penalty leakage."""
    order_margin_order = get_record(session, entity("purchase-order"), po_id)
    money = _order_financials(session, po_id)
    revenue = row_int(order_margin_order, "quantity") * row_int(
        order_margin_order, "unit_price_cents"
    )
    gross = revenue - money["actual_cents"] - money["penalty_open_cents"]
    cash = money["collected_cents"] - money["actual_cents"] - money["debit_outstanding_cents"]
    categories = session.fetchall(
        "SELECT category, SUM(amount_cents) AS total_cents, COUNT(*) AS entries"
        " FROM cost_actuals WHERE po_id = ? GROUP BY category ORDER BY total_cents DESC",
        (po_id,),
    )
    return {
        "po_code": order_margin_order["code"],
        "quantity": row_int(order_margin_order, "quantity"),
        "revenue_cents": revenue,
        "revenue_usd": v.format_money(revenue),
        "invoiced_cents": money["invoiced_cents"],
        "collected_cents": money["collected_cents"],
        "uninvoiced_cents": revenue - money["invoiced_cents"],
        "actual_cents": money["actual_cents"],
        "penalty_open_cents": money["penalty_open_cents"],
        "debit_outstanding_cents": money["debit_outstanding_cents"],
        "gross_margin_cents": gross,
        "gross_margin_usd": v.format_money(gross),
        "gross_margin_pct": v.percent_text(gross, revenue),
        "cash_margin_cents": cash,
        "cost_categories": [
            {
                "category": row["category"],
                "total_cents": row_int(row, "total_cents"),
                "entries": row_int(row, "entries"),
                "share_pct": v.percent_text(row_int(row, "total_cents"), money["actual_cents"]),
            }
            for row in categories
        ],
        "verdict": _margin_verdict(gross, revenue),
    }


def buyer_profitability(session: Session, buyer_id: int) -> Payload:
    """Margin across every order for a buyer, with revenue concentration.

    Aggregates are correlated subqueries over the buyer's orders in one
    statement; concentration compares the buyer with total factory
    order value so a profitable but dominant buyer still shows as risk.
    """
    buyer = get_record(session, entity("buyer"), buyer_id)
    row = session.fetchone(
        "SELECT COUNT(*) AS orders,"
        " COALESCE(SUM(quantity * unit_price_cents), 0) AS revenue_cents,"
        " COALESCE((SELECT SUM(ca.amount_cents) FROM cost_actuals ca"
        "   JOIN purchase_orders p2 ON p2.id = ca.po_id WHERE p2.buyer_id = ?), 0)"
        "   AS actual_cents,"
        " COALESCE((SELECT SUM(pa.amount_cents) FROM penalty_accruals pa"
        "   JOIN purchase_orders p3 ON p3.id = pa.po_id WHERE p3.buyer_id = ?"
        "   AND pa.status IN ('accrued', 'invoiced')), 0) AS penalty_open_cents,"
        " COALESCE((SELECT SUM(i.paid_cents) FROM invoices i WHERE i.buyer_id = ?"
        "   AND i.status != 'void'), 0) AS collected_cents,"
        " COALESCE((SELECT SUM(quantity * unit_price_cents) FROM purchase_orders"
        "   WHERE status != 'cancelled'), 0) AS factory_revenue_cents"
        " FROM purchase_orders WHERE buyer_id = ? AND status != 'cancelled'",
        (buyer_id, buyer_id, buyer_id, buyer_id),
    )
    row = require_row(row, "aggregate")
    revenue = row_int(row, "revenue_cents")
    gross = revenue - row_int(row, "actual_cents") - row_int(row, "penalty_open_cents")
    factory_revenue = row_int(row, "factory_revenue_cents")
    buyer_profitability_orders = session.fetchall(
        "SELECT code, quantity, unit_price_cents, ship_date, status FROM purchase_orders"
        " WHERE buyer_id = ? AND status != 'cancelled' ORDER BY ship_date, code",
        (buyer_id,),
    )
    return {
        "buyer_code": buyer["code"],
        "orders": row_int(row, "orders"),
        "revenue_cents": revenue,
        "actual_cents": row_int(row, "actual_cents"),
        "penalty_open_cents": row_int(row, "penalty_open_cents"),
        "collected_cents": row_int(row, "collected_cents"),
        "gross_margin_cents": gross,
        "gross_margin_usd": v.format_money(gross),
        "gross_margin_pct": v.percent_text(gross, revenue),
        "revenue_concentration_pct": v.percent_text(revenue, factory_revenue),
        "order_codes": [str(order["code"]) for order in buyer_profitability_orders],
        "verdict": _margin_verdict(gross, revenue),
    }


def margin_bridge(session: Session, po_id: int, *, target_margin_bp: int) -> Payload:
    """Price or cost movement needed to reach a target gross margin.

    Required revenue is costs divided by (1 - target margin); the gap
    is stated both as a per-garment price increase and as the cost
    reduction that would reach the same margin at the current price.
    """
    target_bp = v.require_range(
        v.parse_int(target_margin_bp, "target_margin_bp"), "target_margin_bp", 0, 9999
    )
    margin_bridge_margin = order_margin(session, po_id)
    revenue = row_int(margin_bridge_margin, "revenue_cents")
    costs = row_int(margin_bridge_margin, "actual_cents") + row_int(
        margin_bridge_margin, "penalty_open_cents"
    )
    margin_bridge_quantity = row_int(margin_bridge_margin, "quantity")
    required_revenue = int(
        (Decimal(costs) * 10_000 / Decimal(10_000 - target_bp)).quantize(Decimal("1"))
    )
    price_gap = required_revenue - revenue
    allowed_costs = revenue * (10_000 - target_bp) // 10_000
    cost_gap = costs - allowed_costs
    return {
        "po_code": margin_bridge_margin["po_code"],
        "target_margin_bp": target_bp,
        "current_margin_pct": margin_bridge_margin["gross_margin_pct"],
        "revenue_cents": revenue,
        "costs_cents": costs,
        "required_revenue_cents": required_revenue,
        "price_gap_cents": price_gap,
        "price_gap_per_garment_cents": v.quantize(
            Decimal(price_gap) / margin_bridge_quantity, "0.01"
        )
        if margin_bridge_quantity
        else Decimal(0),
        "cost_reduction_needed_cents": max(cost_gap, 0),
        "verdict": "already_at_target" if price_gap <= 0 else "gap",
    }
