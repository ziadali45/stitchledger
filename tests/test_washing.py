"""Washing outcomes: recipe arithmetic, shrinkage verdicts, board."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import Cli

from stitchledger.engine import run_calc
from stitchledger.errors import StitchError


def recipe(cli: Cli, code: str = "WR-ENZ", **overrides: object) -> dict:
    fields: dict[str, object] = {
        "code": code,
        "name": "Enzyme wash",
        "process": "enzyme",
        "liquor_ratio": "8",
        "temp_c": 60,
        "cycle_minutes": 45,
        "chemical_name": "cellulase",
        "dose_g_per_litre": "2.5",
        "target_shrinkage_bp": 300,
    }
    fields.update(overrides)
    return cli.ok("wash-recipe create", **fields)


def batch(cli: Cli, code: str = "WB-1", **overrides: object) -> dict:
    fields: dict[str, object] = {
        "code": code,
        "po_id": "PO-1",
        "recipe_id": "WR-ENZ",
        "quantity": 1000,
        "garment_weight_kg": "250",
    }
    fields.update(overrides)
    return cli.ok("wash-batch create", **fields)


def run_batch(cli: Cli, code: str, shrinkage: int, date: str = "2026-03-10") -> tuple[int, dict]:
    cli.ok("wash-batch transition", key=code, to="running")
    code_exit, payload, _ = cli.run(
        "wash-batch",
        "complete",
        "--key",
        code,
        "--shrinkage-bp",
        str(shrinkage),
        "--completed-date",
        date,
    )
    return code_exit, payload


def test_plan_computes_liquor_chemical_and_heat(factory: Cli) -> None:
    recipe(factory)
    planned = batch(factory)
    assert planned["liquor_litres"] == Decimal("2000.0")
    assert planned["chemical_kg"] == Decimal("5.000")
    assert planned["heat_kwh"] == Decimal("93.02")
    assert planned["chemical_name"] == "cellulase"
    assert planned["status"] == "planned"


def test_plan_refuses_retired_recipe_and_over_quantity(factory: Cli) -> None:
    recipe(factory)
    over = factory.refused(
        "wash-batch create",
        code="WB-X",
        po_id="PO-1",
        recipe_id="WR-ENZ",
        quantity=1001,
        garment_weight_kg="250",
    )
    assert over["error"] == "quantity_exceeds_order"
    factory.ok("wash-recipe transition", key="WR-ENZ", to="retired")
    retired = factory.refused(
        "wash-batch create",
        code="WB-Y",
        po_id="PO-1",
        recipe_id="WR-ENZ",
        quantity=100,
        garment_weight_kg="25",
    )
    assert retired["error"] == "recipe_retired"


def test_complete_pass_and_fail_verdicts(factory: Cli) -> None:
    recipe(factory)
    batch(factory, "WB-1", quantity=500, garment_weight_kg="125")
    code, done = run_batch(factory, "WB-1", 320)
    assert code == 0
    assert done["result"] == "pass"
    assert done["deviation_bp"] == 20
    batch(factory, "WB-2", quantity=500, garment_weight_kg="125")
    code, done = run_batch(factory, "WB-2", 600)
    assert code == 1  # completed but failed tolerance: lot held
    assert done["status"] == "done"
    assert done["result"] == "fail"
    assert done["deviation_bp"] == 300
    again = factory.refused(
        "wash-batch complete", key="WB-2", shrinkage_bp=300, completed_date="2026-03-11"
    )
    assert again["error"] == "bad_transition"


def test_complete_requires_running_and_generic_cannot(factory: Cli) -> None:
    recipe(factory)
    batch(factory)
    early = factory.refused(
        "wash-batch complete", key="WB-1", shrinkage_bp=300, completed_date="2026-03-10"
    )
    assert early["error"] == "bad_transition"
    code, _, _ = factory.run("wash-batch", "transition", "--key", "WB-1", "--to", "done")
    assert code == 2
    code, _, _ = factory.run("wash-batch", "update", "--key", "WB-1", "--shrinkage-bp", "300")
    assert code == 2


def test_fail_batch_records_reason(factory: Cli) -> None:
    recipe(factory)
    batch(factory)
    factory.ok("wash-batch transition", key="WB-1", to="running")
    failed = factory.ok("wash-batch fail", key="WB-1", reason="machine breakdown mid-cycle")
    assert failed["status"] == "failed"
    assert failed["result"] == "machine breakdown mid-cycle"
    code, board, _ = factory.run("wash", "board")
    assert code == 1
    assert board["verdict"] == "failures"
    assert board["rows"][0]["failed_batches"] == 1


def test_recipe_cost_exact(factory: Cli) -> None:
    recipe(factory)
    cost = factory.ok(
        "wash-recipe cost",
        key="WR-ENZ",
        quantity=1000,
        garment_weight_kg="250",
        chemical_cents_per_kg=800,
        water_cents_per_1000l=150,
        energy_cents_per_kwh=12,
    )
    assert cost["chemical_cents"] == 4000
    assert cost["water_cents"] == 300
    assert cost["energy_cents"] == 1116
    assert cost["total_cents"] == 5416
    assert cost["per_garment_cents"] == Decimal("5.42")


def test_board_and_shrinkage_trend(factory: Cli) -> None:
    recipe(factory)
    batch(factory, "WB-1", quantity=500, garment_weight_kg="125")
    run_batch(factory, "WB-1", 320)
    batch(factory, "WB-2", quantity=500, garment_weight_kg="125")
    board = factory.ok("wash board")
    row = board["rows"][0]
    assert row["process"] == "enzyme"
    assert row["planned_pieces"] == 500
    assert row["done_batches"] == 1
    assert float(row["pass_rate_pct"]) == 100.0
    trend = factory.ok("wash shrinkage")
    assert trend["verdict"] == "within"
    assert trend["rows"][0]["avg_shrinkage_bp"] == 320
    run_batch(factory, "WB-2", 900)
    code, trend, _ = factory.run("wash", "shrinkage")
    assert code == 1
    assert trend["drifting_recipes"] == ["WR-ENZ"]
    assert trend["rows"][0]["avg_shrinkage_bp"] == 610


def test_wash_reports(factory: Cli) -> None:
    recipe(factory)
    batch(factory, "WB-1", quantity=500, garment_weight_kg="125")
    run_batch(factory, "WB-1", 320)
    by_recipe = factory.ok("report run", name="wash-batches-by-recipe", as_of="2026-03-20")
    assert by_recipe["rows"][0]["pieces"] == 500
    pass_rate = factory.ok("report run", name="wash-pass-rate", as_of="2026-03-20")
    assert pass_rate["rows"][0]["passed"] == 1
    assert pass_rate["rows"][0]["avg_shrinkage_bp"] == 320
    by_process = factory.ok("report run", name="recipes-by-process", as_of="2026-03-20")
    assert by_process["rows"][0]["avg_cycle_minutes"] == 45


def test_washing_calculators() -> None:
    liquor = run_calc(
        "liquor-volume",
        {"garment_weight_kg": "250", "liquor_ratio": "8", "dose_g_per_litre": "2.5"},
    )
    assert liquor["liquor_litres"] == Decimal("2000.0")
    assert liquor["chemical_kg"] == Decimal("5.000")
    energy = run_calc("wash-energy", {"liquor_litres": "2000", "temp_c": 60})
    assert energy["heat_kwh"] == Decimal("93.02")
    compensation = run_calc("shrinkage-compensation", {"target_cm": "100", "shrinkage_bp": 500})
    assert compensation["cut_cm"] == Decimal("105.26")
    assert compensation["allowance_cm"] == Decimal("5.26")
    capacity = run_calc(
        "wash-cycle-capacity",
        {
            "cycle_minutes": 45,
            "handling_minutes": 15,
            "shift_minutes": 480,
            "load_kg": "250",
            "garment_weight_kg": "0.25",
        },
    )
    assert capacity["batches_per_shift"] == 8
    assert capacity["pieces_per_shift"] == 8000
    with pytest.raises(StitchError):
        run_calc("wash-energy", {"liquor_litres": "100", "temp_c": 10, "ambient_c": 20})
