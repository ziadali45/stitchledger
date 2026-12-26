"""Fabric test verdicts, shade-lot allocation and remnant reuse.

A fabric test verdict is derived from kind, result and limit in one
place: shrinkage/formaldehyde/ph-style ceilings pass at or below the
limit, colourfastness grades pass at or above it. Shade allocation
plans which inspected rolls cover a requirement without mixing shade
lots inside one allocation unless the caller explicitly allows it, and
never plans more than each roll's free inspected metres. Its
allocation mode is a simulation only: it proposes which rolls to take
from and why, and writes nothing -- reserving fabric stays with the
reservation create path, which re-checks free metres in its own
transaction.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_analysis_common import refuse_bad_requirement, require_mode
from stitchledger.domain_remnants import remnant_stock, return_remnant, shade_risk
from stitchledger.errors import bad_transition
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int

# Kinds where a higher result is better (grade scales); the rest are
# ceilings where lower is better.
HIGHER_IS_BETTER = frozenset({"colourfastness"})

# Roll statuses whose free inspected metres may be planned against;
# the same pair the reservation writer accepts.
_PLANNABLE = frozenset({"inspected", "reserved"})


@dataclass(frozen=True)
class _Roll:
    code: str
    shade_lot: str
    status: str
    inspected_m: Decimal
    held_m: Decimal
    issued_m: Decimal

    @property
    def free_m(self) -> Decimal:
        return self.inspected_m - self.held_m - self.issued_m


def _fabric_rolls(session: Session, fabric_code: str, colour: str) -> list[_Roll]:
    """Every roll of one fabric and colour, positions in one query.

    Held and issued reservation metres are summed per roll by the
    exact dec_sum aggregate, so free metres are net of reservations
    without a position query per roll. All statuses are returned:
    the allocation planner must state why an uninspected or fully
    reserved roll was skipped, not silently omit it.
    """
    rows = session.fetchall(
        "SELECT fr.code, fr.shade_lot, fr.status, fr.inspected_m,"
        " COALESCE(dec_sum(CASE WHEN r.status = 'held'"
        "   THEN r.metres ELSE '0' END), '0') AS held_m,"
        " COALESCE(dec_sum(CASE WHEN r.status = 'issued'"
        "   THEN r.metres ELSE '0' END), '0') AS issued_m"
        " FROM fabric_rolls fr LEFT JOIN reservations r ON r.roll_id = fr.id"
        " WHERE fr.fabric_code = ? AND fr.colour = ?"
        " GROUP BY fr.id ORDER BY fr.shade_lot, fr.code",
        (fabric_code, colour),
    )
    return [
        _Roll(
            code=str(row["code"]),
            shade_lot=str(row["shade_lot"]),
            status=str(row["status"]),
            inspected_m=row_decimal(row, "inspected_m"),
            held_m=row_decimal(row, "held_m"),
            issued_m=row_decimal(row, "issued_m"),
        )
        for row in rows
    ]


def test_verdict(kind: str, result: Decimal, limit: Decimal) -> str:
    # pH is a band around neutral: limit is the allowed deviation.
    checks = (
        (kind in HIGHER_IS_BETTER, result >= limit),
        (kind == "ph", abs(result - Decimal("7")) <= limit),
    )
    passed = next((ok for applies, ok in checks if applies), abs(result) <= limit)
    return "pass" if passed else "fail"


def close_fabric_test(session: Session, key: object, *, actor: str) -> Payload:
    """Close an open fabric test with its derived verdict, atomically."""
    with session.transaction():
        test = fetch_record(session, "fabric-test", key)
        if test["status"] != "open":
            raise bad_transition(f"fabric-test is {test['status']}, only open closes")
        close_fabric_verdict = test_verdict(
            str(test["kind"]), row_decimal(test, "result_value"), row_decimal(test, "limit_value")
        )
        session.update(
            "fabric_tests",
            row_int(test, "id"),
            {"verdict": close_fabric_verdict, "status": "closed"},
            action="fabric-test.verdict",
            expect={"status": "open"},
        )
        result = fetch_record(session, "fabric-test", row_int(test, "id"))
        result["roll"] = fetch_record(session, "fabric-roll", row_int(test, "roll_id"))["code"]
        return result


def roll_test_summary(session: Session, roll_id: int) -> BoardResult:
    """Latest closed verdict per test kind for one roll, plus failures."""
    roll = fetch_record(session, "fabric-roll", roll_id)
    roll_test_rows = session.fetchall(
        "SELECT kind, verdict, result_value, limit_value, unit FROM fabric_tests"
        " WHERE roll_id = ? AND status = 'closed' ORDER BY id",
        (roll_id,),
    )
    latest: dict[str, dict[str, object]] = {}
    for row in roll_test_rows:
        latest[str(row["kind"])] = row
    failures = sorted(kind for kind, row in latest.items() if row["verdict"] == "fail")
    return ("fail" if failures else "pass" if latest else "untested"), {
        "roll": roll["code"],
        "kinds_tested": sorted(latest),
        "latest": [latest[kind] for kind in sorted(latest)],
        "failures": failures,
    }


def _greedy_picks(pool: list[_Roll], required: Decimal) -> list[tuple[_Roll, Decimal, str]]:
    """Greedy best-fit picks for one demand over eligible rolls.

    Each step takes the smallest roll that still covers the remaining
    demand whole (an exact fit when one exists), which leaves the
    least remnant on the roll it opens; when no roll covers what is
    left, it takes the largest roll whole and repeats on the reduced
    remainder -- best-fit decreasing on the remaining demand. This
    is a heuristic, not optimal bin packing: taking the largest roll
    first can strand a bigger remnant than a combination of smaller
    rolls would have (demand 700 over rolls of 600/400/400 leaves
    300, where 400+300 would leave 100), and no backtracking is
    attempted. It is chosen because it is deterministic, explainable
    roll by roll, and never opens a wasteful roll while an exact or
    tighter fit exists.
    """
    picks: list[tuple[_Roll, Decimal, str]] = []
    available = list(pool)
    remaining = required
    while remaining > 0 and available:
        sufficient = [roll for roll in available if roll.free_m >= remaining]
        if sufficient:
            chosen = min(sufficient, key=lambda roll: (roll.free_m, roll.code))
            reason = "exact_fit" if chosen.free_m == remaining else "best_fit"
            take = remaining
        else:
            chosen = min(available, key=lambda roll: (-roll.free_m, roll.code))
            reason = "largest_available_partial"
            take = chosen.free_m
        picks.append((chosen, take, reason))
        available.remove(chosen)
        remaining -= take
    return picks


def _pick_metrics(
    picks: list[tuple[_Roll, Decimal, str]], required: Decimal
) -> tuple[Decimal, Decimal, int, Decimal]:
    """Allocated, unmet, remnant count and waste metres for picks.

    Waste is the remnant metres left stranded on rolls the plan
    opens (free minus taken, summed over partially used rolls): not
    destroyed fabric, but metres cut off from their roll-mates that
    a later order must match shade against.
    """
    allocated = sum((take for _roll, take, _reason in picks), Decimal(0))
    remnants = [roll.free_m - take for roll, take, _reason in picks if roll.free_m > take]
    return allocated, required - allocated, len(remnants), sum(remnants, Decimal(0))


def _allocation_plan(
    rolls: list[_Roll],
    *,
    fabric_code: str,
    colour: str,
    required: Decimal,
    allow_mixed_shade: bool,
    shade_lot: str,
) -> BoardResult:
    """Simulate a roll allocation; propose, never reserve.

    The eligible pool respects shade: a stated shade_lot pins the
    plan to that lot, mixed planning spans lots only when allowed,
    and otherwise the single lot whose greedy plan covers with the
    least waste (or falls shortest) is chosen, so one garment batch
    never silently mixes lots. Every roll of the fabric and colour
    is reported chosen or skipped with its reason.
    """
    eligible = [roll for roll in rolls if roll.status in _PLANNABLE and roll.free_m > 0]
    if shade_lot:
        allowed_lots = {shade_lot}
        pool = [roll for roll in eligible if roll.shade_lot == shade_lot]
        picks = _greedy_picks(pool, required)
    elif allow_mixed_shade:
        allowed_lots = {roll.shade_lot for roll in eligible}
        pool = eligible
        picks = _greedy_picks(pool, required)
    else:
        # Try each lot on its own and keep the best outcome: covered
        # beats short, then least unmet, waste, remnants and rolls
        # opened. The per-lot plan itself stays greedy (see above).
        by_lot: dict[str, list[_Roll]] = {}
        for roll in eligible:
            by_lot.setdefault(roll.shade_lot, []).append(roll)
        ranked = []
        for lot in sorted(by_lot):
            lot_picks = _greedy_picks(by_lot[lot], required)
            _allocated, unmet, remnant_count, waste = _pick_metrics(lot_picks, required)
            ranked.append(
                ((unmet > 0, unmet, waste, remnant_count, len(lot_picks), lot), lot, lot_picks)
            )
        if ranked:
            _rank, chosen_lot, picks = min(ranked, key=lambda entry: entry[0])
            allowed_lots = {chosen_lot}
            pool = by_lot[chosen_lot]
        else:
            allowed_lots = set()
            pool = []
            picks = []
    allocated, unmet, remnant_count, waste = _pick_metrics(picks, required)
    taken_by_code = {roll.code: (take, reason) for roll, take, reason in picks}

    def decision(roll: _Roll) -> tuple[str, str, Decimal]:
        if roll.code in taken_by_code:
            take, reason = taken_by_code[roll.code]
            return "chosen", reason, take
        if roll.status in {"received", "rejected"}:
            return "skipped", "not_inspected", Decimal(0)
        if roll.free_m <= 0:
            # Held reservations consuming the roll are named as such;
            # otherwise its inspected metres are simply insufficient
            # (issued out to exhausted, or none left free).
            return "skipped", "reserved" if roll.held_m > 0 else "insufficient_free_m", Decimal(0)
        if roll.status not in _PLANNABLE:
            return "skipped", "not_inspected", Decimal(0)
        if allowed_lots and roll.shade_lot not in allowed_lots:
            return "skipped", "shade_mismatch", Decimal(0)
        return "skipped", "not_needed_better_fit", Decimal(0)

    roll_rows: list[Payload] = []
    for roll in rolls:
        outcome, reason, take = decision(roll)
        roll_rows.append(
            {
                "roll": roll.code,
                "shade_lot": roll.shade_lot,
                "status": roll.status,
                "inspected_m": str(roll.inspected_m),
                "held_m": str(roll.held_m),
                "issued_m": str(roll.issued_m),
                "free_m": str(roll.free_m),
                "taken_m": str(take),
                "remaining_m": str(roll.free_m - take),
                "decision": outcome,
                "reason": reason,
            }
        )
    plan = [
        {
            "roll": roll.code,
            "shade_lot": roll.shade_lot,
            "metres": str(take),
            "taken_m": str(take),
            "free_m": str(roll.free_m),
            "remaining_m": str(roll.free_m - take),
            "reason": reason,
        }
        for roll, take, reason in picks
    ]
    plan_lots = sorted({roll.shade_lot for roll, _take, _reason in picks})
    return ("covered" if unmet == 0 else "short"), {
        "mode": "allocation",
        "simulation_only": True,
        "method": "greedy_best_fit_decreasing",
        "fabric_code": fabric_code,
        "colour": colour,
        "required_m": str(required),
        "shade_lot": shade_lot,
        "shade_lots": plan_lots,
        "mixed_shade": len(plan_lots) > 1,
        "allow_mixed_shade": allow_mixed_shade,
        "allocated_m": str(allocated),
        "unmet_m": str(unmet),
        "shortfall_m": str(unmet),
        "eligible_free_m": str(sum((roll.free_m for roll in pool), Decimal(0))),
        "total_free_m": str(sum((roll.free_m for roll in eligible), Decimal(0))),
        "rolls_opened": len(picks),
        "exact_fit_rolls": sum(1 for _roll, _take, reason in picks if reason == "exact_fit"),
        "projected_remnant_count": remnant_count,
        "projected_remnant_m": str(waste),
        "waste_m": str(waste),
        "plan": plan,
        "rolls": roll_rows,
    }


def shade_allocation(
    session: Session,
    *,
    fabric_code: str,
    colour: str,
    required_m: object,
    allow_mixed_shade: bool = False,
    mode: str = "shade",
    shade_lot: str = "",
) -> BoardResult:
    """Plan roll coverage for a fabric requirement, shade lot by lot.

    Shade mode (the default) answers whether one lot covers the
    requirement: rolls are considered only when inspected/reserved
    with free metres, a single covering lot wins outright (no shade
    mixing in one garment batch), mixed planning happens only when
    allowed, and a shortfall is a negative answer with the exact
    missing metres, never a silent plan for less fabric than
    required. Allocation mode instead simulates a greedy best-fit
    allocation (see _greedy_picks), stating per-roll taken/remaining
    metres, unmet demand, projected remnants and waste, and why each
    roll was chosen or skipped; it writes no reservations and no
    audit rows. A stated shade_lot pins either mode to that lot and
    contradicts allow_mixed_shade.
    """
    require_mode(mode, "shade", "allocation")
    if not fabric_code.strip() or not colour.strip():
        refuse_bad_requirement("fabric_code and colour must be stated")
    if shade_lot and allow_mixed_shade:
        refuse_bad_requirement("shade_lot pins one lot; it cannot combine with allow_mixed_shade")
    required = v.decimal_range(required_m, "required_m", "0", "1000000")
    rolls = _fabric_rolls(session, fabric_code, colour)
    if mode == "allocation":
        return _allocation_plan(
            rolls,
            fabric_code=fabric_code,
            colour=colour,
            required=required,
            allow_mixed_shade=allow_mixed_shade,
            shade_lot=shade_lot,
        )
    lots: dict[str, list[_Roll]] = {}
    for roll in rolls:
        if roll.status not in _PLANNABLE or roll.free_m <= 0:
            continue
        if shade_lot and roll.shade_lot != shade_lot:
            continue
        lots.setdefault(roll.shade_lot, []).append(roll)
    lot_free = {
        lot: sum((roll.free_m for roll in lot_rolls), Decimal(0)) for lot, lot_rolls in lots.items()
    }
    total_free = sum(lot_free.values(), Decimal(0))

    def plan_from(candidates: list[_Roll]) -> list[Payload]:
        plan: list[Payload] = []
        remaining = required
        for candidate in candidates:
            if remaining <= 0:
                break
            take = min(remaining, candidate.free_m)
            plan.append(
                {"roll": candidate.code, "shade_lot": candidate.shade_lot, "metres": str(take)}
            )
            remaining -= take
        return plan

    def shade_result(
        verdict: str,
        *,
        shade_lots: list[str],
        mixed_shade: bool,
        plan: list[Payload],
        shortfall_m: str,
        extra: Payload | None = None,
    ) -> BoardResult:
        payload: Payload = {
            "mode": "shade",
            "fabric_code": fabric_code,
            "colour": colour,
            "required_m": str(required),
            "shade_lots": shade_lots,
            "mixed_shade": mixed_shade,
            "plan": plan,
        }
        payload.update(extra or {})
        payload["shortfall_m"] = shortfall_m
        return verdict, payload

    covering = [lot for lot, free in lot_free.items() if free >= required]
    if covering:
        lot = min(covering, key=lambda name: (lot_free[name], name))
        candidates = sorted(lots[lot], key=lambda roll: -roll.free_m)
        return shade_result(
            "covered",
            shade_lots=[lot],
            mixed_shade=False,
            plan=plan_from(candidates),
            shortfall_m="0",
        )
    if allow_mixed_shade and total_free >= required:
        candidates = [
            roll
            for lot in sorted(lots)
            for roll in sorted(lots[lot], key=lambda candidate: -candidate.free_m)
        ]
        plan = plan_from(candidates)
        return shade_result(
            "covered",
            mixed_shade=True,
            plan=plan,
            shortfall_m="0",
            shade_lots=sorted({str(row["shade_lot"]) for row in plan}),
        )
    usable = total_free if allow_mixed_shade else max(lot_free.values(), default=Decimal(0))
    return shade_result(
        "short",
        shade_lots=sorted(lots),
        mixed_shade=False,
        plan=[],
        extra={
            "total_free_m": str(total_free),
            "largest_lot_m": str(max(lot_free.values(), default=Decimal(0))),
        },
        shortfall_m=str(required - usable),
    )


__all__ = [
    "close_fabric_test",
    "remnant_stock",
    "return_remnant",
    "roll_test_summary",
    "shade_allocation",
    "shade_risk",
    "test_verdict",
]
