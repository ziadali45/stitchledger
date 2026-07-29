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
worth stocking. Nothing here writes; every figure is derived from
the candidate rolls and the stated lay.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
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
