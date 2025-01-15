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

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record
from stitchledger.render import Payload, verdict_payload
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
    return {
        "liquor_litres": v.quantize(liquor_litres, "0.1"),
        "chemical_kg": v.quantize(chemical_kg, "0.001"),
        "heat_kwh": v.quantize(heat_kwh, "0.01"),
    }


def plan_wash(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Plan a wash batch against an active recipe with computed inputs."""
    weight = v.decimal_range(raw.get("garment_weight_kg"), "garment_weight_kg", "0.01", "100000")
    with session.transaction():
        recipe = get_record(session, entity("wash-recipe"), raw.get("recipe_id"))
        if recipe["status"] != "active":
            raise refused("recipe_retired", f"wash recipe {recipe['code']} is retired")
        plan_wash_order = get_record(session, entity("purchase-order"), raw.get("po_id"))
        if row_int(raw, "quantity") > row_int(plan_wash_order, "quantity"):
            raise refused(
                "quantity_exceeds_order",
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
        batch = get_record(session, entity("wash-batch"), batch_id)
        if batch["status"] != "running":
            raise refused(
                "bad_transition", f"wash batch is {batch['status']}; only running can complete"
            )
        recipe = get_record(session, entity("wash-recipe"), row_int(batch, "recipe_id"))
        target = row_int(recipe, "target_shrinkage_bp")
        deviation = abs(measured - target)
        result = "pass" if deviation <= SHRINKAGE_TOLERANCE_BP else "fail"
        session.update(
            "wash_batches",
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
        done = get_record(session, entity("wash-batch"), batch_id)
        done["target_shrinkage_bp"] = target
        done["deviation_bp"] = deviation
        done["verdict"] = result
        return done


def fail_wash(session: Session, batch_id: int, *, reason: str, actor: str) -> Payload:
    """Fail a planned/running batch with a recorded reason."""
    text = v.require_text(reason, "reason")
    with session.transaction():
        batch = get_record(session, entity("wash-batch"), batch_id)
        if batch["status"] not in ("planned", "running"):
            raise refused("bad_transition", f"wash batch is {batch['status']}; cannot fail")
        session.update(
            "wash_batches",
            batch_id,
            {"status": "failed", "result": text},
            action="wash-batch.fail",
            expect={"status": str(batch["status"])},
        )
        failed = get_record(session, entity("wash-batch"), batch_id)
        failed["verdict"] = "failed"
        return failed


def recipe_cost(
    session: Session,
    recipe_id: int,
    *,
    quantity: int,
    garment_weight_kg: str,
    chemical_cents_per_kg: int,
    water_cents_per_1000l: int,
    energy_cents_per_kwh: int,
) -> Payload:
    """Price one wash batch: chemical, water and heating energy."""
    recipe_cost_pieces = v.positive_int(quantity, "quantity")
    weight = v.decimal_range(garment_weight_kg, "garment_weight_kg", "0.01", "100000")
    rates = (chemical_cents_per_kg, water_cents_per_1000l, energy_cents_per_kwh)
    if min(rates) < 0:
        raise refused("negative_rate", "cost rates cannot be negative")
    recipe = get_record(session, entity("wash-recipe"), recipe_id)
    amounts = _batch_arithmetic(recipe, weight)
    chemical_cents = amounts["chemical_kg"] * chemical_cents_per_kg
    water_cents = amounts["liquor_litres"] / 1000 * water_cents_per_1000l
    energy_cents = amounts["heat_kwh"] * energy_cents_per_kwh
    recipe_cost_total = chemical_cents + water_cents + energy_cents
    return {
        "recipe_code": recipe["code"],
        "quantity": recipe_cost_pieces,
        **amounts,
        "chemical_cents": int(v.quantize(chemical_cents, "1")),
        "water_cents": int(v.quantize(water_cents, "1")),
        "energy_cents": int(v.quantize(energy_cents, "1")),
        "total_cents": int(v.quantize(recipe_cost_total, "1")),
        "total_usd": v.format_money(int(v.quantize(recipe_cost_total, "1"))),
        "per_garment_cents": v.quantize(recipe_cost_total / recipe_cost_pieces, "0.01"),
        "verdict": "priced",
    }


def wash_board(session: Session) -> Payload:
    """Wash load by process with pass rate on completed batches."""
    wash_rows = session.fetchall(
        "SELECT r.process,"
        " SUM(CASE WHEN b.status = 'planned' THEN b.quantity ELSE 0 END) AS planned_pieces,"
        " SUM(CASE WHEN b.status = 'running' THEN b.quantity ELSE 0 END) AS running_pieces,"
        " SUM(CASE WHEN b.status = 'done' THEN 1 ELSE 0 END) AS done_batches,"
        " SUM(CASE WHEN b.status = 'done' AND b.result = 'pass' THEN 1 ELSE 0 END) AS passed,"
        " SUM(CASE WHEN b.status = 'failed' THEN 1 ELSE 0 END) AS failed_batches"
        " FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id"
        " GROUP BY r.process ORDER BY r.process"
    )
    board: list[Payload] = []
    for row in wash_rows:
        done = row_int(row, "done_batches")
        passed = row_int(row, "passed")
        board.append(
            {
                "process": row["process"],
                "planned_pieces": row_int(row, "planned_pieces"),
                "running_pieces": row_int(row, "running_pieces"),
                "done_batches": done,
                "passed": passed,
                "failed_batches": row_int(row, "failed_batches"),
                "pass_rate_pct": v.percent_text(passed, done) if done else "0.00",
            }
        )
    failed = sum(row_int(row, "failed_batches") for row in board)
    return verdict_payload(
        "failures" if failed else "clear",
        rows=board,
        planned_pieces=sum(row_int(row, "planned_pieces") for row in board),
        running_pieces=sum(row_int(row, "running_pieces") for row in board),
    )


def shrinkage_trend(session: Session) -> Payload:
    """Measured shrinkage against target by recipe on completed batches."""
    shrinkage_trend_rows = session.fetchall(
        "SELECT r.code AS recipe_code, r.process, r.target_shrinkage_bp,"
        " COUNT(*) AS batches, ROUND(AVG(b.shrinkage_bp)) AS avg_shrinkage_bp,"
        " MIN(b.shrinkage_bp) AS min_shrinkage_bp, MAX(b.shrinkage_bp) AS max_shrinkage_bp,"
        " SUM(CASE WHEN b.result = 'pass' THEN 1 ELSE 0 END) AS passed"
        " FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id"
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
    return verdict_payload("drift" if drift else "within", rows=trend, drifting_recipes=drift)
