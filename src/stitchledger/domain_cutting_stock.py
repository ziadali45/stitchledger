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
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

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
        return {
            "roll": self.code,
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
        return sum(
            (
                cut.remnant_m
                for cut in self.cuts
                if Decimal(0) < cut.remnant_m < self.effective_lay_m
            ),
            Decimal(0),
        )

    @property
    def reusable_m(self) -> Decimal:
        return sum(
            (cut.remnant_m for cut in self.cuts if cut.remnant_m >= self.effective_lay_m),
            Decimal(0),
        )

    def objective(self) -> tuple[int, Decimal, int, Decimal, Decimal]:
        """Lexicographic cost: shortfall, stranded, rolls, -reusable, used."""
        return (self.shortfall_lays, self.stranded_m, len(self.cuts), -self.reusable_m, self.used_m)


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


def _exact_plan(
    candidates: list[tuple[str, str, Decimal]], effective_lay_m: Decimal, lays_required: int
) -> CuttingStockPlan:
    """Branch over lays per roll; exact within the candidate limit.

    Rolls are visited in code order and lay counts from high to low,
    so the first plan reaching an objective is deterministic. A
    branch that cannot beat the incumbent shortfall even by taking
    every remaining lay is pruned; stranded metres only grow as cuts
    are added, which prunes branches already worse than incumbent
    on the first two objective legs.
    """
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
            if best is None or plan.objective() < best.objective():
                best = plan
            return
        if best is not None:
            reachable = lays_done + suffix_capacity[index]
            if max(lays_required - reachable, 0) > best.shortfall_lays:
                return
            partial_stranded = sum(
                (cut.remnant_m for cut in chosen if Decimal(0) < cut.remnant_m < effective_lay_m),
                Decimal(0),
            )
            if (
                max(lays_required - reachable, 0) == best.shortfall_lays
                and partial_stranded > best.stranded_m
            ):
                return
        code, shade_lot, free_m = candidates[index]
        most = min(_max_lays(free_m, effective_lay_m), lays_required - lays_done)
        for lays in range(most, -1, -1):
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
    candidates: list[tuple[str, str, Decimal]], effective_lay_m: Decimal, lays_required: int
) -> CuttingStockPlan:
    """Best-fit greedy for large candidate sets, named as such.

    Rolls are ranked by the remnant a full cut would strand, then by
    free metres, so near-exact rolls are opened before rolls that
    would leave a short remnant. The last roll taken contributes
    only the lays still required.
    """

    def rank(candidate: tuple[str, str, Decimal]) -> tuple[Decimal, Decimal, str]:
        code, _shade, free_m = candidate
        lays = _max_lays(free_m, effective_lay_m)
        remnant = free_m - effective_lay_m * lays
        stranded = remnant if Decimal(0) < remnant < effective_lay_m else Decimal(0)
        return (stranded, free_m, code)

    cuts: list[RollCut] = []
    lays_done = 0
    for code, shade_lot, free_m in sorted(candidates, key=rank):
        if lays_done >= lays_required:
            break
        lays = min(_max_lays(free_m, effective_lay_m), lays_required - lays_done)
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
    if lay_length_m <= 0:
        raise out_of_range("lay_length_m must be positive", field="lay_length_m")
    if lays_required <= 0:
        raise out_of_range("lays_required must be positive", field="lays_required")
    if end_loss_m < 0:
        raise out_of_range("end_loss_m must not be negative", field="end_loss_m")
    effective = lay_length_m + end_loss_m
    usable = sorted(
        (candidate for candidate in candidates if candidate[2] >= effective),
        key=lambda candidate: candidate[0],
    )
    if len(usable) <= EXACT_ROLL_LIMIT:
        return _exact_plan(usable, effective, lays_required)
    return _greedy_plan(usable, effective, lays_required)
