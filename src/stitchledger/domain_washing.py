"""Garment washing: recipes, liquor and chemical arithmetic, verdicts.

A wash recipe is a ratio, not a fixed dose: liquor volume scales with
garment weight at the declared liquor ratio, chemical scales with
liquor volume at the declared dose, and heating energy scales with
both. Planning a batch therefore computes all three from the recipe
so the store issues the right chemical quantity. Completion records
measured shrinkage against the recipe target; outside tolerance the
batch still completes, but its result is fail and the command answers
negative so the lot is held for review instead of flowing to finishing.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.errors import bad_transition, refuse
from stitchledger.records import create_record, fetch_record
from stitchledger.render import BoardResult, Payload, verdict_payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int

# Shrinkage within this band of target passes; wider means the pattern
# allowance no longer matches the washed garment.
SHRINKAGE_TOLERANCE_BP = 150
AMBIENT_C = 20


def _batch_arithmetic(recipe: dict[str, object], weight_kg: Decimal) -> dict[str, Decimal]:
    liquor_litres = weight_kg * row_decimal(recipe, "liquor_ratio")
    chemical_kg = liquor_litres * row_decimal(recipe, "dose_g_per_litre") / 1000
    heat_kwh = (
        liquor_litres * Decimal(max(row_int(recipe, "temp_c") - AMBIENT_C, 0)) * Decimal("4.186")
    ) / 3600
    return {"liquor_litres": v.quantize(liquor_litres, "0.1"),
        "chemical_kg": v.quantize(chemical_kg, "0.001"),
        "heat_kwh": v.quantize(heat_kwh, "0.01"),
    }


def plan_wash(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Plan a wash batch against an active recipe with computed inputs."""
    weight = v.decimal_range(raw.get("garment_weight_kg"), "garment_weight_kg", "0.01", "100000")
    with session.transaction():
        recipe = fetch_record(session, "wash-recipe", raw.get("recipe_id"))
        if recipe["status"] != "active":
            refuse("recipe_retired", f"wash recipe {recipe['code']} is retired")
        plan_wash_order = fetch_record(session, "purchase-order", raw.get("po_id"))
        if row_int(raw, "quantity") > row_int(plan_wash_order, "quantity"):
            refuse("quantity_exceeds_order",
                "wash quantity cannot exceed the order quantity",
                order_quantity=row_int(plan_wash_order, "quantity"),
            )
        record = create_record(session, entity("wash-batch"), raw)
        record.update(_batch_arithmetic(recipe, weight))
        record["recipe_code"] = recipe["code"]
        record["chemical_name"] = recipe["chemical_name"]
        record["cycle_minutes"] = recipe["cycle_minutes"]
        return record


def complete_wash(
    session: Session, batch_id: int, *, shrinkage_bp: int, completed_date: str, actor: str
) -> Payload:
    """Complete a running batch with measured shrinkage verdict."""
    measured = v.bp_range(shrinkage_bp, "shrinkage_bp")
    day = v.parse_date(completed_date, "completed_date")
    with session.transaction():
        batch = fetch_record(session, "wash-batch", batch_id)
        if batch["status"] != "running":
            raise bad_transition(f"wash batch is {batch['status']}; only running can complete")
        recipe = fetch_record(session, "wash-recipe", row_int(batch, "recipe_id"))
        target = row_int(recipe, "target_shrinkage_bp")
        deviation = abs(measured - target)
        result = "pass" if deviation <= SHRINKAGE_TOLERANCE_BP else "fail"
        session.update("wash_batches",
            batch_id,
            {
                "status": "done",
                "shrinkage_bp": measured,
                "result": result,
                "completed_date": day.isoformat(),
            },
            action="wash-batch.complete",
            expect={"status": "running"},
        )
        done = fetch_record(session, "wash-batch", batch_id)
        done["target_shrinkage_bp"] = target
        done["deviation_bp"] = deviation
        done["verdict"] = result
        return done


def fail_wash(session: Session, batch_id: int, *, reason: str, actor: str) -> Payload:
    """Fail a planned/running batch with a recorded reason."""
    text = v.require_text(reason, "reason")
    with session.transaction():
        batch = fetch_record(session, "wash-batch", batch_id)
        if batch["status"] not in ("planned", "running"):
            raise bad_transition(f"wash batch is {batch['status']}; cannot fail")
        session.update("wash_batches",
            batch_id,
            {"status": "failed", "result": text},
            action="wash-batch.fail",
            expect={"status": str(batch["status"])},
        )
        failed = fetch_record(session, "wash-batch", batch_id)
        failed["verdict"] = "failed"
        return failed


def recipe_cost(session: Session,
    recipe_id: int, *,
    quantity: int,
    garment_weight_kg: str,
    chemical_cents_per_kg: int,
    water_cents_per_1000l: int,
    energy_cents_per_kwh: int) -> Payload:
    """Price one wash batch: chemical, water and heating energy."""
    recipe_cost_pieces = v.positive_int(quantity, "quantity")
    weight = v.decimal_range(garment_weight_kg, "garment_weight_kg", "0.01", "100000")
    rates = (chemical_cents_per_kg, water_cents_per_1000l, energy_cents_per_kwh)
    if min(rates) < 0:
        refuse("negative_rate", "cost rates cannot be negative")
    recipe = fetch_record(session, "wash-recipe", recipe_id)
    amounts = _batch_arithmetic(recipe, weight)
    chemical_cents = amounts["chemical_kg"] * chemical_cents_per_kg
    water_cents = amounts["liquor_litres"] / 1000 * water_cents_per_1000l
    energy_cents = amounts["heat_kwh"] * energy_cents_per_kwh
    recipe_cost_total = chemical_cents + water_cents + energy_cents
    return verdict_payload( "priced",
        recipe_code=recipe["code"],
        quantity=recipe_cost_pieces,
        **amounts,
        chemical_cents=int(v.quantize(chemical_cents, "1")),
        water_cents=int(v.quantize(water_cents, "1")),
        energy_cents=int(v.quantize(energy_cents, "1")),
        total_cents=int(v.quantize(recipe_cost_total, "1")),
        total_usd=v.format_money(int(v.quantize(recipe_cost_total, "1"))),
        per_garment_cents=v.quantize(recipe_cost_total / recipe_cost_pieces, "0.01"),
    )


def wash_board(session: Session) -> BoardResult:
    """Wash load by process with pass rate on completed batches."""
    wash_rows = session.fetchall(
        "SELECT r.process,"
        " SUM(CASE WHEN b.status = 'planned' THEN b.quantity ELSE 0 END) AS planned_pieces,"
        " SUM(CASE WHEN b.status = 'running' THEN b.quantity ELSE 0 END) AS running_pieces,"
        " SUM(CASE WHEN b.status = 'done' THEN 1 ELSE 0 END) AS done_batches,"
        " SUM(CASE WHEN b.status = 'done' AND b.result = 'pass' THEN 1 ELSE 0 END) AS passed,"
        " SUM(CASE WHEN b.status = 'failed' THEN 1 ELSE 0 END) AS failed_batches"
        + rt.WASH_RECIPE_FROM +
        " GROUP BY r.process ORDER BY r.process"
    )
    board: list[Payload] = []
    for row in wash_rows:
        done = row_int(row, "done_batches")
        passed = row_int(row, "passed")
        board.append( { "process": row["process"],
                "planned_pieces": row_int(row, "planned_pieces"),
                "running_pieces": row_int(row, "running_pieces"),
                "done_batches": done,
                "passed": passed,
                "failed_batches": row_int(row, "failed_batches"),
                "pass_rate_pct": v.percent_text(passed, done) if done else "0.00",
            }
        )
    failed = sum(row_int(row, "failed_batches") for row in board)
    return ("failures" if failed else "clear"), {
        "rows": board,
        "planned_pieces": sum(row_int(row, "planned_pieces") for row in board),
        "running_pieces": sum(row_int(row, "running_pieces") for row in board),
    }


def shrinkage_trend(session: Session) -> BoardResult:
    """Measured shrinkage against target by recipe on completed batches."""
    shrinkage_trend_rows = session.fetchall(
        "SELECT r.code AS recipe_code, r.process, r.target_shrinkage_bp,"
        " COUNT(*) AS batches, dec_round(dec_avg(b.shrinkage_bp), 0) AS avg_shrinkage_bp,"
        " MIN(b.shrinkage_bp) AS min_shrinkage_bp, MAX(b.shrinkage_bp) AS max_shrinkage_bp,"
        " SUM(CASE WHEN b.result = 'pass' THEN 1 ELSE 0 END) AS passed" + rt.WASH_RECIPE_FROM +
        " WHERE b.status = 'done' GROUP BY r.id ORDER BY r.code"
    )
    trend: list[Payload] = []
    for row in shrinkage_trend_rows:
        avg = int(Decimal(str(row["avg_shrinkage_bp"] or 0)))
        deviation = abs(avg - row_int(row, "target_shrinkage_bp"))
        trend.append(
            {
                "recipe_code": row["recipe_code"],
                "process": row["process"],
                "batches": row_int(row, "batches"),
                "target_shrinkage_bp": row_int(row, "target_shrinkage_bp"),
                "avg_shrinkage_bp": avg,
                "min_shrinkage_bp": row_int(row, "min_shrinkage_bp"),
                "max_shrinkage_bp": row_int(row, "max_shrinkage_bp"),
                "passed": row_int(row, "passed"),
                "deviation_bp": deviation,
                "verdict": "within" if deviation <= SHRINKAGE_TOLERANCE_BP else "drift",
            }
        )
    drift = [row["recipe_code"] for row in trend if row["verdict"] == "drift"]
    return ("drift" if drift else "within"), {"rows": trend, "drifting_recipes": drift}


# --- Wash batch scheduling -------------------------------------------------
#
# One machine, starting clean, running the planned batches in some order.
# The cost of moving between batches is the changeover: draining,
# flushing and re-dosing when the recipe changes. Same recipe costs
# nothing; a new recipe in the same process with the same chemical is a
# minor change; sharing only the process or only the chemical is a
# medium change; changing both is a full clean. Three process pairs are
# incompatible -- bleach residue destroys enzyme and silicone finishes,
# and stone grit contaminates a silicone finish -- so they cost half as
# much again as a full clean. Each tier is a stated fraction of the
# declared full changeover (minutes and flush litres alike), so the
# operator tunes one number and the tiers follow.
#
# Sequencing minimises, lexicographically, late batches then total
# lateness (only when a deadline is declared), then changeover minutes,
# then flush litres; ties break on the batch-code sequence so the plan
# is deterministic. Up to EXACT_WASH_LIMIT batches a Held-Karp dynamic
# program proves the optimum; beyond it a multi-start nearest-neighbour
# search with bounded local improvement runs, and the gap to the
# minimum-spanning-tree lower bound on changeover is stated either way
# (a Hamiltonian path is a spanning tree, so the tree bounds it below).
# A batch heavier than the machine capacity cannot run as one load: it
# is named unschedulable and left out of the sequence, never split
# silently. Running, done and failed batches are not rescheduled.
# The simulation writes nothing.

EXACT_WASH_LIMIT = 12
_INCOMPATIBLE_PROCESSES = frozenset(
    {frozenset(pair) for pair in (("bleach", "enzyme"), ("bleach", "silicone"),
                                 ("stone", "silicone"))}
)
_CHANGEOVER_FACTOR = {
    "none": Decimal(0),
    "minor": Decimal("0.25"),
    "medium": Decimal("0.5"),
    "full": Decimal(1),
    "incompatible": Decimal("1.5"),
}


@dataclass(frozen=True)
class _WashJob:
    """One planned batch as the scheduler sees it, inputs precomputed."""

    code: str
    recipe_code: str
    process: str
    chemical_name: str
    quantity: int
    weight_kg: Decimal
    cycle_minutes: int
    liquor_litres: Decimal
    chemical_kg: Decimal
    heat_kwh: Decimal


# (changeover minutes, flush litres, kind) between two jobs.
_Changeover = tuple[Decimal, Decimal, str]
# (late count, total lateness, changeover minutes, flush litres).
_Objective = tuple[int, Decimal, Decimal, Decimal]


def _changeover_kind(previous: _WashJob, following: _WashJob) -> str:
    if previous.recipe_code == following.recipe_code:
        return "none"
    if frozenset((previous.process, following.process)) in _INCOMPATIBLE_PROCESSES:
        return "incompatible"
    same_process = previous.process == following.process
    same_chemical = previous.chemical_name == following.chemical_name
    if same_process and same_chemical:
        return "minor"
    if same_process or same_chemical:
        return "medium"
    return "full"


def _changeover_matrix(
    jobs: list[_WashJob], full_minutes: int, full_flush: Decimal
) -> list[list[_Changeover]]:
    matrix: list[list[_Changeover]] = []
    for previous in jobs:
        row: list[_Changeover] = []
        for following in jobs:
            kind = _changeover_kind(previous, following)
            factor = _CHANGEOVER_FACTOR[kind]
            row.append(
                (
                    v.quantize(Decimal(full_minutes) * factor, "0.01"),
                    v.quantize(full_flush * factor, "0.01"),
                    kind,
                )
            )
        matrix.append(row)
    return matrix


def _sequence_objective(
    sequence: list[int] | tuple[int, ...],
    jobs: list[_WashJob],
    matrix: list[list[_Changeover]],
    deadline: int,
) -> _Objective:
    elapsed = Decimal(0)
    changeover = Decimal(0)
    flush = Decimal(0)
    late_count = 0
    lateness = Decimal(0)
    previous: int | None = None
    for index in sequence:
        if previous is not None:
            minutes, litres, _kind = matrix[previous][index]
            elapsed += minutes
            changeover += minutes
            flush += litres
        elapsed += jobs[index].cycle_minutes
        if deadline and elapsed > deadline:
            late_count += 1
            lateness += elapsed - deadline
        previous = index
    return late_count, lateness, changeover, flush


def _exact_sequence(
    jobs: list[_WashJob], matrix: list[list[_Changeover]], deadline: int
) -> list[int]:
    """Held-Karp optimum; state carries the code sequence for tie-breaks."""
    # dp[(mask, last)] = (objective, codes, sequence)
    dp: dict[tuple[int, int], tuple[_Objective, tuple[str, ...], tuple[int, ...]]] = {}
    for index, job in enumerate(jobs):
        finish = Decimal(job.cycle_minutes)
        late = 1 if deadline and finish > deadline else 0
        objective = (late, finish - deadline if late else Decimal(0), Decimal(0), Decimal(0))
        dp[(1 << index, index)] = (objective, (job.code,), (index,))
    cycle_sums = [
        sum(jobs[i].cycle_minutes for i in range(len(jobs)) if mask & (1 << i))
        for mask in range(1 << len(jobs))
    ]
    for mask in range(1 << len(jobs)):
        for last in range(len(jobs)):
            state = dp.get((mask, last))
            if state is None:
                continue
            objective, codes, sequence = state
            for following in range(len(jobs)):
                if mask & (1 << following):
                    continue
                minutes, litres, _kind = matrix[last][following]
                changeover = objective[2] + minutes
                finish = Decimal(cycle_sums[mask | (1 << following)]) + changeover
                late = 1 if deadline and finish > deadline else 0
                candidate = (
                    (
                        objective[0] + late,
                        objective[1] + (finish - deadline if late else Decimal(0)),
                        changeover,
                        objective[3] + litres,
                    ),
                    (*codes, jobs[following].code),
                    (*sequence, following),
                )
                key = (mask | (1 << following), following)
                if key not in dp or candidate[:2] < dp[key][:2]:
                    dp[key] = candidate
    full = (1 << len(jobs)) - 1
    best = min(
        (dp[(full, last)] for last in range(len(jobs))),
        key=lambda state: state[:2],
    )
    return list(best[2])


def _nearest_neighbour(
    start: int, jobs: list[_WashJob], matrix: list[list[_Changeover]], deadline: int
) -> list[int]:
    sequence = [start]
    remaining = set(range(len(jobs))) - {start}
    elapsed = Decimal(jobs[start].cycle_minutes)
    while remaining:
        last = sequence[-1]

        def step_key(
            index: int, last: int = last, elapsed: Decimal = elapsed
        ) -> tuple[int, Decimal, Decimal, Decimal, str]:
            minutes, litres, _kind = matrix[last][index]
            finish = elapsed + minutes + jobs[index].cycle_minutes
            late = 1 if deadline and finish > deadline else 0
            return (
                late,
                finish - deadline if late else Decimal(0),
                minutes,
                litres,
                jobs[index].code,
            )

        following = min(remaining, key=step_key)
        elapsed += matrix[last][following][0] + jobs[following].cycle_minutes
        sequence.append(following)
        remaining.remove(following)
    return sequence


def _heuristic_sequence(
    jobs: list[_WashJob], matrix: list[list[_Changeover]], deadline: int
) -> list[int]:
    """Nearest neighbour from each recipe's first batch, then local search.

    Improvement moves are relocate, swap and segment reversal, scanned
    in that order and accepted first-improvement under a fixed
    evaluation budget, so large plans stay bounded and deterministic.
    """
    starts: dict[str, int] = {}
    for index in sorted(range(len(jobs)), key=lambda i: jobs[i].code):
        starts.setdefault(jobs[index].recipe_code, index)
    candidates = [_nearest_neighbour(s, jobs, matrix, deadline) for s in starts.values()]

    def rank(sequence: list[int]) -> tuple[_Objective, tuple[str, ...]]:
        return (
            _sequence_objective(sequence, jobs, matrix, deadline),
            tuple(jobs[i].code for i in sequence),
        )

    best = min(candidates, key=rank)
    if len(jobs) > 60:
        return best
    budget = 20_000
    improved = True
    while improved and budget > 0:
        improved = False
        current = rank(best)
        moves: list[list[int]] = []
        for i in range(len(best)):
            for j in range(len(best)):
                if i != j:
                    moved = best.copy()
                    moved.insert(j, moved.pop(i))
                    moves.append(moved)
        for i in range(len(best)):
            for j in range(i + 1, len(best)):
                swapped = best.copy()
                swapped[i], swapped[j] = swapped[j], swapped[i]
                moves.append(swapped)
                moves.append(best[:i] + best[i : j + 1][::-1] + best[j + 1 :])
        for candidate in moves:
            if budget <= 0:
                break
            budget -= 1
            if rank(candidate) < current:
                best = candidate
                improved = True
                break
    return best


def _changeover_lower_bound(matrix: list[list[_Changeover]]) -> Decimal:
    """Minimum spanning tree weight over changeover minutes (Prim)."""
    if len(matrix) < 2:
        return Decimal(0)
    in_tree = {0}
    total = Decimal(0)
    while len(in_tree) < len(matrix):
        minutes, following = min(
            (matrix[i][j][0], j)
            for i in in_tree
            for j in range(len(matrix))
            if j not in in_tree
        )
        total += minutes
        in_tree.add(following)
    return total


def wash_schedule(
    session: Session,
    *,
    machine_capacity_kg: str = "300",
    deadline_minutes: int = 0,
    changeover_minutes: int = 30,
    flush_litres: str = "500",
) -> BoardResult:
    """Sequence planned wash batches on one machine, minimising changeover.

    ``deadline_minutes`` of 0 declares no deadline; otherwise batches
    finishing after it are named late and avoiding lateness outranks
    saving changeover. Read-only simulation: no batch changes state.
    """
    capacity = v.decimal_range(machine_capacity_kg, "machine_capacity_kg", "0.01", "100000")
    deadline = v.nonnegative_int(deadline_minutes, "deadline_minutes", high=1_000_000)
    full_minutes = v.nonnegative_int(changeover_minutes, "changeover_minutes", high=10_080)
    full_flush = v.decimal_range(flush_litres, "flush_litres", "0", "100000", allow_zero=True)
    planned = session.fetchall(
        "SELECT b.code, b.quantity, b.garment_weight_kg, r.code AS recipe_code,"
        " r.process, r.chemical_name, r.liquor_ratio, r.dose_g_per_litre, r.temp_c,"
        " r.cycle_minutes" + rt.WASH_RECIPE_FROM +
        " WHERE b.status = 'planned' ORDER BY b.id"
    )
    status_counts = {
        str(row["status"]): row_int(row, "batches")
        for row in session.fetchall(
            "SELECT status, COUNT(*) AS batches FROM wash_batches GROUP BY status"
        )
    }
    jobs: list[_WashJob] = []
    unschedulable: list[Payload] = []
    for row in planned:
        weight = row_decimal(row, "garment_weight_kg")
        if weight > capacity:
            unschedulable.append(
                {
                    "batch": row["code"],
                    "recipe_code": row["recipe_code"],
                    "reason": "exceeds_machine_capacity",
                    "garment_weight_kg": weight,
                    "machine_capacity_kg": capacity,
                    "excess_kg": v.quantize(weight - capacity, "0.001"),
                }
            )
            continue
        amounts = _batch_arithmetic(row, weight)
        jobs.append(
            _WashJob(
                code=str(row["code"]),
                recipe_code=str(row["recipe_code"]),
                process=str(row["process"]),
                chemical_name=str(row["chemical_name"]),
                quantity=row_int(row, "quantity"),
                weight_kg=weight,
                cycle_minutes=row_int(row, "cycle_minutes"),
                liquor_litres=amounts["liquor_litres"],
                chemical_kg=amounts["chemical_kg"],
                heat_kwh=amounts["heat_kwh"],
            )
        )
    matrix = _changeover_matrix(jobs, full_minutes, full_flush)
    if not jobs:
        sequence: list[int] = []
        method = "none"
    elif len(jobs) <= EXACT_WASH_LIMIT:
        sequence = _exact_sequence(jobs, matrix, deadline)
        method = "exact"
    else:
        sequence = _heuristic_sequence(jobs, matrix, deadline)
        method = "heuristic"
    rows: list[Payload] = []
    late_batches: list[Payload] = []
    elapsed = Decimal(0)
    previous: int | None = None
    kind_counts: dict[str, int] = {}
    for position, index in enumerate(sequence, start=1):
        job = jobs[index]
        minutes, litres, kind = (
            matrix[previous][index] if previous is not None else (Decimal(0), Decimal(0), "none")
        )
        if previous is not None:
            kind_counts[kind] = kind_counts.get(kind, 0) + 1
        start = elapsed + minutes
        finish = start + job.cycle_minutes
        lateness = finish - deadline if deadline and finish > deadline else Decimal(0)
        if lateness:
            late_batches.append(
                {
                    "batch": job.code,
                    "finish_minute": v.quantize(finish, "0.01"),
                    "lateness_minutes": v.quantize(lateness, "0.01"),
                }
            )
        rows.append(
            {
                "position": position,
                "batch": job.code,
                "recipe_code": job.recipe_code,
                "process": job.process,
                "chemical_name": job.chemical_name,
                "quantity": job.quantity,
                "garment_weight_kg": job.weight_kg,
                "capacity_utilisation_pct": v.quantize(job.weight_kg * 100 / capacity, "0.01"),
                "cycle_minutes": job.cycle_minutes,
                "changeover_before_minutes": v.quantize(minutes, "0.01"),
                "changeover_kind": kind,
                "flush_litres": v.quantize(litres, "0.01"),
                "start_minute": v.quantize(start, "0.01"),
                "finish_minute": v.quantize(finish, "0.01"),
                "liquor_litres": job.liquor_litres,
                "chemical_kg": job.chemical_kg,
                "heat_kwh": job.heat_kwh,
                "late": bool(lateness),
                "lateness_minutes": v.quantize(lateness, "0.01"),
            }
        )
        elapsed = finish
        previous = index
    objective = _sequence_objective(sequence, jobs, matrix, deadline)
    baseline = _sequence_objective(list(range(len(jobs))), jobs, matrix, deadline)
    cycle_total = sum(job.cycle_minutes for job in jobs)
    liquor_total = sum((job.liquor_litres for job in jobs), Decimal(0))
    chemical_by_name: dict[str, tuple[int, Decimal]] = {}
    for job in jobs:
        batches, kilograms = chemical_by_name.get(job.chemical_name, (0, Decimal(0)))
        chemical_by_name[job.chemical_name] = (batches + 1, kilograms + job.chemical_kg)
    lower_bound = _changeover_lower_bound(matrix)
    bound_gap = objective[2] - lower_bound
    total_weight = sum((job.weight_kg for job in jobs), Decimal(0))
    if unschedulable:
        verdict = "over_capacity"
    elif late_batches:
        verdict = "late"
    elif not jobs:
        verdict = "empty"
    else:
        verdict = "scheduled"
    return verdict, {
        "method": method,
        "exact_limit": EXACT_WASH_LIMIT,
        "initial_state": "clean",
        "status_filter": "planned",
        "objective": (
            "late_count,total_lateness,changeover_minutes,flush_litres"
            if deadline
            else "changeover_minutes,flush_litres"
        ),
        "machine_capacity_kg": capacity,
        "deadline_minutes": deadline,
        "changeover_minutes": full_minutes,
        "flush_litres": full_flush,
        "batches_planned": len(planned),
        "batches_scheduled": len(jobs),
        "batches_unschedulable": len(unschedulable),
        "running_batches_excluded": status_counts.get("running", 0),
        "done_batches_excluded": status_counts.get("done", 0),
        "failed_batches_excluded": status_counts.get("failed", 0),
        "sequence": [jobs[index].code for index in sequence],
        "rows": rows,
        "unschedulable": unschedulable,
        "changeover_kinds": {kind: kind_counts[kind] for kind in _CHANGEOVER_FACTOR
                             if kind in kind_counts},
        "total_quantity": sum(job.quantity for job in jobs),
        "total_garment_weight_kg": v.quantize(total_weight, "0.001"),
        "capacity_utilisation_pct": (
            v.quantize(total_weight * 100 / (capacity * len(jobs)), "0.01")
            if jobs else Decimal("0.00")
        ),
        "cycle_minutes_total": cycle_total,
        "changeover_minutes_total": v.quantize(objective[2], "0.01"),
        "makespan_minutes": v.quantize(elapsed, "0.01"),
        "baseline_sequence": [job.code for job in jobs],
        "baseline_changeover_minutes": v.quantize(baseline[2], "0.01"),
        "baseline_makespan_minutes": v.quantize(Decimal(cycle_total) + baseline[2], "0.01"),
        "baseline_late_count": baseline[0],
        "changeover_saved_minutes": v.quantize(baseline[2] - objective[2], "0.01"),
        "lower_bound_changeover_minutes": v.quantize(lower_bound, "0.01"),
        "bound_gap_minutes": v.quantize(bound_gap, "0.01"),
        "bound_gap_pct": (
            v.quantize(bound_gap * 100 / lower_bound, "0.01")
            if lower_bound else (Decimal("0.00") if not bound_gap else None)
        ),
        "liquor_litres_total": v.quantize(liquor_total, "0.1"),
        "flush_litres_total": v.quantize(objective[3], "0.01"),
        "water_litres_total": v.quantize(liquor_total + objective[3], "0.01"),
        "chemical_kg_total": v.quantize(
            sum((job.chemical_kg for job in jobs), Decimal(0)), "0.001"
        ),
        "chemical_totals": [
            {"chemical_name": name, "batches": chemical_by_name[name][0],
             "chemical_kg": chemical_by_name[name][1]}
            for name in sorted(chemical_by_name)
        ],
        "heat_kwh_total": v.quantize(sum((job.heat_kwh for job in jobs), Decimal(0)), "0.01"),
        "late_count": len(late_batches),
        "late_batches": late_batches,
        "total_lateness_minutes": v.quantize(objective[1], "0.01"),
        "slack_minutes": v.quantize(Decimal(deadline) - elapsed, "0.01") if deadline else None,
    }
