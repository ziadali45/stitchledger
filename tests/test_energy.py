"""Energy outcomes: baseline, derived consumption, rollback refusal, board."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli, produce, report

from stitchledger.engine import run_calc


def meter(cli: Cli) -> None:
    cli.ok(
        "utility-meter create",
        code="ELEC-1",
        name="Main electricity",
        kind="electricity",
        unit="kWh",
        rate_cents_per_unit="0.12",
    )


def reading(cli: Cli, code: str, day: str, value: str) -> dict:
    return cli.ok(
        "meter-reading create", code=code, meter_id="ELEC-1", reading_date=day, value=value
    )


def test_baseline_then_derived_consumption(factory: Cli) -> None:
    meter(factory)
    baseline = reading(factory, "RD-1", "2026-02-28", "10000")
    assert baseline["verdict"] == "baseline"
    assert baseline["consumption"] == "0"
    assert baseline["cost_cents"] == 0
    march = reading(factory, "RD-2", "2026-03-31", "15000")
    assert march["verdict"] == "recorded"
    assert march["consumption"] == "5000"
    assert march["cost_cents"] == 60000
    history = factory.ok("utility-meter history", key="ELEC-1")
    assert history["total_consumption"] == "5000.00"
    assert history["total_cost_cents"] == 60000
    assert len(history["readings"]) == 2


def test_rollback_and_out_of_order_refused(factory: Cli) -> None:
    meter(factory)
    reading(factory, "RD-1", "2026-02-28", "10000")
    refused = factory.refused(
        "meter-reading create",
        code="RD-2",
        meter_id="ELEC-1",
        reading_date="2026-03-31",
        value="9000",
    )
    assert refused["error"] == "reading_rollback"
    refused = factory.refused(
        "meter-reading create",
        code="RD-3",
        meter_id="ELEC-1",
        reading_date="2026-02-01",
        value="11000",
    )
    assert refused["error"] == "reading_out_of_order"
    factory.ok("utility-meter transition", key="ELEC-1", to="retired")
    refused = factory.refused(
        "meter-reading create",
        code="RD-4",
        meter_id="ELEC-1",
        reading_date="2026-03-31",
        value="11000",
    )
    assert refused["error"] == "meter_retired"


def test_energy_board_cost_per_piece(factory: Cli) -> None:
    meter(factory)
    reading(factory, "RD-1", "2026-02-28", "10000")
    reading(factory, "RD-2", "2026-03-31", "15000")
    produce(factory, 1000, entry_date="2026-03-20")
    board = factory.ok("energy board", period="2026-03")
    assert board["total_cost_cents"] == 60000
    assert board["produced_pieces"] == 1000
    assert board["cost_per_piece_cents"] == "60.00"
    assert board["utilities"][0]["consumption"] == "5000.00"
    code, empty, _ = factory.run("energy", "board", "--period", "2026-01")
    assert code == 1
    assert empty["verdict"] == "empty"
    assert empty["cost_per_piece_cents"] is None
    rows = report(factory, "utility-by-meter")["rows"]
    assert rows[0]["meter"] == "ELEC-1"
    assert rows[0]["cost_cents"] == 60000
    rows = report(factory, "meter-readings-recent")["rows"]
    assert rows[0]["last_reading"] == "2026-03-31"
    assert rows[0]["days_since"] == -11


def test_energy_calculators() -> None:
    result = run_calc(
        "energy-per-garment",
        {
            "electricity_kwh": "5000",
            "rate_cents_per_kwh": 12,
            "other_utility_cents": 10000,
            "garments": 10000,
        },
    )
    assert result["total_utility_cents"] == 70000
    assert result["kwh_per_garment"] == Decimal("0.5000")
    assert result["cost_per_garment_cents"] == Decimal("7.00")
    carbon = run_calc(
        "carbon-footprint",
        {
            "electricity_kwh": "5000",
            "grid_kg_co2_per_kwh": "0.5",
            "diesel_litres": "100",
            "garments": 10000,
        },
    )
    assert carbon["total_kg_co2"] == Decimal("2768.00")
    assert carbon["kg_co2_per_garment"] == Decimal("0.2768")
