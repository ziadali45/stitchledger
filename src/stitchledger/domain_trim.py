"""Trim allocation queue across competing orders, and reorder needs.

Material requirements answer what one order needs; this module answers
who gets scarce trims first. Open orders demanding the same trim item
are queued by ship date and allocated the available stock in that
order, so a later order's shortfall is exact and attributable rather
than discovered at the packing table. The reorder view totals open
demand per trim item against stock and prices the suggested purchase
at the BOM unit cost.

The queue answer also states the shortage per item, who is short under
the priority rule, substitution candidates whose own open demand leaves
a real surplus, and -- with ``--incoming`` -- which orders a stated
arrival would unblock. The simulation recomputes the same queue with
the extra quantity and writes nothing: stock, orders and the headline
verdict still describe the floor as it is, and the simulated outcome
is stated beside them.

With ``--optimise`` the same leaf also plans across all competing
orders at once: own stock, the stated incoming arrival after its
lead time, and substitution surplus after its lead time are spread
to minimise shortage penalty plus source cost in exact cents
(``domain_trim_plan``). It is likewise a simulation and writes
nothing; the headline verdict still describes the real queue.
"""

from __future__ import annotations

import math
from datetime import date
from decimal import Decimal

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.domain_trim_plan import (
    PRIORITY_RULE,
    Allocation,
    Candidate,
    Demand,
    Terms,
    allocate_demands,
    optimised_payload,
    shortage_by_item,
    simulation,
)
from stitchledger.errors import fail, refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_decimal, row_int


def _required(quantity: int, consumption: Decimal, wastage_bp: int) -> int:
    exact = Decimal(quantity) * consumption * (Decimal(10000 + wastage_bp) / Decimal(10000))
    return math.ceil(exact)


def _placeholders(count: int) -> str:
    return ", ".join("?" for _ in range(count))


def _stock_by_unit(session: Session, item_codes: tuple[str, ...]) -> dict[tuple[str, str], int]:
    """Available stock per (item_code, unit), one batched query.

    Stock is pooled by unit because a quantity held in sets cannot
    cover demand stated in pieces; there is no conversion table, so
    only an exact unit match is allocatable.
    """
    if not item_codes:
        return {}
    rows = session.fetchall(
        declared_sql(
            "SELECT item_code, unit, COALESCE(SUM(quantity), 0) AS n FROM trim_stock"
            " WHERE item_code IN (",
            _placeholders(len(item_codes)),
            ") AND status IN ('available', 'low') GROUP BY item_code, unit",
        ),
        item_codes,
    )
    return {(str(row["item_code"]), str(row["unit"])): row_int(row, "n") for row in rows}


def _demand(session: Session, item_codes: tuple[str, ...]) -> list[Demand]:
    """Open demand for many items in one query, queue order per item."""
    if not item_codes:
        return []
    _demand_rows = session.fetchall(
        declared_sql(
            "SELECT po.id AS po_id, po.code, po.quantity, po.ship_date,"
            " b.item_code, b.item_kind, b.consumption, b.wastage_bp, b.unit,"
            " b.unit_cost_cents",
            rt.ORDER_FROM,
            " JOIN bom_lines b ON b.style_id = po.style_id WHERE b.item_code IN (",
            _placeholders(len(item_codes)),
            ") AND b.item_kind != 'fabric'"
            " AND po.status IN ('confirmed', 'in_production')"
            " ORDER BY b.item_code, po.ship_date, po.code",
        ),
        item_codes,
    )
    return [
        Demand(
            po_id=row_int(row, "po_id"),
            purchase_order=str(row["code"]),
            ship_date=str(row["ship_date"]),
            item_code=str(row["item_code"]),
            item_kind=str(row["item_kind"]),
            required=_required(
                row_int(row, "quantity"),
                row_decimal(row, "consumption"),
                row_int(row, "wastage_bp"),
            ),
            unit=str(row["unit"]),
            unit_cost_cents=row_int(row, "unit_cost_cents"),
        )
        for row in _demand_rows
    ]


def _allocatable_stock(
    demands: list[Demand], stock_by_unit: dict[tuple[str, str], int], item_code: str
) -> int:
    """Stock that can actually serve this item's open demand.

    With no open demand there is no demand unit to match, so the
    headline stock is the item's total holding; the per-unit
    breakdown beside it keeps either reading exact.
    """
    units = {demand.unit for demand in demands if demand.item_code == item_code}
    return sum(
        quantity
        for (code, unit), quantity in stock_by_unit.items()
        if code == item_code and (not units or unit in units)
    )


def _stock_breakdown(stock_by_unit: dict[tuple[str, str], int], item_code: str) -> list[Payload]:
    return [
        {"unit": unit, "quantity": quantity}
        for (code, unit), quantity in sorted(stock_by_unit.items())
        if code == item_code
    ]


def fairness(allocations: list[Allocation]) -> Payload:
    """Who is short, and why that is the stated priority outcome."""
    short = [item for item in allocations if item.shortfall > 0]
    if short:
        named = ", ".join(
            f"{item.demand.purchase_order} (ships {item.demand.ship_date}) is short"
            f" {item.shortfall} {item.demand.unit}"
            for item in short
        )
        note = f"stock cannot cover all open orders; allocation follows {PRIORITY_RULE}, so {named}"
    else:
        note = "stock covers all open orders; no order is short"
    return {
        "priority_rule": PRIORITY_RULE,
        "covered_orders": [
            item.demand.purchase_order for item in allocations if item.shortfall == 0
        ],
        "short_orders": [
            {
                "purchase_order": item.demand.purchase_order,
                "ship_date": item.demand.ship_date,
                "required": item.demand.required,
                "allocated": item.allocated,
                "shortfall": item.shortfall,
                "unit": item.demand.unit,
                "state": item.state,
            }
            for item in short
        ],
        "note": note,
    }


def _candidates(session: Session, item_code: str, pairs: set[tuple[str, str]]) -> list[Candidate]:
    """Same-kind, same-unit surplus candidates for the stated pairs.

    A candidate is an item a BOM line declares with a demanded kind
    and unit; stock with no BOM line has no known kind and is not
    offered. Surplus is stock net of the candidate's own open demand
    in that kind and unit. Its unit cost is the highest cost any BOM
    line declares for it in that kind and unit, so consuming the
    surplus is never priced below a declared value. Three batched
    queries (candidate lines, their demand, their stock) regardless
    of candidate count.
    """
    if not pairs:
        return []
    kinds = tuple(sorted({kind for kind, _unit in pairs}))
    units = tuple(sorted({unit for _kind, unit in pairs}))
    lines = session.fetchall(
        declared_sql(
            "SELECT item_code, item_kind, unit,"
            " MAX(unit_cost_cents) AS unit_cost_cents FROM bom_lines"
            " WHERE item_kind IN (",
            _placeholders(len(kinds)),
            ") AND unit IN (",
            _placeholders(len(units)),
            ") AND item_kind != 'fabric' AND item_code != ?"
            " GROUP BY item_code, item_kind, unit ORDER BY item_code",
        ),
        (*kinds, *units, item_code),
    )
    declared = [
        (
            str(line["item_code"]),
            str(line["item_kind"]),
            str(line["unit"]),
            row_int(line, "unit_cost_cents"),
        )
        for line in lines
        if (str(line["item_kind"]), str(line["unit"])) in pairs
    ]
    if not declared:
        return []
    candidate_codes = tuple(sorted({code for code, _kind, _unit, _cost in declared}))
    required_by_pair: dict[tuple[str, str, str], int] = {}
    for demand in _demand(session, candidate_codes):
        key = (demand.item_code, demand.item_kind, demand.unit)
        required_by_pair[key] = required_by_pair.get(key, 0) + demand.required
    stock_by_unit = _stock_by_unit(session, candidate_codes)
    candidates = [
        Candidate(
            item_code=code,
            item_kind=kind,
            unit=unit,
            stock=stock_by_unit.get((code, unit), 0),
            open_required=required_by_pair.get((code, kind, unit), 0),
            unit_cost_cents=cost,
        )
        for code, kind, unit, cost in declared
    ]
    return [candidate for candidate in candidates if candidate.surplus > 0]


def _substitutions(
    session: Session, item_code: str, allocations: list[Allocation]
) -> list[Payload]:
    """Substitution candidates ranked by surplus against the shortfall.

    Candidates are alternatives in this view, not additive; the
    optimiser is the view that may combine them.
    """
    shortfall_by_pair: dict[tuple[str, str], int] = {}
    for allocation in allocations:
        if allocation.shortfall > 0:
            pair = (allocation.demand.item_kind, allocation.demand.unit)
            shortfall_by_pair[pair] = shortfall_by_pair.get(pair, 0) + allocation.shortfall
    ranked: dict[tuple[str, str], list[Payload]] = {}
    for candidate in _candidates(session, item_code, set(shortfall_by_pair)):
        shortfall = shortfall_by_pair[(candidate.item_kind, candidate.unit)]
        ranked.setdefault((candidate.item_kind, candidate.unit), []).append(
            {
                "item_code": candidate.item_code,
                "item_kind": candidate.item_kind,
                "unit": candidate.unit,
                "stock": candidate.stock,
                "open_required": candidate.open_required,
                "surplus": candidate.surplus,
                "unit_cost_cents": candidate.unit_cost_cents,
                "usable_against_shortfall": min(candidate.surplus, shortfall),
                "covers_shortfall": candidate.surplus >= shortfall,
                "shortfall_after_if_used": max(shortfall - candidate.surplus, 0),
            }
        )
    rows: list[Payload] = []
    for pair in sorted(ranked):
        group = sorted(
            ranked[pair], key=lambda row: (-int(str(row["surplus"])), str(row["item_code"]))
        )
        for rank, row in enumerate(group, start=1):
            rows.append({"rank": rank, **row})
    return rows


def trim_queue(
    session: Session,
    *,
    item_code: object,
    incoming: int = 0,
    optimise: bool = False,
    shortage_penalty_cents: int = 0,
    substitution_premium_cents: int = 0,
    incoming_lead_days: int = 0,
    substitution_lead_days: int = 0,
    as_of: date | None = None,
) -> BoardResult:
    """Allocate one trim item's stock to open orders by ship date.

    ``--incoming`` simulates a stated arrival in the demand unit:
    the simulation block names the orders it would unblock and those
    still short, and writes nothing. ``--optimise`` adds the
    multi-order plan minimising shortage penalty plus source cost;
    its terms are stated arguments, never silently ignored, and a
    zero penalty refuses because the objective would be degenerate.
    """
    code = v.require_code(item_code, "item_code")
    incoming = v.nonnegative_int(incoming, "incoming")
    if not isinstance(optimise, bool):
        fail("bad_boolean", "optimise must be a switch", field="optimise")
    penalty = v.nonnegative_int(shortage_penalty_cents, "shortage_penalty_cents")
    premium = v.nonnegative_int(substitution_premium_cents, "substitution_premium_cents")
    incoming_lead = v.nonnegative_int(incoming_lead_days, "incoming_lead_days", high=3650)
    substitution_lead = v.nonnegative_int(
        substitution_lead_days, "substitution_lead_days", high=3650
    )
    if not optimise and (penalty or premium or incoming_lead or substitution_lead):
        fail(
            "optimisation_terms_without_optimise",
            "shortage penalty, substitution premium and lead days apply only with --optimise",
        )
    if optimise and penalty == 0:
        fail(
            "optimisation_needs_penalty",
            "--optimise needs a positive --shortage-penalty-cents:"
            " at zero every covered unit only adds cost",
        )
    demands = _demand(session, (code,))
    stock_by_unit = _stock_by_unit(session, (code,))
    stock = _allocatable_stock(demands, stock_by_unit, code)
    if not demands and stock == 0:
        refuse("unknown_trim_item", f"no open demand or stock for trim item {code}", item_code=code)
    allocations = allocate_demands(demands, stock_by_unit)
    total_shortfall = sum(item.shortfall for item in allocations)
    payload: Payload = {
        "item_code": code,
        "stock": stock,
        "stock_by_unit": _stock_breakdown(stock_by_unit, code),
        "open_orders": len(allocations),
        "total_required": sum(item.demand.required for item in allocations),
        "total_shortfall": total_shortfall,
        "priority_rule": PRIORITY_RULE,
        "rows": [item.public() for item in allocations],
        "shortage_by_item": shortage_by_item(allocations, stock_by_unit),
        "fairness": fairness(allocations),
        "substitutions": _substitutions(session, code, allocations),
        "simulation": simulation(demands, stock_by_unit, allocations, code, incoming, stock),
    }
    if optimise:
        terms = Terms(
            as_of=as_of or date.today(),
            incoming=incoming,
            shortage_penalty_cents=penalty,
            substitution_premium_cents=premium,
            incoming_lead_days=incoming_lead,
            substitution_lead_days=substitution_lead,
            baseline_shortfall=total_shortfall,
        )
        # Candidates for every demanded pair, not only short ones: a
        # substitution may cover a covered kind and free own stock
        # for a short kind sharing the pool.
        pairs = {(demand.item_kind, demand.unit) for demand in demands}
        candidates = _candidates(session, code, pairs) if total_shortfall else []
        payload["optimisation"] = optimised_payload(code, demands, stock_by_unit, candidates, terms)
    return ("shortage" if total_shortfall else "covered"), payload


def order_trim_position(session: Session, po_id: int) -> BoardResult:
    """Where one order stands in every trim queue its style demands."""
    order_trim_order = fetch_record(session, "purchase-order", po_id)
    items = session.fetchall(
        "SELECT item_code, item_kind, unit FROM bom_lines"
        " WHERE style_id = ? AND item_kind != 'fabric' ORDER BY item_code",
        (row_int(order_trim_order, "style_id"),),
    )
    # One demand query and one stock query for every item the style
    # demands, however many queues this order stands in.
    item_codes = tuple(sorted({str(item["item_code"]) for item in items}))
    demands = _demand(session, item_codes)
    stock_by_unit = _stock_by_unit(session, item_codes)
    allocations = allocate_demands(demands, stock_by_unit)
    queues: dict[str, list[Allocation]] = {}
    for allocation in allocations:
        queues.setdefault(allocation.demand.item_code, []).append(allocation)
    order_trim_rows: list[Payload] = []
    shortage_rows: list[Payload] = []
    shortfall_total = 0
    for item in items:
        code = str(item["item_code"])
        queue = queues.get(code, [])
        position = next(
            (
                index
                for index, order_trim_entry in enumerate(queue)
                if order_trim_entry.demand.po_id == po_id
            ),
            None,
        )
        mine = queue[position] if position is not None else None
        shortfall = mine.shortfall if mine else 0
        shortfall_total += shortfall
        row: Payload = {
            "item_code": item["item_code"],
            "item_kind": item["item_kind"],
            "unit": item["unit"],
            "stock": _allocatable_stock(demands, stock_by_unit, code),
            "orders_ahead": position if position is not None else 0,
            "required": mine.demand.required if mine else 0,
            "allocated": mine.allocated if mine else 0,
            "shortfall": shortfall,
            "state": mine.state if mine else "not_open",
        }
        order_trim_rows.append(row)
        if shortfall > 0:
            shortage_rows.append(
                {
                    "item_code": code,
                    "item_kind": item["item_kind"],
                    "unit": item["unit"],
                    "required": row["required"],
                    "allocated": row["allocated"],
                    "shortfall": shortfall,
                    "orders_ahead": row["orders_ahead"],
                    "state": row["state"],
                }
            )
    return ("shortage" if shortfall_total else "covered"), {
        "purchase_order": order_trim_order["code"],
        "status": order_trim_order["status"],
        "priority_rule": PRIORITY_RULE,
        "items": order_trim_rows,
        "shortage_by_item": shortage_rows,
        "blocked_by": [row["item_code"] for row in shortage_rows],
        "total_shortfall": shortfall_total,
    }


def trim_reorder(session: Session) -> BoardResult:
    """Trim items whose open demand exceeds stock, priced to reorder."""
    items = session.fetchall(
        "SELECT DISTINCT b.item_code FROM bom_lines b"
        " JOIN purchase_orders po ON po.style_id = b.style_id"
        " WHERE b.item_kind != 'fabric'"
        " AND po.status IN ('confirmed', 'in_production') ORDER BY b.item_code"
    )
    item_codes = tuple(str(item["item_code"]) for item in items)
    demands = _demand(session, item_codes)
    stock_by_unit = _stock_by_unit(session, item_codes)
    queues: dict[str, list[Allocation]] = {}
    for allocation in allocate_demands(demands, stock_by_unit):
        queues.setdefault(allocation.demand.item_code, []).append(allocation)
    trim_reorder_rows: list[Payload] = []
    total_cost = 0
    for code in item_codes:
        queue = queues.get(code, [])
        if not queue:
            continue
        total_required = sum(entry.demand.required for entry in queue)
        # The purchase need is the summed shortfall, not required
        # minus stock: a surplus held in one unit must not net
        # against a shortage stated in another.
        suggested = sum(entry.shortfall for entry in queue)
        if suggested == 0:
            continue
        # Priced per short order at its own BOM unit cost, so orders
        # whose lines price the item differently stay exact.
        estimated = sum(entry.shortfall * entry.demand.unit_cost_cents for entry in queue)
        total_cost += estimated
        trim_reorder_rows.append(
            {
                "item_code": code,
                "unit": queue[0].demand.unit,
                "stock": _allocatable_stock(demands, stock_by_unit, code),
                "open_demand": total_required,
                "suggested_order_qty": suggested,
                "unit_cost_cents": queue[0].demand.unit_cost_cents,
                "estimated_cost_cents": estimated,
                "orders_affected": sum(1 for entry in queue if entry.shortfall > 0),
                "short_orders": [
                    {
                        "purchase_order": entry.demand.purchase_order,
                        "ship_date": entry.demand.ship_date,
                        "shortfall": entry.shortfall,
                        "unit": entry.demand.unit,
                    }
                    for entry in queue
                    if entry.shortfall > 0
                ],
            }
        )
    return ("reorder_needed" if trim_reorder_rows else "stock_covers_demand"), {
        "items_to_reorder": len(trim_reorder_rows),
        "estimated_total_cents": total_cost,
        "priority_rule": PRIORITY_RULE,
        "rows": trim_reorder_rows,
    }
