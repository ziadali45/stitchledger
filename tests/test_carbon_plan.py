"""Carbon-plan mode of planning utility-cost: sources and abatement."""

from __future__ import annotations

from tests.conftest import Cli, assert_fields, carbon_plan, column, index_by, meter_readings

AS_OF = "2026-03-25"
OPTIONS = (
    "solar:electricity:50:100000:10000,boiler:gas:30:60000:5000,"
    "led:electricity:20:10000:3000,insulation:gas:10:9000"
)


def _seeded(factory: Cli) -> None:
    # Electricity 2100 kWh, gas 1000 m3, water 500 m3 in the window.
    meter_readings(factory, "ELEC-1", ("RD-1", "10000"), ("RD-2", "12100"), AS_OF)
    meter_readings(
        factory,
        "GAS-1",
        ("RD-G1", "0"),
        ("RD-G2", "1000"),
        AS_OF,
        name="Boiler gas",
        kind="gas",
        unit="m3",
    )
    meter_readings(
        factory,
        "WATER-1",
        ("RD-W1", "0"),
        ("RD-W2", "500"),
        AS_OF,
        name="Process water",
        kind="water",
        unit="m3",
    )


def _plan(factory: Cli, **fields: object) -> dict:
    defaults: dict[str, object] = {
        "days": 365,
        "factors": "electricity:0.5,gas:2",
        "options": OPTIONS,
    }
    return carbon_plan(factory, AS_OF, **{**defaults, **fields})


def test_plan_closes_target_cheapest_first(factory: Cli) -> None:
    _seeded(factory)
    payload = _plan(factory)
    # Hand oracle, days=365 so annual = window: electricity
    # 2100*0.5 = 1050 kg, gas 1000*2 = 2000 kg, total 3050 kg;
    # water has no stated factor and is named, never zero-counted.
    # Net cents per lifetime kg (5 years): led (10000-15000)/1050
    # = -4.7619, insulation 9000/1000 = 9, boiler 35000/3000
    # = 11.6667, solar 50000/2625 = 19.0476. Target 30% = 915 kg:
    # led 210 + insulation 200 + boiler 600 = 1010 kg closes it.
    assert_fields(
        payload,
        verdict="carbon_target_met",
        mode="carbon_plan",
        annual_kg_co2e="3050.000",
        window_kg_co2e="3050.000",
        target_kg_co2e="915.000",
        selected_annual_kg="1010.000",
        shortfall_kg="0.000",
        achieved_reduction_pct="33.11",
        remaining_annual_kg="2040.000",
        unfactored_kinds=["water"],
        selected_options=["led", "insulation", "boiler"],
        gross_cost_cents=79000,
        lifetime_saving_cents=40000,
        net_cost_cents=39000,
    )
    by_kind = index_by(payload["rows"], "utility_kind")
    assert by_kind["gas"]["annual_kg_co2e"] == "2000.000"
    assert by_kind["gas"]["share_pct"] == "65.57"
    assert by_kind["electricity"]["share_pct"] == "34.43"
    assert by_kind["water"]["annual_kg_co2e"] is None
    assert by_kind["water"]["consumption"] == "500.0000"
    by_option = index_by(payload["options"], "option")
    assert column(payload["options"], "option") == ["led", "insulation", "boiler", "solar"]
    assert by_option["led"]["cost_per_kg_cents"] == "-4.7619"
    assert by_option["boiler"]["cost_per_kg_cents"] == "11.6667"
    assert by_option["solar"]["status"] == "not_needed"
    # A plan writes nothing: it repeats identically.
    assert _plan(factory) == payload


def test_budget_skips_dear_options_and_reports_shortfall(factory: Cli) -> None:
    _seeded(factory)
    payload = carbon_plan(
        factory,
        AS_OF,
        outcome="negative",
        days=365,
        factors="electricity:0.5,gas:2",
        options=OPTIONS,
        budget_cents=20000,
    )
    # Led (10000) and insulation (9000) fit the 20000 budget;
    # boiler and solar do not, leaving 410 of 915 kg.
    assert_fields(
        payload,
        verdict="carbon_target_unmet",
        selected_options=["led", "insulation"],
        selected_annual_kg="410.000",
        shortfall_kg="505.000",
    )
    by_option = index_by(payload["options"], "option")
    assert by_option["boiler"]["status"] == "skipped_budget"
    assert by_option["solar"]["status"] == "skipped_budget"


def test_source_cap_and_exact_ranking(factory: Cli) -> None:
    _seeded(factory)
    capped = _plan(
        factory,
        options="first:electricity:80:100,second:electricity:80:200",
        target_reduction_pct="100",
        factors="electricity:0.5",
    )
    # Two 80% options on 1050 kg abate 840 then the remaining 210,
    # never 1680; the target is the factored total alone.
    assert_fields(capped, verdict="carbon_target_met", selected_annual_kg="1050.000")
    assert column(capped["options"], "marginal_annual_kg") == ["840.000", "210.000"]
    exact = _plan(
        factory,
        factors="electricity:100",
        target_kg="1",
        lifetime_years=1,
        options="aaa:electricity:20:4000002,zzz:electricity:10:2000000",
    )
    # Both round to 95.2381 cents/kg, but zzz is exactly cheaper
    # (2000000/21000 < 4000002/42000) and ranks first despite name.
    assert column(exact["options"], "cost_per_kg_cents") == ["95.2381", "95.2381"]
    assert exact["selected_options"] == ["zzz"]
    assert exact["options"][1]["status"] == "not_needed"


def test_annualisation_unfactored_and_no_emissions(factory: Cli) -> None:
    _seeded(factory)
    payload = carbon_plan(
        factory, AS_OF, outcome="negative", days=73, factors="electricity:0.5,gas:2"
    )
    # A 73-day window annualises by exactly 365/73 = 5.
    assert_fields(
        payload,
        window_kg_co2e="3050.000",
        annual_kg_co2e="15250.000",
        verdict="carbon_target_unmet",
    )
    zero = carbon_plan(
        factory,
        AS_OF,
        outcome="negative",
        days=365,
        factors="electricity:0,gas:0",
        options="led:electricity:20:10000",
    )
    # Stated zero factors are factored; water stays unfactored.
    assert_fields(zero, verdict="carbon_no_emissions", unfactored_kinds=["water"])
    assert_fields(zero["options"][0], status="skipped_no_emissions", cost_per_kg_cents=None)


def test_no_readings_and_default_mode_unchanged(factory: Cli) -> None:
    empty = carbon_plan(factory, AS_OF, outcome="negative", factors="electricity:0.5")
    assert_fields(empty, verdict="carbon_no_emissions", annual_kg_co2e="0.000", rows=[])
    meter_readings(factory, "ELEC-1", ("RD-1", "10000"), ("RD-2", "12100"), AS_OF)
    payload = factory.ok("planning utility-cost", as_of=AS_OF, days=30)
    assert payload["verdict"] == "utility_cost_recorded"
    assert "mode" not in payload
    assert payload["rows"][0]["consumption"] == "2100.0000"


def test_carbon_refusals(factory: Cli) -> None:
    base = {"factors": "electricity:0.5"}
    for fields, code, expect in (
        ({"mode": "guess"}, "bad_requirement", 1),
        ({"factors": "steam:1"}, "bad_requirement", 1),
        ({"factors": "gas:1,gas:2"}, "bad_requirement", 1),
        ({"factors": "gas:-1"}, "out_of_range", 2),
        ({"options": "led:electricity:20"}, "bad_requirement", 1),
        ({"options": "led:steam:20:100"}, "bad_requirement", 1),
        ({"options": "led:gas:20:100,led:gas:10:50"}, "bad_requirement", 1),
        ({"options": "led:gas:0:100"}, "out_of_range", 2),
        ({"options": "led:gas:101:100"}, "out_of_range", 2),
        ({"options": "led:gas:20:-5"}, "out_of_range", 2),
        ({"target_kg": "10", "target_reduction_pct": "20"}, "bad_requirement", 1),
        ({"target_reduction_pct": "101"}, "out_of_range", 2),
        ({"budget_cents": -1}, "out_of_range", 2),
        ({"lifetime_years": 0}, "out_of_range", 2),
        ({"days": 0}, "out_of_range", 2),
    ):
        carbon_plan(
            factory, AS_OF, outcome="refused", expect=expect, error=code, **{**base, **fields}
        )
    # Carbon parameters in the default mode refuse, not ignore.
    factory.refused(
        "planning utility-cost",
        expect=1,
        error="bad_requirement",
        as_of=AS_OF,
        factors="electricity:0.5",
    )
