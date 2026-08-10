"""Trim allocation model and multi-order optimisation plan.

The queue model lives here beside the optimiser so both answer from
one definition of an allocation. The optimiser is a simulation: it
spreads own stock, a stated incoming arrival and substitution
surplus across competing orders minimising shortage penalty plus
source cost in exact cents, solved as a min-cost flow.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from stitchledger.errors import fail
from stitchledger.render import Payload

# The priority rule the demand query already implements
# (report_types.ORDER_BY_SHIP_DATE): earliest ship date is served
# first, and the order code breaks a same-day tie so the queue is
# deterministic rather than insertion-ordered.
PRIORITY_RULE = "earliest ship_date first; ties by purchase_order code"


@dataclass(frozen=True)
class Demand:
    po_id: int
    purchase_order: str
    ship_date: str
    item_code: str
    item_kind: str
    required: int
    unit: str
    unit_cost_cents: int


@dataclass(frozen=True)
class Allocation:
    demand: Demand
    allocated: int

    @property
    def shortfall(self) -> int:
        return self.demand.required - self.allocated

    @property
    def state(self) -> str:
        if self.shortfall == 0:
            return "covered"
        return "partial" if self.allocated else "uncovered"

    def public(self) -> Payload:
        return {
            "purchase_order": self.demand.purchase_order,
            "ship_date": self.demand.ship_date,
            "required": self.demand.required,
            "unit": self.demand.unit,
            "unit_cost_cents": self.demand.unit_cost_cents,
            "allocated": self.allocated,
            "shortfall": self.shortfall,
            "state": self.state,
        }


def allocate_demands(
    demands: list[Demand],
    stock_by_unit: dict[tuple[str, str], int],
    extra: dict[tuple[str, str], int] | None = None,
) -> list[Allocation]:
    """Serve demands in queue order from their (item, unit) pool.

    Pure: the same function answers the real queue and the incoming
    simulation (``extra``), so a simulation can never drift from the
    allocation it questions.
    """
    remaining = dict(stock_by_unit)
    for pool, quantity in (extra or {}).items():
        remaining[pool] = remaining.get(pool, 0) + quantity
    allocations: list[Allocation] = []
    for demand in demands:
        pool = (demand.item_code, demand.unit)
        allocated = min(demand.required, remaining.get(pool, 0))
        remaining[pool] = remaining.get(pool, 0) - allocated
        allocations.append(Allocation(demand=demand, allocated=allocated))
    return allocations


def shortage_by_item(
    allocations: list[Allocation], stock_by_unit: dict[tuple[str, str], int]
) -> list[Payload]:
    """Shortage stated per (item, kind, unit), short orders named."""
    groups: dict[tuple[str, str, str], list[Allocation]] = {}
    for allocation in allocations:
        key = (allocation.demand.item_code, allocation.demand.item_kind, allocation.demand.unit)
        groups.setdefault(key, []).append(allocation)
    rows: list[Payload] = []
    for (item_code, item_kind, unit), group in sorted(groups.items()):
        rows.append(
            {
                "item_code": item_code,
                "item_kind": item_kind,
                "unit": unit,
                "stock": stock_by_unit.get((item_code, unit), 0),
                "total_required": sum(item.demand.required for item in group),
                "total_allocated": sum(item.allocated for item in group),
                "total_shortfall": sum(item.shortfall for item in group),
                "short_orders": [
                    {
                        "purchase_order": item.demand.purchase_order,
                        "ship_date": item.demand.ship_date,
                        "shortfall": item.shortfall,
                    }
                    for item in group
                    if item.shortfall > 0
                ],
            }
        )
    return rows


def simulation(
    demands: list[Demand],
    stock_by_unit: dict[tuple[str, str], int],
    allocations: list[Allocation],
    item_code: str,
    incoming: int,
    stock: int,
) -> Payload:
    """Which orders a stated arrival unblocks; writes nothing."""
    units = sorted({demand.unit for demand in demands})
    if incoming and len(units) > 1:
        # One quantity cannot be split across units it does not name;
        # guessing a unit would state an exact-looking wrong answer.
        fail(
            "ambiguous_incoming_unit",
            f"open demand for {item_code} is stated in {', '.join(units)};"
            " an incoming quantity names no unit",
            item_code=item_code,
            units=units,
        )
    unit = units[0] if units else None
    extra = {(item_code, unit): incoming} if incoming and unit else {}
    simulated = allocate_demands(demands, stock_by_unit, extra)
    unblocked = [
        {
            "purchase_order": after.demand.purchase_order,
            "ship_date": after.demand.ship_date,
            "required": after.demand.required,
            "allocated_before": before.allocated,
            "allocated_after": after.allocated,
            "shortfall_before": before.shortfall,
        }
        for before, after in zip(allocations, simulated, strict=True)
        if before.shortfall > 0 and after.shortfall == 0
    ]
    still_short = [
        {
            "purchase_order": after.demand.purchase_order,
            "ship_date": after.demand.ship_date,
            "required": after.demand.required,
            "allocated_after": after.allocated,
            "shortfall_after": after.shortfall,
            "unit": after.demand.unit,
            "state": after.state,
        }
        for after in simulated
        if after.shortfall > 0
    ]
    total_shortfall_after = sum(item.shortfall for item in simulated)
    return {
        "simulated": bool(incoming),
        "incoming": incoming,
        "unit": unit,
        "stock_after_incoming": stock + incoming,
        "simulated_verdict": "shortage" if total_shortfall_after else "covered",
        "total_shortfall_after": total_shortfall_after,
        "unblocked_orders": [row["purchase_order"] for row in unblocked],
        "unblocked": unblocked,
        "still_short": still_short,
        "rows": [item.public() for item in simulated],
    }


@dataclass(frozen=True)
class Source:
    """One pool the optimiser may draw on, priced per unit in cents.

    ``unit_cost_cents`` is ``None`` only for incoming, priced at each
    served order's BOM cost. ``available`` is ``None`` only for
    on-hand stock, which serves even an overdue order; a dated
    source serves only orders shipping on or after it lands.
    """

    key: str
    kind: str
    item_code: str
    unit: str
    capacity: int
    unit_cost_cents: int | None = 0
    available: date | None = None
    item_kind: str | None = None

    def eligible(self, demand: Demand) -> bool:
        if demand.unit != self.unit:
            return False
        if self.item_kind is not None and demand.item_kind != self.item_kind:
            return False
        return self.available is None or self.available <= date.fromisoformat(demand.ship_date)

    def cost_for(self, demand: Demand) -> int:
        return demand.unit_cost_cents if self.unit_cost_cents is None else self.unit_cost_cents


@dataclass(frozen=True)
class Plan:
    """The optimal flows: ``(source, demand)`` quantities and shortage."""

    flows: tuple[tuple[int, int, int], ...]
    shortage: tuple[int, ...]
    source_cost_cents: int
    shortage_cost_cents: int

    @property
    def objective_cents(self) -> int:
        return self.source_cost_cents + self.shortage_cost_cents

    @property
    def total_shortfall(self) -> int:
        return sum(self.shortage)


@dataclass
class _Edge:
    to: int
    rev: int
    cap: int
    cost: tuple[int, int]


def optimise_plan(
    demands: list[Demand], sources: list[Source], shortage_penalty_cents: int
) -> Plan:
    """Exact minimum of shortage penalty plus source cost, in cents.

    Min-cost flow: each required unit is drawn from an eligible
    source or left short at the penalty, so covering an order is
    refused when it costs more than its shortage. Costs are pairs
    (cents, tie-break); among equal optima shortage stays on the
    latest-shipping orders; earlier sources serve earlier orders.
    """
    total = sum(demand.required for demand in demands)
    source0, demand0 = 1, 1 + len(sources)
    sink = demand0 + len(demands)
    graph: list[list[_Edge]] = [[] for _ in range(sink + 1)]

    def add(u: int, v: int, cap: int, cost: tuple[int, int]) -> _Edge:
        graph[u].append(_Edge(v, len(graph[v]), cap, cost))
        graph[v].append(_Edge(u, len(graph[u]) - 1, 0, (-cost[0], -cost[1])))
        return graph[u][-1]

    # Tie-break scale: one shortage weight beats all source points.
    scale = total * (len(sources) * len(demands) + 1) + 1
    watched: list[tuple[int, int, _Edge, int]] = []
    for index, source in enumerate(sources):
        add(0, source0 + index, source.capacity, (0, 0))
        for order, demand in enumerate(demands):
            if source.eligible(demand):
                edge = add(
                    source0 + index,
                    demand0 + order,
                    demand.required,
                    (source.cost_for(demand), index * (len(demands) - order)),
                )
                watched.append((index, order, edge, demand.required))
    shortage_edges: list[tuple[_Edge, int]] = []
    for order, demand in enumerate(demands):
        add(demand0 + order, sink, demand.required, (0, 0))
        # Exponential weights: shortage lexicographically latest first
        # (linear past 256 orders; the cents objective stays exact).
        weight = 1 << (len(demands) - 1 - order) if len(demands) <= 256 else len(demands) - order
        edge = add(0, demand0 + order, demand.required, (shortage_penalty_cents, weight * scale))
        shortage_edges.append((edge, demand.required))

    sent = 0
    while sent < total:
        dist: list[tuple[int, int] | None] = [None] * len(graph)
        prev: list[tuple[int, int] | None] = [None] * len(graph)
        dist[0] = (0, 0)
        for _ in range(len(graph)):
            relaxed = False
            for node, edges in enumerate(graph):
                reached = dist[node]
                if reached is None:
                    continue
                for at, edge in enumerate(edges):
                    if edge.cap <= 0:
                        continue
                    offer = (reached[0] + edge.cost[0], reached[1] + edge.cost[1])
                    known = dist[edge.to]
                    if known is None or offer < known:
                        dist[edge.to], prev[edge.to], relaxed = offer, (node, at), True
            if not relaxed:
                break
        if dist[sink] is None:  # shortage edges always complete the flow
            fail("optimisation_infeasible", "no allocation completes the trim plan")
        push, node = total - sent, sink
        while node != 0:
            back, at = prev[node]  # type: ignore[misc]
            push = min(push, graph[back][at].cap)
            node = back
        node = sink
        while node != 0:
            back, at = prev[node]  # type: ignore[misc]
            edge = graph[back][at]
            edge.cap -= push
            graph[node][edge.rev].cap += push
            node = back
        sent += push

    flows = tuple(
        (source, order, cap - edge.cap) for source, order, edge, cap in watched if cap > edge.cap
    )
    shortage = tuple(cap - edge.cap for edge, cap in shortage_edges)
    return Plan(
        flows=flows,
        shortage=shortage,
        source_cost_cents=sum(
            qty * sources[source].cost_for(demands[order]) for source, order, qty in flows
        ),
        shortage_cost_cents=sum(shortage) * shortage_penalty_cents,
    )


@dataclass(frozen=True)
class Terms:
    """The stated simulation terms beside the plan they produced."""

    as_of: date
    incoming: int
    shortage_penalty_cents: int
    substitution_premium_cents: int
    incoming_lead_days: int
    substitution_lead_days: int
    baseline_shortfall: int


def optimisation_payload(
    demands: list[Demand], sources: list[Source], plan: Plan, terms: Terms
) -> Payload:
    """Plan per order and source, beside the real-queue baseline.

    The optimiser can always replicate the baseline, so the saving
    against it is never negative.
    """
    used = [0] * len(sources)
    spent = [0] * len(sources)
    rows: list[Payload] = []
    for order, demand in enumerate(demands):
        drawn: list[Payload] = []
        for source, at, qty in plan.flows:
            if at != order:
                continue
            unit_cost = sources[source].cost_for(demand)
            used[source] += qty
            spent[source] += qty * unit_cost
            drawn.append(
                {
                    "source": sources[source].key,
                    "item_code": sources[source].item_code,
                    "quantity": qty,
                    "unit_cost_cents": unit_cost,
                    "cost_cents": qty * unit_cost,
                }
            )
        allocated = demand.required - plan.shortage[order]
        rows.append(
            {
                "purchase_order": demand.purchase_order,
                "ship_date": demand.ship_date,
                "item_kind": demand.item_kind,
                "unit": demand.unit,
                "required": demand.required,
                "allocated": allocated,
                "shortfall": plan.shortage[order],
                "state": Allocation(demand, allocated).state,
                "sources": drawn,
                "source_cost_cents": sum(int(str(row["cost_cents"])) for row in drawn),
                "shortage_cost_cents": plan.shortage[order] * terms.shortage_penalty_cents,
            }
        )
    baseline = terms.baseline_shortfall * terms.shortage_penalty_cents
    return {
        "simulated": True,
        "simulation_only": True,
        "objective": "minimise shortage_penalty_cents * shortfall + source_cost_cents",
        "as_of": terms.as_of.isoformat(),
        "incoming": terms.incoming,
        "shortage_penalty_cents": terms.shortage_penalty_cents,
        "substitution_premium_cents": terms.substitution_premium_cents,
        "incoming_lead_days": terms.incoming_lead_days,
        "substitution_lead_days": terms.substitution_lead_days,
        "cost_basis": (
            "own stock already held costs 0; incoming is priced at the served "
            "order's BOM unit cost; substitution at the candidate's highest "
            "declared BOM unit cost plus the stated premium; a dated source "
            "serves only orders shipping on or after it lands"
        ),
        "sources": [
            {
                "source": source.key,
                "kind": source.kind,
                "item_code": source.item_code,
                "item_kind": source.item_kind,
                "unit": source.unit,
                "capacity": source.capacity,
                "used": used[index],
                "unused": source.capacity - used[index],
                "unit_cost_cents": source.unit_cost_cents,
                "cost_cents": spent[index],
                "available_date": source.available.isoformat() if source.available else None,
            }
            for index, source in enumerate(sources)
        ],
        "rows": rows,
        "total_required": sum(demand.required for demand in demands),
        "total_allocated": sum(demand.required for demand in demands) - plan.total_shortfall,
        "total_shortfall": plan.total_shortfall,
        "source_cost_cents": plan.source_cost_cents,
        "shortage_cost_cents": plan.shortage_cost_cents,
        "objective_cents": plan.objective_cents,
        "baseline_shortfall": terms.baseline_shortfall,
        "baseline_objective_cents": baseline,
        "saving_cents": baseline - plan.objective_cents,
        "optimised_verdict": "shortage" if plan.total_shortfall else "covered",
    }


@dataclass(frozen=True)
class Candidate:
    """A substitution item whose surplus shortchanges no own order."""

    item_code: str
    item_kind: str
    unit: str
    stock: int
    open_required: int
    unit_cost_cents: int

    @property
    def surplus(self) -> int:
        return self.stock - self.open_required


def optimised_payload(
    code: str,
    demands: list[Demand],
    stock_by_unit: dict[tuple[str, str], int],
    candidates: list[Candidate],
    terms: Terms,
) -> Payload:
    """Sources in tie-break order -- own, incoming, substitution -- and plan."""
    sources = [
        Source(f"own_stock:{unit}", "own_stock", code, unit, stock_by_unit.get((code, unit), 0))
        for unit in sorted({demand.unit for demand in demands})
    ]
    if terms.incoming:
        units = sorted({demand.unit for demand in demands})
        if len(units) > 1:
            fail(
                "ambiguous_incoming_unit",
                f"open demand for {code} is stated in {', '.join(units)};"
                " an incoming quantity names no unit",
                item_code=code,
                units=units,
            )
        if units:
            landed = terms.as_of + timedelta(days=terms.incoming_lead_days)
            sources.append(
                Source("incoming", "incoming", code, units[0], terms.incoming, None, landed)
            )
    landed = terms.as_of + timedelta(days=terms.substitution_lead_days)
    for candidate in sorted(
        candidates, key=lambda c: (c.unit_cost_cents, c.item_code, c.item_kind, c.unit)
    ):
        cost = candidate.unit_cost_cents + terms.substitution_premium_cents
        sources.append(
            Source(
                f"substitution:{candidate.item_code}",
                "substitution",
                candidate.item_code,
                candidate.unit,
                candidate.surplus,
                cost,
                landed,
                candidate.item_kind,
            )
        )
    plan = optimise_plan(demands, sources, terms.shortage_penalty_cents)
    return optimisation_payload(demands, sources, plan, terms)
