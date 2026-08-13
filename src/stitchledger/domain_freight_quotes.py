"""Freight quote board: quoted lanes against shipment demand.

LC exposure and certificate risk read trade instruments;
freight quotes price the lanes those instruments move on --
quote ageing, lane concentration and expiring rates.

The board also carries a consolidation simulation: stated
shipments are combined into stated container options at minimum
total cost, respecting payload, volume and each shipment's
arrival deadline. The simulation is exact (subset dynamic
programming over at most twelve shipments), prices in integer
cents, and writes nothing -- it answers what a booking would
cost, it does not book.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import combinations
from typing import NoReturn

from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_trade_risk import horizon_date
from stitchledger.errors import fail
from stitchledger.store import Session

# Exact subset DP is exponential; twelve shipments keep the
# simulation instant while covering a realistic consolidation
# call. More than that is a stated refusal, never a heuristic
# silently passed off as the optimum.
_MAX_SHIPMENTS = 12
_MAX_CONTAINER_OPTIONS = 6


@dataclass(frozen=True)
class _ContainerOption:
    """One bookable container type: capacities, price, transit."""

    name: str
    max_kg: Decimal
    max_cbm: Decimal
    cost_cents: int
    transit_days: int


@dataclass(frozen=True)
class _Shipment:
    """One shipment to place: weight, volume, arrival deadline."""

    code: str
    kg: Decimal
    cbm: Decimal
    deadline: date


def _bad_spec(message: str) -> NoReturn:
    fail("bad_consolidate_spec", message, field="consolidate")


def _parse_consolidate(spec: str) -> tuple[list[_ContainerOption], list[_Shipment]]:
    """Parse ``containers=...;shipments=...`` or refuse typed.

    Container rows state ``name:max_kg:max_cbm:cost_cents:transit_days``;
    shipment rows state ``code:kg:cbm:deadline``. Rows separate by
    comma. Every quantity is exact: Decimal weight/volume, integer
    cents, ISO deadline. Duplicate names, blank rows and unknown
    sections refuse rather than being skipped or merged.
    """
    sections: dict[str, str] = {}
    for part in spec.split(";"):
        name, sep, body = part.partition("=")
        name = name.strip()
        if not sep or name not in ("containers", "shipments") or name in sections:
            _bad_spec(
                "consolidate must state containers=...;shipments=... exactly once each"
            )
        sections[name] = body.strip()
    if set(sections) != {"containers", "shipments"}:
        _bad_spec("consolidate must state containers=...;shipments=... exactly once each")

    containers: list[_ContainerOption] = []
    seen: set[str] = set()
    for row in sections["containers"].split(","):
        fields = [field.strip() for field in row.split(":")]
        if len(fields) != 5 or not all(fields):
            _bad_spec(
                f"container row {row!r} must be name:max_kg:max_cbm:cost_cents:transit_days"
            )
        name = v.require_code(fields[0], "consolidate container")
        if name in seen:
            _bad_spec(f"container option {name} is stated twice")
        seen.add(name)
        containers.append(
            _ContainerOption(
                name=name,
                max_kg=v.decimal_range(fields[1], "consolidate max_kg", "0.001", "100000"),
                max_cbm=v.decimal_range(fields[2], "consolidate max_cbm", "0.001", "1000"),
                cost_cents=v.positive_int(
                    fields[3], "consolidate cost_cents", high=1_000_000_000
                ),
                transit_days=v.positive_int(fields[4], "consolidate transit_days", high=365),
            )
        )
    if not 1 <= len(containers) <= _MAX_CONTAINER_OPTIONS:
        _bad_spec(f"consolidate states 1..{_MAX_CONTAINER_OPTIONS} container options")

    shipments: list[_Shipment] = []
    seen = set()
    for row in sections["shipments"].split(","):
        fields = [field.strip() for field in row.split(":")]
        if len(fields) != 4 or not all(fields):
            _bad_spec(f"shipment row {row!r} must be code:kg:cbm:deadline")
        code = v.require_code(fields[0], "consolidate shipment")
        if code in seen:
            _bad_spec(f"shipment {code} is stated twice")
        seen.add(code)
        shipments.append(
            _Shipment(
                code=code,
                kg=v.decimal_range(fields[1], "consolidate kg", "0.001", "100000"),
                cbm=v.decimal_range(fields[2], "consolidate cbm", "0.001", "1000"),
                deadline=v.parse_date(fields[3], "consolidate deadline"),
            )
        )
    if not 1 <= len(shipments) <= _MAX_SHIPMENTS:
        _bad_spec(f"consolidate states 1..{_MAX_SHIPMENTS} shipments for an exact optimum")
    return containers, shipments


def _cheapest_fit(
    options: list[_ContainerOption],
    kg: Decimal,
    cbm: Decimal,
    earliest_deadline: date,
    as_of: date,
) -> _ContainerOption | None:
    """Cheapest option carrying this load and arriving in time.

    Ties break on faster transit, then name, so equal-price plans
    are deterministic rather than declaration-order accidents.
    """
    fitting = [
        option
        for option in options
        if kg <= option.max_kg
        and cbm <= option.max_cbm
        and as_of + timedelta(days=option.transit_days) <= earliest_deadline
    ]
    if not fitting:
        return None
    return min(fitting, key=lambda o: (o.cost_cents, o.transit_days, o.name))


def _consolidation_plan(spec: str, as_of: date) -> dict[str, object]:
    """Exact minimum-cost grouping of shipments into containers.

    Every subset is priced at its cheapest feasible container
    (payload, volume and earliest deadline in the subset all
    binding), then a set-partition DP picks the cheapest cover.
    Ties break on fewer containers, then the lexicographically
    smallest container signature. The separate baseline prices
    each shipment alone in its cheapest feasible container, so
    the saving is exact cents against a real alternative.
    A shipment fitting no option alone makes the whole stated
    problem infeasible: it is named, and no partial plan is
    dressed up as the answer.
    """
    options, shipments = _parse_consolidate(spec)
    ordered = sorted(shipments, key=lambda s: s.code)
    separate: dict[str, _ContainerOption | None] = {
        s.code: _cheapest_fit(options, s.kg, s.cbm, s.deadline, as_of) for s in ordered
    }
    unplaceable = [code for code, option in separate.items() if option is None]
    if unplaceable:
        return {
            "state": "infeasible",
            "as_of": as_of.isoformat(),
            "shipments": len(ordered),
            "unplaceable": unplaceable,
            "containers": [],
            "container_count": 0,
            "total_cost_cents": None,
            "separate_cost_cents": None,
            "saving_cents": None,
        }

    count = len(ordered)
    # Price every non-empty subset once: cheapest feasible option.
    subset_option: dict[int, _ContainerOption] = {}
    for size in range(1, count + 1):
        for members in combinations(range(count), size):
            mask = sum(1 << index for index in members)
            option = _cheapest_fit(
                options,
                sum((ordered[i].kg for i in members), Decimal(0)),
                sum((ordered[i].cbm for i in members), Decimal(0)),
                min(ordered[i].deadline for i in members),
                as_of,
            )
            if option is not None:
                subset_option[mask] = option

    # dp[mask] = (cost, containers, signature, chosen subsets).
    # Anchoring each step on the lowest uncovered shipment keeps
    # every partition considered exactly once.
    full = (1 << count) - 1
    dp: dict[int, tuple[int, int, tuple[str, ...], tuple[int, ...]]] = {0: (0, 0, (), ())}
    for mask in range(full + 1):
        if mask not in dp:
            continue
        remaining = full ^ mask
        if not remaining:
            continue
        anchor = (remaining & -remaining).bit_length() - 1
        others = [i for i in range(count) if remaining >> i & 1 and i != anchor]
        for size in range(len(others) + 1):
            for extra in combinations(others, size):
                subset = (1 << anchor) + sum(1 << i for i in extra)
                option = subset_option.get(subset)
                if option is None:
                    continue
                codes = tuple(sorted(ordered[i].code for i in (anchor, *extra)))
                signature = f"{option.name}:{'/'.join(codes)}"
                cost, boxes, signatures, chosen = dp[mask]
                candidate = (
                    cost + option.cost_cents,
                    boxes + 1,
                    tuple(sorted((*signatures, signature))),
                    (*chosen, subset),
                )
                target = mask | subset
                if target not in dp or candidate[:3] < dp[target][:3]:
                    dp[target] = candidate

    total_cost, _boxes, _signatures, chosen = dp[full]
    separate_cost = sum(
        option.cost_cents for option in separate.values() if option is not None
    )
    containers: list[dict[str, object]] = []
    for subset in chosen:
        load = [ordered[i] for i in range(count) if subset >> i & 1]
        option = subset_option[subset]
        kg = sum((s.kg for s in load), Decimal(0))
        cbm = sum((s.cbm for s in load), Decimal(0))
        earliest = min(s.deadline for s in load)
        arrival = as_of + timedelta(days=option.transit_days)
        containers.append(
            {
                "container": option.name,
                "shipments": [s.code for s in load],
                "weight_kg": str(v.quantize(kg, "0.001")),
                "max_kg": str(v.quantize(option.max_kg, "0.001")),
                "weight_utilisation_pct": str(v.quantize(kg * 100 / option.max_kg)),
                "volume_cbm": str(v.quantize(cbm, "0.001")),
                "max_cbm": str(v.quantize(option.max_cbm, "0.001")),
                "volume_utilisation_pct": str(v.quantize(cbm * 100 / option.max_cbm)),
                "cost_cents": option.cost_cents,
                "transit_days": option.transit_days,
                "arrival_date": arrival.isoformat(),
                "earliest_deadline": earliest.isoformat(),
                "slack_days": (earliest - arrival).days,
            }
        )
    containers.sort(key=lambda row: (str(row["container"]), row["shipments"]))
    saving = separate_cost - total_cost
    return {
        "state": "optimal",
        "as_of": as_of.isoformat(),
        "shipments": count,
        "unplaceable": [],
        "containers": containers,
        "container_count": len(containers),
        "total_cost_cents": total_cost,
        "total_cost_usd": v.format_money(total_cost),
        "separate_cost_cents": separate_cost,
        "saving_cents": saving,
        "saving_pct": v.percent_text(saving, separate_cost),
    }


def _freight_quote_derived(
    session: Session,
    *,
    as_of: date,
    horizon_days: int,
    consolidate: str = "off",
) -> dict[str, object]:
    """Horizon date, stale quotes, and the consolidation simulation.

    ``consolidate=off`` (the default) leaves the board exactly as
    it was; any other value is the stated simulation spec and is
    priced here, in the derive step, so the lane rows and the
    simulation answer in one payload and nothing is written.
    """
    stale_rows = session.fetchall(
        "SELECT code, carrier, origin, destination, method, valid_until"
        " FROM freight_quotes WHERE status = 'active' AND valid_until < ?"
        " ORDER BY valid_until, code",
        (as_of.isoformat(),),
    )
    return {"horizon": horizon_date(as_of, horizon_days).isoformat(),
        "stale_quotes": [dict(row) for row in stale_rows],
        "consolidation": (
            None if consolidate == "off" else _consolidation_plan(consolidate, as_of)
        )}


freight_quote_board = board_row(
    "freight_quote_board",
    "SELECT origin, destination, method, COUNT(*) AS quotes,"
    " COUNT(DISTINCT carrier) AS carriers,"
    " SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active,"
    " SUM(CASE WHEN status = 'active' AND valid_until < ? THEN 1 ELSE 0 END) AS stale,"
    " SUM(CASE WHEN status = 'active' AND valid_until >= ? AND valid_until <= ?"
    "   THEN 1 ELSE 0 END) AS expiring_soon,"
    " SUM(CASE WHEN status = 'expired' THEN 1 ELSE 0 END) AS expired,"
    " MIN(CASE WHEN status = 'active' AND valid_until >= ?"
    "   THEN rate_cents_per_cbm END) AS min_live_rate_cents,"
    " MAX(CASE WHEN status = 'active' AND valid_until >= ?"
    "   THEN rate_cents_per_cbm END) AS max_live_rate_cents,"
    " MIN(CASE WHEN status = 'active' AND valid_until >= ?"
    "   THEN transit_days END) AS fastest_live_transit_days"
    " FROM freight_quotes WHERE status != 'withdrawn'"
    " GROUP BY origin, destination, method ORDER BY origin, destination, method",
    "origin; destination; method; quotes; carriers; active; stale; expiring_soon; expired;"
    " min_live_rate_cents; max_live_rate_cents; fastest_live_transit_days;"
    " state='stale_present' if stale else 'expiring_soon' if expiring_soon"
    " else 'current' if min_live_rate_cents is not None else 'no_live_quote'",
    "'stale_quotes_present' if n_where('state', 'stale_present')"
    " else 'lane_without_live_quote' if n_where('state', 'no_live_quote')"
    " else 'expiring_soon' if n_where('state', 'expiring_soon')"
    " else 'quotes_current' if entries else 'no_quotes'",
    "horizon_days=horizon_days; lanes=len(entries); stale_quotes=stale_quotes;"
    " consolidation=consolidation",
    params=("as_of", "as_of", "horizon", "as_of", "as_of", "as_of"),
    board_params="horizon_days:int=14:0..365; consolidate:str=off",
    derive_fn=_freight_quote_derived,
    doc="""Freight quote freshness and rate spread by lane.

    A quote still marked active whose validity has passed is stale
    paper: booking against it invites a requote at the cutoff. Lanes
    group origin, destination and method, with the rate spread and
    fastest transit a planner can actually choose between.

    --consolidate simulates combining shipments into containers at
    minimum total cost under payload, volume and arrival-deadline
    constraints, writing nothing. Its value states both sides:
    containers=name:max_kg:max_cbm:cost_cents:transit_days,... and
    shipments=code:kg:cbm:deadline,... separated by a semicolon.
    The optimum is exact for up to twelve shipments; the payload
    names each container's load, utilisation, arrival and slack,
    plus the exact-cent saving against shipping each alone.
    """,
)
