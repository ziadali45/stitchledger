"""Carbon reduction plan: emissions by source, abatement by cost.

Utility cost totals what the meters billed. The carbon plan asks
the reduction question over the same recorded readings: how much
CO2e does each source emit, and which stated abatement options
close a stated target cheapest per kilogram?

Emission factors are stated, never assumed: ``factors`` names
kilograms of CO2e per metered unit per utility kind
(``"electricity:0.5,gas:2"``). A kind with readings but no factor
is named as unfactored and excluded from every total -- reported,
never silently counted as zero-carbon, and never given an invented
factor. A factor of zero is a stated claim (renewable supply) and
counts as factored. Readings are the utility-cost window: recorded,
dated after ``as_of - days`` and on or before ``as_of``. Window
emissions are annualised exactly (``window * 365 / days``) so a
30-day window and a 365-day window answer the same annual question;
both figures are reported.

Abatement options are stated as
``name:kind:reduction_pct:cost_cents[:annual_saving_cents]``: the
share of that source's annual emissions the option removes, its
capital cost, and the saving it returns each year. Cost
effectiveness is net cost over the stated lifetime --
``(cost - saving * lifetime_years) / (annual_kg * lifetime_years)``
cents per kilogram -- so an option that pays for itself ranks
before one that merely costs little, and a negative figure says so.
Ranking, target and budget arithmetic are exact rationals built
from the stated Decimals: two options whose rounded cents-per-kg
tie still rank by their true value, and display rounding (half-up,
stated places) never decides selection.

Selection is greedy in cost-effectiveness order (ties by name)
until the target -- a reduction percentage of annual factored
emissions, or a stated ``target_kg`` -- is met. An option's
marginal abatement is capped at its source's remaining emissions,
so two 80% options on one source abate 80% then 20%, never 160%.
``budget_cents`` (0 = no cap) caps gross capital cost; an option
that does not fit is skipped and cheaper later options are still
considered. Every option answers with a status -- selected,
not_needed, skipped_budget, skipped_exhausted or
skipped_no_emissions -- so nothing stated disappears from the plan.
Nothing is written.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

from stitchledger import validate as v
from stitchledger.domain_supply_boards import utility_cost_board
from stitchledger.errors import refuse
from stitchledger.render import Payload, board_payload
from stitchledger.store import Session, row_decimal, row_int

KINDS = ("electricity", "water", "gas", "diesel")
_NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]*\Z")

_CARBON_DEFAULTS: dict[str, object] = {
    "factors": "",
    "options": "",
    "target_reduction_pct": "30",
    "target_kg": "",
    "budget_cents": 0,
    "lifetime_years": 5,
}


def _text(value: Fraction, places: str) -> str:
    """Exact rational as display text, half-up at stated places."""
    scaled = Fraction(Decimal(places))
    units = value / scaled
    # Half-up on the exact value: floor(x + 1/2) for either sign is
    # half-up only for positives, so round the magnitude and re-sign.
    magnitude = abs(units)
    whole = magnitude.numerator // magnitude.denominator
    if magnitude - whole >= Fraction(1, 2):
        whole += 1
    rounded = Decimal(whole) * Decimal(places)
    return str(-rounded if units < 0 else rounded)


def _factors(spec: str) -> dict[str, Fraction]:
    """Stated kg CO2e per metered unit, per utility kind."""
    factors: dict[str, Fraction] = {}
    if not spec.strip():
        return factors
    for entry in spec.split(","):
        kind, sep, value = entry.strip().partition(":")
        if not sep or kind not in KINDS or kind in factors:
            refuse(
                "bad_requirement",
                f"factor entry {entry!r} must name one utility kind once, as kind:kg_per_unit",
                entry=entry,
            )
        factor = v.decimal_range(value.strip(), f"factors[{kind}]", "0", "1000000", allow_zero=True)
        factors[kind] = Fraction(factor)
    return factors


@dataclass(frozen=True)
class _Option:
    name: str
    kind: str
    reduction_pct: Fraction
    cost_cents: int
    annual_saving_cents: int


def _options(spec: str) -> list[_Option]:
    """Stated abatement options, each name and source checked."""
    options: list[_Option] = []
    if not spec.strip():
        return options
    seen: set[str] = set()
    for entry in spec.split(","):
        parts = [part.strip() for part in entry.strip().split(":")]
        if len(parts) not in (4, 5) or not _NAME_RE.match(parts[0]) or parts[1] not in KINDS:
            refuse(
                "bad_requirement",
                f"option entry {entry!r} must be"
                " name:kind:reduction_pct:cost_cents[:annual_saving_cents]",
                entry=entry,
            )
        name, kind = parts[0], parts[1]
        if name in seen:
            refuse("bad_requirement", f"option {name!r} is stated twice", entry=entry)
        seen.add(name)
        pct = v.decimal_range(parts[2], f"options[{name}].reduction_pct", "0", "100")
        cost = v.require_range(
            v.parse_int(parts[3], f"options[{name}].cost_cents"),
            f"options[{name}].cost_cents",
            0,
            10**12,
        )
        saving = (
            v.require_range(
                v.parse_int(parts[4], f"options[{name}].annual_saving_cents"),
                f"options[{name}].annual_saving_cents",
                0,
                10**12,
            )
            if len(parts) == 5
            else 0
        )
        options.append(_Option(name, kind, Fraction(pct), cost, saving))
    return options


def carbon_plan(
    session: Session,
    *,
    as_of: date,
    days: int = 30,
    factors: str = "",
    options: str = "",
    target_reduction_pct: str = "30",
    target_kg: str = "",
    budget_cents: int = 0,
    lifetime_years: int = 5,
) -> Payload:
    """Emissions by source and the cheapest abatement closing target."""
    window = v.require_range(v.parse_int(days, "days"), "days", 1, 366)
    budget = v.require_range(v.parse_int(budget_cents, "budget_cents"), "budget_cents", 0, 10**12)
    lifetime = v.require_range(
        v.parse_int(lifetime_years, "lifetime_years"), "lifetime_years", 1, 50
    )
    if (
        target_kg.strip()
        and target_reduction_pct.strip() != _CARBON_DEFAULTS["target_reduction_pct"]
    ):
        refuse(
            "bad_requirement",
            "state target_kg or target_reduction_pct, not both",
            parameters=["target_kg", "target_reduction_pct"],
        )
    stated_kg = (
        Fraction(v.decimal_range(target_kg, "target_kg", "0", "1000000000", allow_zero=True))
        if target_kg.strip()
        else None
    )
    target_pct = Fraction(
        v.decimal_range(target_reduction_pct, "target_reduction_pct", "0", "100", allow_zero=True)
    )
    factor_by_kind = _factors(factors)
    stated_options = _options(options)

    rows = session.fetchall(
        "SELECT m.kind AS utility_kind, m.unit, COUNT(*) AS readings,"
        " COUNT(DISTINCT m.id) AS meters,"
        " COALESCE(dec_sum(r.consumption), '0') AS consumption,"
        " COALESCE(SUM(r.cost_cents), 0) AS cost_cents"
        " FROM meter_readings r JOIN utility_meters m ON m.id = r.meter_id"
        " WHERE r.status = 'recorded' AND r.reading_date > ? AND r.reading_date <= ?"
        " GROUP BY m.kind, m.unit ORDER BY m.kind, m.unit",
        ((as_of - timedelta(days=window)).isoformat(), as_of.isoformat()),
    )

    # Annualised emissions per kind, exact; unfactored kinds named.
    annual_by_kind: dict[str, Fraction] = {}
    window_by_kind: dict[str, Fraction] = {}
    source_rows: list[Payload] = []
    unfactored: list[str] = []
    total_readings = 0
    for row in rows:
        kind, unit = str(row["utility_kind"]), str(row["unit"])
        consumption = row_decimal(row, "consumption")
        total_readings += row_int(row, "readings")
        factor = factor_by_kind.get(kind)
        if factor is None:
            if kind not in unfactored:
                unfactored.append(kind)
            window_kg = annual_kg = None
        else:
            window_kg = Fraction(consumption) * factor
            annual_kg = window_kg * 365 / window
            window_by_kind[kind] = window_by_kind.get(kind, Fraction(0)) + window_kg
            annual_by_kind[kind] = annual_by_kind.get(kind, Fraction(0)) + annual_kg
        source_rows.append(
            {
                "utility_kind": kind,
                "unit": unit,
                "meters": row_int(row, "meters"),
                "readings": row_int(row, "readings"),
                "consumption": str(v.quantize(consumption, "0.0001")),
                "cost_cents": row_int(row, "cost_cents"),
                "factor_kg_per_unit": _text(factor, "0.000001") if factor is not None else None,
                "window_kg_co2e": _text(window_kg, "0.001") if window_kg is not None else None,
                "annual_kg_co2e": _text(annual_kg, "0.001") if annual_kg is not None else None,
            }
        )
    for entry in source_rows:
        kind = str(entry["utility_kind"])
        annual = annual_by_kind.get(kind)
        entry["source_annual_kg_co2e"] = _text(annual, "0.001") if annual is not None else None
    source_rows.sort(
        key=lambda entry: (
            -(annual_by_kind.get(str(entry["utility_kind"]), Fraction(-1))),
            str(entry["utility_kind"]),
            str(entry["unit"]),
        )
    )
    total_annual = sum(annual_by_kind.values(), Fraction(0))
    total_window = sum(window_by_kind.values(), Fraction(0))
    for entry in source_rows:
        kind = str(entry["utility_kind"])
        entry["share_pct"] = (
            _text(annual_by_kind[kind] * 100 / total_annual, "0.01")
            if kind in annual_by_kind and total_annual
            else None
        )

    target = stated_kg if stated_kg is not None else total_annual * target_pct / 100

    # Rank by exact net cents per lifetime kilogram; an option whose
    # source emits nothing (or is unfactored) cannot abate and ranks
    # last by name, stated rather than dropped.
    ranked: list[tuple[Fraction | None, _Option, Fraction]] = []
    for option in stated_options:
        standalone = annual_by_kind.get(option.kind, Fraction(0)) * option.reduction_pct / 100
        net = option.cost_cents - option.annual_saving_cents * lifetime
        per_kg = Fraction(net) / (standalone * lifetime) if standalone else None
        ranked.append((per_kg, option, standalone))
    ranked.sort(key=lambda item: (item[0] is None, item[0] or Fraction(0), item[1].name))

    remaining = dict(annual_by_kind)
    selected_kg = Fraction(0)
    gross_cost = 0
    lifetime_saving = 0
    option_rows: list[Payload] = []
    for per_kg, option, standalone in ranked:
        net = option.cost_cents - option.annual_saving_cents * lifetime
        marginal = min(standalone, remaining.get(option.kind, Fraction(0)))
        if not standalone:
            status, taken = "skipped_no_emissions", Fraction(0)
        elif selected_kg >= target:
            status, taken = "not_needed", Fraction(0)
        elif not marginal:
            status, taken = "skipped_exhausted", Fraction(0)
        elif budget and gross_cost + option.cost_cents > budget:
            status, taken = "skipped_budget", Fraction(0)
        else:
            status, taken = "selected", marginal
            remaining[option.kind] -= marginal
            selected_kg += marginal
            gross_cost += option.cost_cents
            lifetime_saving += option.annual_saving_cents * lifetime
        option_rows.append(
            {
                "option": option.name,
                "utility_kind": option.kind,
                "reduction_pct": _text(option.reduction_pct, "0.01"),
                "standalone_annual_kg": _text(standalone, "0.001"),
                "marginal_annual_kg": _text(taken, "0.001"),
                "cost_cents": option.cost_cents,
                "annual_saving_cents": option.annual_saving_cents,
                "net_cost_cents": net,
                "cost_per_kg_cents": _text(per_kg, "0.0001") if per_kg is not None else None,
                "marginal_cost_per_kg_cents": (
                    _text(Fraction(net) / (taken * lifetime), "0.0001") if taken else None
                ),
                "status": status,
            }
        )

    if not total_annual:
        verdict = "carbon_no_emissions"
    elif selected_kg >= target:
        verdict = "carbon_target_met"
    else:
        verdict = "carbon_target_unmet"
    return board_payload(
        as_of,
        source_rows,
        verdict,
        mode="carbon_plan",
        days=window,
        readings=total_readings,
        sources=len(source_rows),
        unfactored_kinds=sorted(unfactored),
        window_kg_co2e=_text(total_window, "0.001"),
        annual_kg_co2e=_text(total_annual, "0.001"),
        target_kg_co2e=_text(target, "0.001"),
        target_reduction_pct=_text(target_pct, "0.01") if stated_kg is None else None,
        selected_annual_kg=_text(selected_kg, "0.001"),
        shortfall_kg=_text(max(target - selected_kg, Fraction(0)), "0.001"),
        achieved_reduction_pct=(
            _text(selected_kg * 100 / total_annual, "0.01") if total_annual else None
        ),
        remaining_annual_kg=_text(total_annual - selected_kg, "0.001"),
        budget_cents=budget,
        lifetime_years=lifetime,
        gross_cost_cents=gross_cost,
        lifetime_saving_cents=lifetime_saving,
        net_cost_cents=gross_cost - lifetime_saving,
        selected_options=[str(row["option"]) for row in option_rows if row["status"] == "selected"],
        options=option_rows,
    )


def utility_cost_or_carbon(
    session: Session,
    *,
    as_of: date,
    days: int = 30,
    mode: str = "cost",
    factors: str = "",
    options: str = "",
    target_reduction_pct: str = "30",
    target_kg: str = "",
    budget_cents: int = 0,
    lifetime_years: int = 5,
) -> Payload:
    """Utility cost by kind, or the carbon plan in carbon_plan mode.

    The default mode is the utility-cost board unchanged; stating a
    carbon-only parameter there refuses rather than silently
    ignoring it, so a mistyped mode cannot answer the wrong question.
    """
    stated = {
        "factors": factors,
        "options": options,
        "target_reduction_pct": target_reduction_pct,
        "target_kg": target_kg,
        "budget_cents": budget_cents,
        "lifetime_years": lifetime_years,
    }
    if mode == "cost":
        ignored = [name for name, value in stated.items() if value != _CARBON_DEFAULTS[name]]
        if ignored:
            refuse(
                "bad_requirement", f"{', '.join(ignored)} need mode=carbon_plan", parameters=ignored
            )
        return utility_cost_board(session, as_of=as_of, days=days)
    if mode != "carbon_plan":
        refuse("bad_requirement", f"mode must be cost or carbon_plan, got {mode!r}")
    return carbon_plan(
        session,
        as_of=as_of,
        days=days,
        factors=factors,
        options=options,
        target_reduction_pct=target_reduction_pct,
        target_kg=target_kg,
        budget_cents=budget_cents,
        lifetime_years=lifetime_years,
    )


__all__ = ["carbon_plan", "utility_cost_or_carbon"]
