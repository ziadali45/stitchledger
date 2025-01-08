"""Peak demand, wash process load and meter freshness outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def reading(factory: Cli, code: str, day: str, value: str, meter: str = "ELEC-1") -> None:
    factory.create("meter-reading", code=code, meter_id=meter, reading_date=day, value=value)


def test_peak_demand_spike(factory: Cli) -> None:
    factory.create("utility-meter", code="ELEC-1")
    reading(factory, "RD-0", "2026-02-28", "10000")
    reading(factory, "RD-1", "2026-03-07", "10100")
    reading(factory, "RD-2", "2026-03-14", "10200")
    reading(factory, "RD-3", "2026-03-21", "10600")
    reading(factory, "RD-4", "2026-03-28", "10700")
    peak_demand_payload = factory.negative("energy peak-demand", period="2026-03")
    assert peak_demand_payload["verdict"] == "peak_spike_present"
    assert peak_demand_payload["spike_meters"] == ["ELEC-1"]
    (peak_demand_row,) = peak_demand_payload["rows"]
    # Intervals 100/100/400/100: total 700, average 175, peak 400.
    assert peak_demand_row["readings"] == 4
    assert peak_demand_row["consumption"] == "700.000"
    assert peak_demand_row["average_interval"] == "175.000"
    assert peak_demand_row["peak_interval"] == "400.000"
    assert peak_demand_row["peak_ratio"] == "2.29"
    assert peak_demand_row["peak_share_pct"] == "57.14"
    assert peak_demand_row["cost_cents"] == 8400
    assert peak_demand_row["spike"] is True
    assert peak_demand_payload["total_cost_cents"] == 8400


def test_peak_demand_steady_and_empty(factory: Cli) -> None:
    peak_demand_payload = factory.ok("energy peak-demand", period="2026-03")
    assert peak_demand_payload["verdict"] == "no_readings"
    assert peak_demand_payload["meters"] == 0
    factory.create("utility-meter", code="ELEC-1")
    reading(factory, "RD-0", "2026-02-28", "10000")
    reading(factory, "RD-1", "2026-03-07", "10100")
    reading(factory, "RD-2", "2026-03-14", "10200")
    reading(factory, "RD-3", "2026-03-21", "10300")
    peak_demand_payload = factory.ok("energy peak-demand", period="2026-03")
    assert peak_demand_payload["verdict"] == "steady"
    (peak_demand_row,) = peak_demand_payload["rows"]
    assert peak_demand_row["peak_ratio"] == "1.00"
    assert peak_demand_row["spike"] is False


def test_peak_demand_two_readings_never_spike(factory: Cli) -> None:
    factory.create("utility-meter", code="ELEC-1")
    reading(factory, "RD-0", "2026-02-28", "10000")
    reading(factory, "RD-1", "2026-03-07", "10010")
    reading(factory, "RD-2", "2026-03-14", "11010")
    peak_demand_payload = factory.ok("energy peak-demand", period="2026-03")
    # Ratio is high but two intervals cannot establish a peak pattern.
    assert peak_demand_payload["verdict"] == "steady"
    (peak_demand_row,) = peak_demand_payload["rows"]
    assert peak_demand_row["readings"] == 2
    assert peak_demand_row["spike"] is False


def wash_batch(factory: Cli, code: str, quantity: int, kg: str, shrinkage: int) -> None:
    factory.create(
        "wash-batch",
        code,
        po_id="PO-1",
        recipe_id="WR-ENZ",
        quantity=quantity,
        garment_weight_kg=kg,
    )
    factory.ok("wash-batch transition", key=code, to="running")
    code_exit, wash_batch_payload, _ = factory.run(
        "wash-batch",
        "complete",
        "--key",
        code,
        "--shrinkage-bp",
        str(shrinkage),
        "--completed-date",
        "2026-03-10",
    )
    assert code_exit in (0, 1)
    assert wash_batch_payload["status"] == "done"


def test_wash_process_board_over_target(factory: Cli) -> None:
    factory.create("wash-recipe", code="WR-ENZ")
    wash_batch(factory, "WB-1", 600, "250", 500)
    wash_batch(factory, "WB-2", 400, "125", 350)
    wash_process_payload = factory.negative("wash process-board")
    assert wash_process_payload["verdict"] == "shrinkage_over_target"
    assert wash_process_payload["over_target_recipes"] == ["WR-ENZ"]
    (wash_process_row,) = wash_process_payload["rows"]
    assert wash_process_row["batches"] == 2
    assert wash_process_row["done_batches"] == 2
    assert wash_process_row["pieces"] == 1000
    assert wash_process_row["garment_kg"] == "375.000"
    # Liquor 375kg * ratio 8 = 3000L; chemical 3000 * 2.5g/L = 7.5kg.
    assert wash_process_row["liquor_litres"] == "3000.000"
    assert wash_process_row["chemical_kg"] == "7.500"
    # Average shrinkage (500+350)/2 = 425 against target 300: drift 125.
    assert wash_process_row["avg_shrinkage_bp"] == "425"
    assert wash_process_row["shrinkage_drift_bp"] == "125.00"
    assert wash_process_payload["total_liquor_litres"] == "3000.000"
    assert wash_process_payload["total_chemical_kg"] == "7.500"


def test_wash_process_board_within_and_empty(factory: Cli) -> None:
    wash_process_payload = factory.ok("wash process-board")
    assert wash_process_payload["verdict"] == "no_batches"
    assert wash_process_payload["recipes"] == 0
    factory.create("wash-recipe", code="WR-ENZ")
    wash_batch(factory, "WB-1", 500, "125", 320)
    wash_process_payload = factory.ok("wash process-board")
    assert wash_process_payload["verdict"] == "within_target"
    (wash_process_row,) = wash_process_payload["rows"]
    assert wash_process_row["shrinkage_drift_bp"] == "20.00"
    assert wash_process_row["fail_share_pct"] == "0.00"


def test_wash_process_board_failed_batches(factory: Cli) -> None:
    factory.create("wash-recipe", code="WR-ENZ")
    wash_batch(factory, "WB-1", 500, "125", 300)
    factory.create(
        "wash-batch", "WB-2", po_id="PO-1", recipe_id="WR-ENZ", quantity=100, garment_weight_kg="25"
    )
    factory.ok("wash-batch fail", key="WB-2", reason="dye bleed")
    wash_process_payload = factory.ok("wash process-board")
    (wash_process_row,) = wash_process_payload["rows"]
    assert wash_process_row["batches"] == 2
    assert wash_process_row["failed_batches"] == 1
    assert wash_process_row["fail_share_pct"] == "50.00"
    assert wash_process_row["avg_shrinkage_bp"] == "300"


def test_meter_freshness_board(factory: Cli) -> None:
    meter_freshness_payload = factory.ok("energy meter-freshness", as_of="2026-03-31")
    assert meter_freshness_payload["verdict"] == "no_meters"
    factory.create("utility-meter", code="ELEC-1")
    factory.create("utility-meter", code="WATER-1", name="Water", kind="water", unit="m3")
    factory.create("utility-meter", code="GAS-1", name="Gas", kind="gas", unit="m3")
    reading(factory, "RD-1", "2026-03-31", "10000")
    reading(factory, "RD-2", "2026-02-01", "500", meter="GAS-1")
    meter_freshness_payload = factory.negative("energy meter-freshness", as_of="2026-03-31")
    assert meter_freshness_payload["verdict"] == "stale_meter_present"
    assert sorted(meter_freshness_payload["stale_meters"]) == ["GAS-1", "WATER-1"]
    # Never-read first, then oldest reading, then fresh.
    assert [row["meter"] for row in meter_freshness_payload["rows"]] == [
        "WATER-1",
        "GAS-1",
        "ELEC-1",
    ]
    by_meter = {row["meter"]: row for row in meter_freshness_payload["rows"]}
    assert by_meter["WATER-1"]["last_reading"] is None
    assert by_meter["WATER-1"]["age_days"] is None
    assert by_meter["GAS-1"]["age_days"] == 58
    assert by_meter["ELEC-1"]["age_days"] == 0
    assert by_meter["ELEC-1"]["stale"] is False
    relaxed = factory.negative("energy meter-freshness", as_of="2026-03-31", stale_days=90)
    # Gas is fresh at ninety days; the never-read water meter is not.
    assert relaxed["stale_meters"] == ["WATER-1"]


def test_utility_reports(factory: Cli) -> None:
    factory.create("utility-meter", code="ELEC-1")
    reading(factory, "RD-0", "2026-02-28", "10000")
    reading(factory, "RD-1", "2026-03-07", "10100")
    reading(factory, "RD-2", "2026-03-21", "10600")
    factory.create("wash-recipe", code="WR-ENZ")
    wash_batch(factory, "WB-1", 600, "250", 500)
    wash_batch(factory, "WB-2", 400, "125", 350)
    peak = factory.ok("report run", name="peak-interval-by-meter-month", as_of="2026-03-31")
    (row,) = peak["rows"]
    assert row["meter"] == "ELEC-1"
    assert row["month"] == "2026-03"
    assert row["readings"] == 2
    assert row["consumption"] == "600.000"
    assert row["peak_interval"] == "500.000"
    assert row["cost_cents"] == 7200
    chemical = factory.ok("report run", name="wash-chemical-by-recipe", as_of="2026-03-31")
    (row,) = chemical["rows"]
    assert row["recipe"] == "WR-ENZ"
    assert row["batches"] == 2
    assert row["garment_kg"] == "375.000"
    assert row["liquor_litres"] == "3000.000"
    assert row["chemical_kg"] == "7.500"
    shrinkage = factory.ok("report run", name="wash-shrinkage-by-recipe", as_of="2026-03-31")
    (row,) = shrinkage["rows"]
    assert row["target_shrinkage_bp"] == 300
    assert row["avg_shrinkage_bp"] == 425.0
    assert row["drift_bp"] == 125.0
