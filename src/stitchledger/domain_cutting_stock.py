"""Cutting-stock planning: lays from free rolls with least stranded remnant.

Roll-end planning answers which whole rolls cover a metreage. This
board answers the cutting room's next question: given a lay length
and a number of lays, which rolls to cut, how many lays from each,
and what remnant each cut leaves. A remnant shorter than one lay is
stranded unless a shorter marker can use it; a remnant of a lay or
more stays useful stock. The planner therefore minimises, in order,
lay shortfall, stranded metres, rolls opened, and only then total
metres consumed, preferring plans that leave reusable remnants.

The search is exact for up to twenty candidate rolls: it branches
over how many lays each roll contributes, bounded by the lays still
required. Beyond twenty rolls it falls back to a best-fit greedy
that takes rolls whose remnant after cutting is smallest first, and
says so in the payload. Free metres are inspected metres minus held
or issued reservations, the same basis as roll-end planning, so a
reserved metre is never planned twice.

The analysis layer states what the plan costs and what it leaves:
waste and marker utilisation per lay, the greedy plan beside the
exact one where the exact bound allows certifying the gap, a
forecast of the remnants the plan generates, and an optional
minimum-remnant simulation -- refuse to generate a remnant below a
stated size and read the trade-off between waste now and remnants
worth stocking. A pooled simulation plans several orders sharing
one fabric jointly, so a roll and its remnant can serve more than
one order, against the siloed per-order plan where an opened roll
is consumed by its order alone; reusable remnants are valued at a
stated rate per metre and stranded remnants at zero. Nothing here
writes; every figure is derived from the candidate rolls and the
stated lays.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction

from stitchledger import validate as v
from stitchledger.errors import out_of_range
from stitchledger.render import Payload

EXACT_ROLL_LIMIT = 20


@dataclass(frozen=True)
class RollCut:
    """One roll's contribution to a cutting-stock plan."""

    code: str
    shade_lot: str
    free_m: Decimal
    lays: int
    used_m: Decimal
    remnant_m: Decimal

    @property
    def stranded_m(self) -> Decimal:
        """Remnant too short for another lay of the planned length."""
        return self.remnant_m

    def payload(self, effective_lay_m: Decimal) -> Payload:
        return {"roll": self.code,
            "shade_lot": self.shade_lot,
            "free_m": str(self.free_m),
            "lays": self.lays,
            "used_m": str(self.used_m),
            "remnant_m": str(self.remnant_m),
            "remnant_state": (
                "exhausted"
                if self.remnant_m == 0
                else "reusable"
                if self.remnant_m >= effective_lay_m
                else "stranded"
            ),
        }


@dataclass(frozen=True)
class CuttingStockPlan:
    """A complete lay assignment over candidate rolls."""

    cuts: tuple[RollCut, ...]
    lays_planned: int
    lays_required: int
    effective_lay_m: Decimal
    method: str

    @property
    def shortfall_lays(self) -> int:
        return max(self.lays_required - self.lays_planned, 0)

    @property
    def used_m(self) -> Decimal:
        return sum((cut.used_m for cut in self.cuts), Decimal(0))

    @property
    def stranded_m(self) -> Decimal:
        return sum( (
                cut.remnant_m
                for cut in self.cuts
                if Decimal(0) < cut.remnant_m < self.effective_lay_m
            ),
            Decimal(0),
        )

    @property
    def reusable_m(self) -> Decimal:
        return sum( (cut.remnant_m for cut in self.cuts if cut.remnant_m >= self.effective_lay_m),
            Decimal(0),
        )

    @property
    def opened_m(self) -> Decimal:
        """Free metres of the rolls the plan opens; unopened rolls excluded."""
        return sum((cut.free_m for cut in self.cuts), Decimal(0))

    def _boundary(self, min_remnant_m: Decimal) -> Decimal:
        # A stated minimum remnant replaces the lay length as the
        # worth-keeping boundary; zero means no threshold was stated
        # and the lay length itself is the boundary.
        return min_remnant_m if min_remnant_m > 0 else self.effective_lay_m

    def waste_now_m(self, min_remnant_m: Decimal = Decimal(0)) -> Decimal:
        """Remnant metres below the worth-keeping boundary: waste now."""
        boundary = self._boundary(min_remnant_m)
        return sum(
            (cut.remnant_m for cut in self.cuts if Decimal(0) < cut.remnant_m < boundary),
            Decimal(0),
        )

    def keepable_m(self, min_remnant_m: Decimal = Decimal(0)) -> Decimal:
        """Remnant metres at or above the worth-keeping boundary."""
        boundary = self._boundary(min_remnant_m)
        return sum((cut.remnant_m for cut in self.cuts if cut.remnant_m >= boundary), Decimal(0))

    def objective(
        self, min_remnant_m: Decimal = Decimal(0)
    ) -> tuple[int, Decimal, int, Decimal, Decimal]:
        """Lexicographic cost: shortfall, waste now, rolls, -keepable, used.

        With no threshold waste now is stranded metres and keepable
        is reusable metres, the original objective. A threshold
        moves both legs to that boundary, so a remnant too small to
        stock counts as waste even when a shorter marker could use
        it, and one worth stocking counts even below a lay length.
        """
        return (
            self.shortfall_lays,
            self.waste_now_m(min_remnant_m),
            len(self.cuts),
            -self.keepable_m(min_remnant_m),
            self.used_m,
        )


def _cut(
    code: str, shade_lot: str, free_m: Decimal, lays: int, effective_lay_m: Decimal
) -> RollCut:
    used = effective_lay_m * lays
    return RollCut(
        code=code,
        shade_lot=shade_lot,
        free_m=free_m,
        lays=lays,
        used_m=used,
        remnant_m=free_m - used,
    )


def _max_lays(free_m: Decimal, effective_lay_m: Decimal) -> int:
    return int(free_m // effective_lay_m)


def _remnant_allowed(remnant_m: Decimal, min_remnant_m: Decimal) -> bool:
    """A cut may exhaust a roll or leave a remnant worth stocking."""
    return remnant_m == 0 or remnant_m >= min_remnant_m


def _allowed_lays(
    free_m: Decimal, effective_lay_m: Decimal, cap: int, min_remnant_m: Decimal
) -> int:
    """Largest lay count up to ``cap`` leaving an allowed remnant.

    Taking fewer lays only grows the remnant, so when the capped
    count strands a below-threshold remnant the fix is to step back
    by the exact number of lays that lifts the remnant to the
    threshold. The step count is a ceiling over exact fractions of
    the Decimal inputs, never a rounded float or Decimal quotient.
    Zero always qualifies: not opening the roll leaves no remnant.
    """
    lays = min(cap, _max_lays(free_m, effective_lay_m))
    remnant = free_m - effective_lay_m * lays
    if lays <= 0 or _remnant_allowed(remnant, min_remnant_m):
        return max(lays, 0)
    shortfall = Fraction(min_remnant_m - remnant) / Fraction(effective_lay_m)
    step_back = -(-shortfall.numerator // shortfall.denominator)
    return max(lays - step_back, 0)


def _exact_plan(
    candidates: list[tuple[str, str, Decimal]],
    effective_lay_m: Decimal,
    lays_required: int,
    min_remnant_m: Decimal = Decimal(0),
) -> CuttingStockPlan:
    """Branch over lays per roll; exact within the candidate limit.

    Rolls are visited in code order and lay counts from high to low,
    so the first plan reaching an objective is deterministic. A
    branch that cannot beat the incumbent shortfall even by taking
    every remaining lay is pruned; waste-now metres only grow as
    cuts are added, which prunes branches already worse than the
    incumbent on the first two objective legs. With a minimum
    remnant, lay counts leaving a below-threshold remnant are not
    branches at all, so waste now is zero by construction and that
    prune simply never fires.

    The twenty-roll bound limits rolls, not lays per roll: the
    assignment space is the product of (lays each roll could take
    plus one), so a few very long rolls cut into very short lays
    can still make the exact search slow. The comparison payload
    states that bound rather than hiding it behind the roll limit.
    """
    boundary = min_remnant_m if min_remnant_m > 0 else effective_lay_m
    suffix_capacity = [0] * (len(candidates) + 1)
    for index in range(len(candidates) - 1, -1, -1):
        suffix_capacity[index] = suffix_capacity[index + 1] + _max_lays(
            candidates[index][2], effective_lay_m
        )
    best: CuttingStockPlan | None = None
    chosen: list[RollCut] = []

    def search(index: int, lays_done: int) -> None:
        nonlocal best
        if lays_done >= lays_required or index == len(candidates):
            plan = CuttingStockPlan(
                cuts=tuple(chosen),
                lays_planned=lays_done,
                lays_required=lays_required,
                effective_lay_m=effective_lay_m,
                method="exact_search",
            )
            if best is None or plan.objective(min_remnant_m) < best.objective(min_remnant_m):
                best = plan
            return
        if best is not None:
            reachable = lays_done + suffix_capacity[index]
            if max(lays_required - reachable, 0) > best.shortfall_lays:
                return
            partial_waste = sum(
                (cut.remnant_m for cut in chosen if Decimal(0) < cut.remnant_m < boundary),
                Decimal(0),
            )
            if ( max(lays_required - reachable, 0) == best.shortfall_lays
                and partial_waste > best.waste_now_m(min_remnant_m) ):
                return
        code, shade_lot, free_m = candidates[index]
        most = min(_max_lays(free_m, effective_lay_m), lays_required - lays_done)
        for lays in range(most, -1, -1):
            if lays and not _remnant_allowed(free_m - effective_lay_m * lays, min_remnant_m):
                continue
            if lays:
                chosen.append(_cut(code, shade_lot, free_m, lays, effective_lay_m))
            search(index + 1, lays_done + lays)
            if lays:
                chosen.pop()

    search(0, 0)
    if best is None:  # the empty plan is always evaluated
        raise RuntimeError("cutting-stock search evaluated no plan")
    return best


def _greedy_plan(
    candidates: list[tuple[str, str, Decimal]],
    effective_lay_m: Decimal,
    lays_required: int,
    min_remnant_m: Decimal = Decimal(0),
) -> CuttingStockPlan:
    """Best-fit greedy for large candidate sets, named as such.

    Rolls are ranked by the waste a full allowed cut would leave,
    then by free metres, so near-exact rolls are opened before
    rolls that would leave a short remnant. The last roll taken
    contributes only the lays still required, stepped back further
    when that partial cut would leave a below-threshold remnant.
    Greedy never revisits a roll, so its gap against the exact
    objective is real and, beyond the exact bound, uncertified.
    """
    boundary = min_remnant_m if min_remnant_m > 0 else effective_lay_m

    def rank(candidate: tuple[str, str, Decimal]) -> tuple[Decimal, Decimal, str]:
        code, _shade, free_m = candidate
        lays = _allowed_lays(free_m, effective_lay_m, _max_lays(free_m, effective_lay_m),
            min_remnant_m)
        remnant = free_m - effective_lay_m * lays
        waste = remnant if Decimal(0) < remnant < boundary else Decimal(0)
        return (waste, free_m, code)

    cuts: list[RollCut] = []
    lays_done = 0
    for code, shade_lot, free_m in sorted(candidates, key=rank):
        if lays_done >= lays_required:
            break
        lays = _allowed_lays(free_m, effective_lay_m, lays_required - lays_done, min_remnant_m)
        if lays <= 0:
            continue
        cuts.append(_cut(code, shade_lot, free_m, lays, effective_lay_m))
        lays_done += lays
    return CuttingStockPlan(
        cuts=tuple(cuts),
        lays_planned=lays_done,
        lays_required=lays_required,
        effective_lay_m=effective_lay_m,
        method="best_fit_greedy",
    )


def _validate_inputs(
    lay_length_m: Decimal,
    lays_required: int,
    end_loss_m: Decimal,
    min_remnant_m: Decimal = Decimal(0),
) -> None:
    """Typed refusals before any comparison a NaN would poison."""
    for field, value in (
        ("lay_length_m", lay_length_m),
        ("end_loss_m", end_loss_m),
        ("min_remnant_m", min_remnant_m),
    ):
        if not value.is_finite():
            raise out_of_range(f"{field} must be finite", field=field)
    if lay_length_m <= 0:
        raise out_of_range("lay_length_m must be positive", field="lay_length_m")
    if lays_required <= 0:
        raise out_of_range("lays_required must be positive", field="lays_required")
    if end_loss_m < 0:
        raise out_of_range("end_loss_m must not be negative", field="end_loss_m")
    if min_remnant_m < 0:
        raise out_of_range("min_remnant_m must not be negative", field="min_remnant_m")


def _usable(
    candidates: list[tuple[str, str, Decimal]], effective_lay_m: Decimal
) -> list[tuple[str, str, Decimal]]:
    for code, _shade, free_m in candidates:
        if not free_m.is_finite():
            raise out_of_range(f"free metres for roll {code} must be finite", field="candidates")
    return sorted(
        (candidate for candidate in candidates if candidate[2] >= effective_lay_m),
        key=lambda candidate: candidate[0],
    )


def _solve(
    usable: list[tuple[str, str, Decimal]],
    effective_lay_m: Decimal,
    lays_required: int,
    min_remnant_m: Decimal = Decimal(0),
) -> CuttingStockPlan:
    if len(usable) <= EXACT_ROLL_LIMIT:
        return _exact_plan(usable, effective_lay_m, lays_required, min_remnant_m)
    return _greedy_plan(usable, effective_lay_m, lays_required, min_remnant_m)


def plan_cutting_stock(
    candidates: list[tuple[str, str, Decimal]],
    lay_length_m: Decimal,
    lays_required: int,
    end_loss_m: Decimal = Decimal(0),
) -> CuttingStockPlan:
    """Plan lays over candidate rolls; pure solver, no database.

    ``candidates`` is (roll code, shade lot, free metres). Each lay
    consumes lay length plus end loss (splice and trim allowance),
    so the effective lay is what remnants are measured against.
    Rolls too short for one effective lay are not candidates and
    never appear in the plan.
    """
    _validate_inputs(lay_length_m, lays_required, end_loss_m)
    effective = lay_length_m + end_loss_m
    return _solve(_usable(candidates, effective), effective, lays_required)


def _plan_summary(plan: CuttingStockPlan, min_remnant_m: Decimal | None = None) -> Payload:
    summary: Payload = {
        "method": plan.method,
        "lays_planned": plan.lays_planned,
        "shortfall_lays": plan.shortfall_lays,
        "rolls_opened": len(plan.cuts),
        "opened_m": str(plan.opened_m),
        "used_m": str(plan.used_m),
        "stranded_m": str(plan.stranded_m),
        "reusable_m": str(plan.reusable_m),
    }
    if min_remnant_m is not None:
        summary["below_min_remnant_m"] = str(plan.waste_now_m(min_remnant_m))
        summary["keepable_m"] = str(plan.keepable_m(min_remnant_m))
    return summary


@dataclass(frozen=True)
class MethodComparison:
    """Greedy beside exact, with the bound that certifies the gap.

    Exact is available only up to EXACT_ROLL_LIMIT usable rolls.
    Within the bound the greedy gap on each objective leg is exact
    arithmetic; beyond it the chosen plan is greedy, the gap is
    uncertified, and the payload says so instead of implying an
    optimum. The assignment bound is the unpruned search space --
    the product over usable rolls of (lays that roll could take,
    capped at the requirement, plus one for not opening it) -- so
    the cost the roll limit is protecting against stays visible.
    """

    usable_rolls: int
    assignment_bound: int
    rolls_lower_bound: int
    exact: CuttingStockPlan | None
    greedy: CuttingStockPlan

    def payload(self) -> Payload:
        exact = self.exact
        return {
            "objective_order": "shortfall_lays,stranded_m,rolls_opened,-reusable_m,used_m",
            "exact_roll_limit": EXACT_ROLL_LIMIT,
            "usable_rolls": self.usable_rolls,
            "exact_available": exact is not None,
            "optimality": "certified_exact" if exact is not None else "greedy_uncertified",
            "assignment_bound": self.assignment_bound,
            "rolls_lower_bound_for_planned_lays": self.rolls_lower_bound,
            "exact": _plan_summary(exact) if exact is not None else None,
            "greedy": _plan_summary(self.greedy),
            # Gaps are greedy minus exact per leg: a negative rolls
            # gap means greedy opened fewer rolls by stranding more,
            # which the lexicographic objective ranks as worse.
            "greedy_gap": (
                {
                    "shortfall_lays": self.greedy.shortfall_lays - exact.shortfall_lays,
                    "stranded_m": str(self.greedy.stranded_m - exact.stranded_m),
                    "rolls_opened": len(self.greedy.cuts) - len(exact.cuts),
                    "used_m": str(self.greedy.used_m - exact.used_m),
                }
                if exact is not None
                else None
            ),
            "greedy_optimal": (
                self.greedy.objective() == exact.objective() if exact is not None else None
            ),
        }


@dataclass(frozen=True)
class MinRemnantSimulation:
    """Refuse remnants below a stated size; price that refusal.

    The simulated plan may only exhaust a roll or leave at least
    ``min_remnant_m``; the baseline plan is unconstrained. Deltas
    are simulated minus baseline, so a negative waste-now delta is
    metres of below-threshold remnant avoided, paid for in whatever
    shortfall, extra rolls, or opened metres the same payload
    states. The simulation never replaces the chosen plan.
    """

    min_remnant_m: Decimal
    baseline: CuttingStockPlan
    simulated: CuttingStockPlan

    def payload(self) -> Payload:
        base, sim, threshold = self.baseline, self.simulated, self.min_remnant_m
        return {
            "min_remnant_m": str(threshold),
            "baseline": _plan_summary(base, threshold),
            "simulated": _plan_summary(sim, threshold),
            "simulated_minus_baseline": {
                "shortfall_lays": sim.shortfall_lays - base.shortfall_lays,
                "rolls_opened": len(sim.cuts) - len(base.cuts),
                "opened_m": str(sim.opened_m - base.opened_m),
                "stranded_m": str(sim.stranded_m - base.stranded_m),
                "below_min_remnant_m": str(
                    sim.waste_now_m(threshold) - base.waste_now_m(threshold)
                ),
                "keepable_m": str(sim.keepable_m(threshold) - base.keepable_m(threshold)),
            },
            "simulated_rolls": [cut.payload(sim.effective_lay_m) for cut in sim.cuts],
        }


@dataclass(frozen=True)
class CuttingStockAnalysis:
    """Chosen plan plus its cost, method gap, remnants, simulation.

    Waste is stranded metres plus end-loss trim: metres neither in
    the marker nor left as a reusable remnant. Marker utilisation
    is marker metres over opened metres, so a plan can utilise
    poorly by opening rolls whose remnants stay reusable -- that is
    stock retained, not waste, and the two figures are kept apart.
    Per-lay figures divide by lays planned and are null, never a
    silent zero, when no lay could be planned.
    """

    plan: CuttingStockPlan
    lay_length_m: Decimal
    end_loss_m: Decimal
    min_remnant_m: Decimal
    comparison: MethodComparison
    simulation: MinRemnantSimulation | None

    def _metrics_payload(self) -> Payload:
        plan = self.plan
        marker_m = self.lay_length_m * plan.lays_planned
        end_loss_total_m = self.end_loss_m * plan.lays_planned
        waste_m = plan.stranded_m + end_loss_total_m
        return {
            "lays_planned": plan.lays_planned,
            "opened_m": str(plan.opened_m),
            "marker_m": str(marker_m),
            "end_loss_total_m": str(end_loss_total_m),
            "used_m": str(plan.used_m),
            "stranded_m": str(plan.stranded_m),
            "reusable_m": str(plan.reusable_m),
            "waste_m": str(waste_m),
            "waste_per_lay_m": (
                str(v.quantize(waste_m / plan.lays_planned, "0.0001"))
                if plan.lays_planned
                else None
            ),
            "marker_utilisation_pct": (
                str(v.quantize(marker_m * 100 / plan.opened_m)) if plan.opened_m else None
            ),
        }

    def _forecast_payload(self) -> Payload:
        """Remnants this plan generates, and what they can still do.

        Only opened rolls generate remnants; unopened rolls stay
        whole stock and are not forecast here. Future lays assume
        the same effective lay length and that the remnant's shade
        lot is acceptable for that future marker -- a shorter
        marker would strand less, a different lot may strand all
        of it, and neither is knowable from this plan alone.
        """
        plan = self.plan
        effective = plan.effective_lay_m
        rows: list[Payload] = []
        future_lays_total = 0
        leftover_total_m = Decimal(0)
        for cut in plan.cuts:
            future_lays = _max_lays(cut.remnant_m, effective) if cut.remnant_m else 0
            future_lays_total += future_lays
            leftover_total_m += cut.remnant_m - effective * future_lays
            waste_m = (cut.remnant_m if Decimal(0) < cut.remnant_m < effective else Decimal(0))
            waste_m += self.end_loss_m * cut.lays
            rows.append(
                {
                    "roll": cut.code,
                    "shade_lot": cut.shade_lot,
                    "lays": cut.lays,
                    "free_m": str(cut.free_m),
                    "remnant_m": str(cut.remnant_m),
                    "remnant_state": cut.payload(effective)["remnant_state"],
                    "future_lays": future_lays,
                    "leftover_after_future_lays_m": str(cut.remnant_m - effective * future_lays),
                    "waste_m": str(waste_m),
                    "waste_per_lay_m": str(v.quantize(waste_m / cut.lays, "0.0001")),
                    "marker_utilisation_pct": str(
                        v.quantize(self.lay_length_m * cut.lays * 100 / cut.free_m)
                    ),
                    "below_min_remnant": Decimal(0) < cut.remnant_m < self.min_remnant_m,
                }
            )
        return {
            "remnants_generated": sum(1 for cut in plan.cuts if cut.remnant_m > 0),
            "exhausted_rolls": sum(1 for cut in plan.cuts if cut.remnant_m == 0),
            "reusable_remnants": sum(1 for cut in plan.cuts if cut.remnant_m >= effective),
            "stranded_remnants": sum(
                1 for cut in plan.cuts if Decimal(0) < cut.remnant_m < effective
            ),
            "reusable_m": str(plan.reusable_m),
            "stranded_m": str(plan.stranded_m),
            "future_lays_from_remnants": future_lays_total,
            "leftover_after_future_lays_m": str(leftover_total_m),
            "keepable_threshold_m": str(
                self.min_remnant_m if self.min_remnant_m > 0 else effective
            ),
            "keepable_m": str(plan.keepable_m(self.min_remnant_m)),
            "below_min_remnant_m": str(
                plan.waste_now_m(self.min_remnant_m) if self.min_remnant_m > 0 else Decimal(0)
            ),
            "rolls": rows,
        }

    def payload(self) -> Payload:
        return {
            "metrics": self._metrics_payload(),
            "method_comparison": self.comparison.payload(),
            "remnant_forecast": self._forecast_payload(),
        }


def cutting_stock_analysis(
    candidates: list[tuple[str, str, Decimal]],
    lay_length_m: Decimal,
    lays_required: int,
    end_loss_m: Decimal = Decimal(0),
    min_remnant_m: Decimal = Decimal(0),
) -> CuttingStockAnalysis:
    """Plan plus depth analysis; pure, no database, no writes.

    The chosen plan is exact within EXACT_ROLL_LIMIT usable rolls
    and best-fit greedy beyond it. Greedy is also run inside the
    bound so its gap is measured, not asserted. A positive
    ``min_remnant_m`` adds the simulation; zero states no
    threshold and adds none.
    """
    _validate_inputs(lay_length_m, lays_required, end_loss_m, min_remnant_m)
    effective = lay_length_m + end_loss_m
    usable = _usable(candidates, effective)
    plan = _solve(usable, effective, lays_required)
    exact = plan if len(usable) <= EXACT_ROLL_LIMIT else None
    greedy = plan if exact is None else _greedy_plan(usable, effective, lays_required)
    assignment_bound = 1
    for _code, _shade, free_m in usable:
        assignment_bound *= min(_max_lays(free_m, effective), lays_required) + 1
    max_capacity = max((_max_lays(free, effective) for _c, _s, free in usable), default=0)
    rolls_lower_bound = (
        -(-plan.lays_planned // max_capacity) if plan.lays_planned and max_capacity else 0
    )
    simulation = (
        MinRemnantSimulation(
            min_remnant_m=min_remnant_m,
            baseline=plan,
            simulated=_solve(usable, effective, lays_required, min_remnant_m),
        )
        if min_remnant_m > 0
        else None
    )
    return CuttingStockAnalysis(
        plan=plan,
        lay_length_m=lay_length_m,
        end_loss_m=end_loss_m,
        min_remnant_m=min_remnant_m,
        comparison=MethodComparison(
            usable_rolls=len(usable),
            assignment_bound=assignment_bound,
            rolls_lower_bound=rolls_lower_bound,
            exact=exact,
            greedy=greedy,
        ),
        simulation=simulation,
    )


# --- Multi-order pooled cutting -------------------------------------
#
# Orders sharing one fabric and colour need not each strand their
# own roll remnants: pooled, one roll can carry lays for several
# orders and a remnant too short for one order's marker may still
# carry another's. The comparison baseline is the siloed plan --
# orders planned in stated order, an opened roll consumed wholly by
# its order (its remnant retained as stock but unavailable to later
# orders), unopened rolls carrying over. Both sides are measured on
# one boundary, the smallest effective lay among the orders: a
# remnant at or above it can still carry some order's lay and is
# reusable, below it stranded. Waste is stranded metres plus
# end-loss trim, as in the single-order analysis.
#
# Remnant reuse valuation prices that retained stock: reusable
# metres at the stated rate per metre, stranded metres at zero, so
# net fabric value (opened value minus remnant value) is exactly
# marker plus waste priced at the same rate. The rate is a stated
# input, never a looked-up price; zero states no valuation and the
# value figures are then exact zeroes, not estimates.
#
# The pooled plan is exact by dynamic programming over rolls and
# remaining lays per order while the assignment bound stays within
# POOLED_EXACT_BOUND and the roll count within EXACT_ROLL_LIMIT;
# beyond either it is sequential shared-remnant planning (each
# order solved in turn over the metres earlier orders left) and
# says so, with the bound that was exceeded left in the payload.

POOLED_EXACT_BOUND = 200_000
_MAX_POOLED_ORDERS = 8
_ORDER_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


@dataclass(frozen=True)
class OrderDemand:
    """One order's lay demand in a pooled cutting simulation."""

    code: str
    lay_length_m: Decimal
    lays_required: int

    def effective_lay_m(self, end_loss_m: Decimal) -> Decimal:
        return self.lay_length_m + end_loss_m


def parse_pooled_orders(spec: str) -> tuple[OrderDemand, ...]:
    """Parse ``CODE:LAY_MxLAYS`` entries separated by commas.

    Typed refusals for anything malformed: a silently dropped or
    misread order would price a pool nobody asked for. At least
    two orders are required -- one order is the plain plan.
    """
    orders: list[OrderDemand] = []
    for entry in spec.split(","):
        code, sep, demand = entry.strip().partition(":")
        lay_text, cross, lays_text = demand.partition("x")
        if not sep or not cross or not _ORDER_CODE.match(code):
            raise out_of_range(
                "pooled_orders entries must be CODE:LAY_MxLAYS", field="pooled_orders"
            )
        try:
            lay_length = Decimal(lay_text)
        except InvalidOperation:
            raise out_of_range(
                f"pooled_orders lay length for {code} is not a number",
                field="pooled_orders",
            ) from None
        if not lays_text.isdigit():
            raise out_of_range(
                f"pooled_orders lays for {code} must be a positive integer",
                field="pooled_orders",
            )
        orders.append(OrderDemand(code, lay_length, int(lays_text)))
    if len(orders) < 2:
        raise out_of_range("pooled_orders needs at least two orders", field="pooled_orders")
    if len(orders) > _MAX_POOLED_ORDERS:
        raise out_of_range(
            f"pooled_orders allows at most {_MAX_POOLED_ORDERS} orders", field="pooled_orders"
        )
    if len({order.code for order in orders}) != len(orders):
        raise out_of_range("pooled_orders order codes must be unique", field="pooled_orders")
    for order in orders:
        if not order.lay_length_m.is_finite() or not 0 < order.lay_length_m <= 100_000:
            raise out_of_range(
                f"pooled_orders lay length for {order.code} must be in (0, 100000]",
                field="pooled_orders",
            )
        if not 0 < order.lays_required <= 100_000:
            raise out_of_range(
                f"pooled_orders lays for {order.code} must be in [1, 100000]",
                field="pooled_orders",
            )
    return tuple(orders)


@dataclass(frozen=True)
class PooledCut:
    """One opened roll's lays, split by the orders they serve."""

    code: str
    shade_lot: str
    free_m: Decimal
    lays_by_order: tuple[tuple[str, int], ...]
    used_m: Decimal

    @property
    def lays(self) -> int:
        return sum(count for _code, count in self.lays_by_order)

    @property
    def remnant_m(self) -> Decimal:
        return self.free_m - self.used_m

    def payload(self, boundary_m: Decimal) -> Payload:
        remnant = self.remnant_m
        return {
            "roll": self.code,
            "shade_lot": self.shade_lot,
            "free_m": str(self.free_m),
            "lays_by_order": dict(self.lays_by_order),
            "lays": self.lays,
            "used_m": str(self.used_m),
            "remnant_m": str(remnant),
            "remnant_state": (
                "exhausted" if remnant == 0
                else "reusable" if remnant >= boundary_m
                else "stranded"
            ),
        }


@dataclass(frozen=True)
class MultiOrderPlan:
    """A lay assignment for several orders over shared rolls."""

    cuts: tuple[PooledCut, ...]
    orders: tuple[OrderDemand, ...]
    planned_by_order: tuple[int, ...]
    end_loss_m: Decimal
    boundary_m: Decimal
    method: str

    @property
    def lays_planned(self) -> int:
        return sum(self.planned_by_order)

    @property
    def lays_required(self) -> int:
        return sum(order.lays_required for order in self.orders)

    @property
    def shortfall_lays(self) -> int:
        return self.lays_required - self.lays_planned

    @property
    def opened_m(self) -> Decimal:
        return sum((cut.free_m for cut in self.cuts), Decimal(0))

    @property
    def used_m(self) -> Decimal:
        return sum((cut.used_m for cut in self.cuts), Decimal(0))

    @property
    def stranded_m(self) -> Decimal:
        return sum(
            (cut.remnant_m for cut in self.cuts if Decimal(0) < cut.remnant_m < self.boundary_m),
            Decimal(0),
        )

    @property
    def reusable_m(self) -> Decimal:
        return sum(
            (cut.remnant_m for cut in self.cuts if cut.remnant_m >= self.boundary_m),
            Decimal(0),
        )

    @property
    def waste_m(self) -> Decimal:
        """Stranded metres plus end-loss trim on every planned lay."""
        return self.stranded_m + self.end_loss_m * self.lays_planned

    def objective(self) -> tuple[int, Decimal, int, Decimal, Decimal]:
        """Lexicographic cost, the pooled analogue of the plan's."""
        return (
            self.shortfall_lays,
            self.waste_m,
            len(self.cuts),
            -self.reusable_m,
            self.opened_m,
        )

    def payload(self, remnant_value_per_m: Decimal) -> Payload:
        rate = remnant_value_per_m
        return {
            "method": self.method,
            "lays_planned": self.lays_planned,
            "shortfall_lays": self.shortfall_lays,
            "planned_by_order": {
                order.code: planned
                for order, planned in zip(self.orders, self.planned_by_order, strict=True)
            },
            "shortfall_by_order": {
                order.code: order.lays_required - planned
                for order, planned in zip(self.orders, self.planned_by_order, strict=True)
            },
            "rolls_opened": len(self.cuts),
            "opened_m": str(self.opened_m),
            "used_m": str(self.used_m),
            "marker_m": str(self.used_m - self.end_loss_m * self.lays_planned),
            "end_loss_total_m": str(self.end_loss_m * self.lays_planned),
            "stranded_m": str(self.stranded_m),
            "reusable_m": str(self.reusable_m),
            "waste_m": str(self.waste_m),
            "valuation": {
                "remnant_value_per_m": str(rate),
                "reusable_remnant_value": str(self.reusable_m * rate),
                "stranded_remnant_value": str(Decimal(0) * rate),
                "opened_value": str(self.opened_m * rate),
                "waste_value": str(self.waste_m * rate),
                "net_fabric_value": str((self.opened_m - self.reusable_m) * rate),
            },
            "rolls": [cut.payload(self.boundary_m) for cut in self.cuts],
        }


def _multi_plan(
    cuts: list[PooledCut],
    orders: tuple[OrderDemand, ...],
    end_loss_m: Decimal,
    method: str,
) -> MultiOrderPlan:
    planned = [0] * len(orders)
    index = {order.code: position for position, order in enumerate(orders)}
    for cut in cuts:
        for code, count in cut.lays_by_order:
            planned[index[code]] += count
    return MultiOrderPlan(
        cuts=tuple(cuts),
        orders=orders,
        planned_by_order=tuple(planned),
        end_loss_m=end_loss_m,
        boundary_m=min(order.effective_lay_m(end_loss_m) for order in orders),
        method=method,
    )


def _sequential_plan(
    usable: list[tuple[str, str, Decimal]],
    orders: tuple[OrderDemand, ...],
    end_loss_m: Decimal,
    *,
    shared_remnants: bool,
) -> MultiOrderPlan:
    """Plan orders in stated order over the rolls still available.

    Siloed (the per-order baseline) an opened roll leaves the pool
    wholly; shared (the pooled fallback) its remnant stays in the
    pool for later orders. Either way each order is solved by the
    single-order solver over what remains, so the only difference
    between the two is whether remnants cross order boundaries.
    """
    remaining = list(usable)
    opened: dict[str, PooledCut] = {}
    order_of: list[str] = []
    methods: set[str] = set()
    for order in orders:
        effective = order.effective_lay_m(end_loss_m)
        plan = _solve(_usable(remaining, effective), effective, order.lays_required)
        methods.add(plan.method)
        spent: dict[str, Decimal] = {}
        for cut in plan.cuts:
            spent[cut.code] = cut.used_m
            if cut.code in opened:
                prior = opened[cut.code]
                opened[cut.code] = PooledCut(
                    code=prior.code,
                    shade_lot=prior.shade_lot,
                    free_m=prior.free_m,
                    lays_by_order=(*prior.lays_by_order, (order.code, cut.lays)),
                    used_m=prior.used_m + cut.used_m,
                )
            else:
                opened[cut.code] = PooledCut(
                    code=cut.code,
                    shade_lot=cut.shade_lot,
                    free_m=cut.free_m,
                    lays_by_order=((order.code, cut.lays),),
                    used_m=cut.used_m,
                )
                order_of.append(cut.code)
        if shared_remnants:
            remaining = [
                (code, shade, free - spent.get(code, Decimal(0)))
                for code, shade, free in remaining
            ]
        else:
            remaining = [row for row in remaining if row[0] not in spent]
    solver = "exact_search" if methods == {"exact_search"} else "best_fit_greedy"
    method = (
        f"shared_remnant_sequential_{solver}" if shared_remnants else f"per_order_{solver}"
    )
    return _multi_plan([opened[code] for code in order_of], orders, end_loss_m, method)


def _exact_pooled_plan(
    usable: list[tuple[str, str, Decimal]],
    orders: tuple[OrderDemand, ...],
    end_loss_m: Decimal,
) -> MultiOrderPlan:
    """Exact pooled assignment by DP over rolls and remaining lays.

    Every objective leg is additive over rolls, so the best suffix
    from a (roll, remaining-lays) state is independent of how it
    was reached. Distributions of a roll's lays across orders are
    tried with earlier orders taking more first, and ties keep the
    first plan found, so the result is deterministic.
    """
    effectives = [order.effective_lay_m(end_loss_m) for order in orders]
    boundary = min(effectives)
    memo: dict[tuple[int, tuple[int, ...]], tuple[tuple, tuple[PooledCut, ...]]] = {}

    def distributions(
        free_m: Decimal, remaining: tuple[int, ...]
    ) -> list[tuple[int, ...]]:
        rows: list[tuple[int, ...]] = []

        def build(position: int, left_m: Decimal, taken: list[int]) -> None:
            if position == len(orders):
                rows.append(tuple(taken))
                return
            most = min(remaining[position], _max_lays(left_m, effectives[position]))
            for lays in range(most, -1, -1):
                taken.append(lays)
                build(position + 1, left_m - effectives[position] * lays, taken)
                taken.pop()

        build(0, free_m, [])
        return rows

    def search(index: int, remaining: tuple[int, ...]) -> tuple[tuple, tuple[PooledCut, ...]]:
        if index == len(usable) or not any(remaining):
            return (0, Decimal(0), 0, Decimal(0), Decimal(0)), ()
        key = (index, remaining)
        if key in memo:
            return memo[key]
        code, shade_lot, free_m = usable[index]
        best: tuple[tuple, tuple[PooledCut, ...]] | None = None
        for taken in distributions(free_m, remaining):
            lays = sum(taken)
            used = sum(
                (effectives[position] * count for position, count in enumerate(taken)),
                Decimal(0),
            )
            remnant = free_m - used
            suffix, suffix_cuts = search(
                index + 1,
                tuple(remaining[position] - taken[position] for position in range(len(orders))),
            )
            stranded = remnant if lays and Decimal(0) < remnant < boundary else Decimal(0)
            reusable = remnant if lays and remnant >= boundary else Decimal(0)
            objective = (
                suffix[0] - lays,
                suffix[1] + stranded + end_loss_m * lays,
                suffix[2] + (1 if lays else 0),
                suffix[3] - reusable,
                suffix[4] + (free_m if lays else Decimal(0)),
            )
            if best is None or objective < best[0]:
                cut = (
                    PooledCut(
                        code=code,
                        shade_lot=shade_lot,
                        free_m=free_m,
                        lays_by_order=tuple(
                            (orders[position].code, count)
                            for position, count in enumerate(taken)
                            if count
                        ),
                        used_m=used,
                    ),
                ) if lays else ()
                best = (objective, cut + suffix_cuts)
        assert best is not None  # the all-zero distribution always exists
        memo[key] = best
        return best

    _objective, cuts = search(0, tuple(order.lays_required for order in orders))
    return _multi_plan(list(cuts), orders, end_loss_m, "exact_search")


@dataclass(frozen=True)
class PooledSimulation:
    """Pooled plan beside the siloed per-order plan, priced."""

    orders: tuple[OrderDemand, ...]
    end_loss_m: Decimal
    remnant_value_per_m: Decimal
    per_order: MultiOrderPlan
    pooled: MultiOrderPlan
    assignment_bound: int
    exact_available: bool

    def payload(self) -> Payload:
        base, pooled, rate = self.per_order, self.pooled, self.remnant_value_per_m
        verdict = (
            "pooled_better" if pooled.objective() < base.objective()
            else "per_order_better" if base.objective() < pooled.objective()
            else "equal"
        )
        return {
            "orders": [
                {
                    "order": order.code,
                    "lay_length_m": str(order.lay_length_m),
                    "effective_lay_m": str(order.effective_lay_m(self.end_loss_m)),
                    "lays_required": order.lays_required,
                }
                for order in self.orders
            ],
            "end_loss_m": str(self.end_loss_m),
            "remnant_boundary_m": str(pooled.boundary_m),
            "objective_order": "shortfall_lays,waste_m,rolls_opened,-reusable_m,opened_m",
            "exact_roll_limit": EXACT_ROLL_LIMIT,
            "exact_assignment_bound_limit": POOLED_EXACT_BOUND,
            "assignment_bound": self.assignment_bound,
            "exact_available": self.exact_available,
            "optimality": "certified_exact" if self.exact_available else "sequential_uncertified",
            "verdict": verdict,
            "per_order": base.payload(rate),
            "pooled": pooled.payload(rate),
            "pooled_minus_per_order": {
                "shortfall_lays": pooled.shortfall_lays - base.shortfall_lays,
                "waste_m": str(pooled.waste_m - base.waste_m),
                "waste_saved_m": str(base.waste_m - pooled.waste_m),
                "rolls_opened": len(pooled.cuts) - len(base.cuts),
                "opened_m": str(pooled.opened_m - base.opened_m),
                "reusable_m": str(pooled.reusable_m - base.reusable_m),
                "reusable_remnant_value": str((pooled.reusable_m - base.reusable_m) * rate),
                "net_fabric_value": str(
                    ((pooled.opened_m - pooled.reusable_m)
                     - (base.opened_m - base.reusable_m)) * rate
                ),
            },
        }


def pooled_cutting_simulation(
    candidates: list[tuple[str, str, Decimal]],
    orders: tuple[OrderDemand, ...],
    end_loss_m: Decimal = Decimal(0),
    remnant_value_per_m: Decimal = Decimal(0),
) -> PooledSimulation:
    """Compare pooled against per-order cutting; pure, no writes.

    ``candidates`` is (roll code, shade lot, free metres) for the
    one fabric and colour every order shares. Rolls too short for
    the smallest effective lay serve no order and never appear.
    """
    if len(orders) < 2:
        raise out_of_range("pooled simulation needs at least two orders", field="pooled_orders")
    if len({order.code for order in orders}) != len(orders):
        raise out_of_range("pooled order codes must be unique", field="pooled_orders")
    for order in orders:
        _validate_inputs(order.lay_length_m, order.lays_required, end_loss_m)
    if not remnant_value_per_m.is_finite() or remnant_value_per_m < 0:
        raise out_of_range(
            "remnant_value_per_m must be finite and not negative",
            field="remnant_value_per_m",
        )
    boundary = min(order.effective_lay_m(end_loss_m) for order in orders)
    usable = _usable(candidates, boundary)
    # States are (roll, remaining lays per order) and each state
    # tries at most one distribution per remaining-lays combination,
    # so rolls x combinations^2 bounds the exact search's work.
    combinations = 1
    for order in orders:
        combinations *= order.lays_required + 1
    assignment_bound = max(len(usable), 1) * combinations * combinations
    exact_available = (
        len(usable) <= EXACT_ROLL_LIMIT and assignment_bound <= POOLED_EXACT_BOUND
    )
    pooled = (
        _exact_pooled_plan(usable, orders, end_loss_m)
        if exact_available
        else _sequential_plan(usable, orders, end_loss_m, shared_remnants=True)
    )
    return PooledSimulation(
        orders=orders,
        end_loss_m=end_loss_m,
        remnant_value_per_m=remnant_value_per_m,
        per_order=_sequential_plan(usable, orders, end_loss_m, shared_remnants=False),
        pooled=pooled,
        assignment_bound=assignment_bound,
        exact_available=exact_available,
    )
