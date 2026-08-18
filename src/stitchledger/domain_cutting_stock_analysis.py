"""Cutting-stock analysis: what a plan costs and what it leaves.

Waste and marker utilisation per lay, the greedy plan beside the
exact one where the exact bound allows certifying the gap, a
forecast of the remnants the plan generates, and an optional
minimum-remnant simulation -- refuse to generate a remnant below a
stated size and read the trade-off between waste now and remnants
worth stocking. Nothing here writes; every figure is derived from
the candidate rolls and the stated lays.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_cutting_stock import (
    EXACT_ROLL_LIMIT,
    CuttingStockPlan,
    greedy_plan,
    max_lays,
    solve_cutting_stock,
    usable_rolls,
    validate_cutting_inputs,
)
from stitchledger.render import Payload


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
            future_lays = max_lays(cut.remnant_m, effective) if cut.remnant_m else 0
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
    validate_cutting_inputs(lay_length_m, lays_required, end_loss_m, min_remnant_m)
    effective = lay_length_m + end_loss_m
    usable = usable_rolls(candidates, effective)
    plan = solve_cutting_stock(usable, effective, lays_required)
    exact = plan if len(usable) <= EXACT_ROLL_LIMIT else None
    greedy = plan if exact is None else greedy_plan(usable, effective, lays_required)
    assignment_bound = 1
    for _code, _shade, free_m in usable:
        assignment_bound *= min(max_lays(free_m, effective), lays_required) + 1
    max_capacity = max((max_lays(free, effective) for _c, _s, free in usable), default=0)
    rolls_lower_bound = (
        -(-plan.lays_planned // max_capacity) if plan.lays_planned and max_capacity else 0
    )
    simulation = (
        MinRemnantSimulation(
            min_remnant_m=min_remnant_m,
            baseline=plan,
            simulated=solve_cutting_stock(usable, effective, lays_required, min_remnant_m),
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
