"""Carbon-plan mode of planning utility-cost: sources and abatement."""

from __future__ import annotations

from tests.conftest import Cli

AS_OF = "2026-03-25"
OPTIONS = (
    "solar:electricity:50:100000:10000,boiler:gas:30:60000:5000,"
    "led:electricity:20:10000:3000,insulation:gas:10:9000"
)


def _seeded(factory: Cli) -> None:
    # Electricity 2100 kWh, gas 1000 m3, water 500 m3 in the window.
    factory.utility_meter()
    factory.meter_reading(value="10000")
    factory.meter_reading("RD-2", reading_date=AS_OF, value="12100")
    factory.utility_meter("GAS-1", name="Boiler gas", kind="gas", unit="m3")
    factory.meter_reading("RD-G1", meter_id="GAS-1", value="0")
    factory.meter_reading("RD-G2", meter_id="GAS-1", reading_date=AS_OF, value="1000")
    factory.utility_meter("WATER-1", name="Process water", kind="water", unit="m3")
    factory.meter_reading("RD-W1", meter_id="WATER-1", value="0")
    factory.meter_reading("RD-W2", meter_id="WATER-1", reading_date=AS_OF, value="500")


def _plan(factory: Cli, **fields: object) -> dict:
    stated: dict[str, object] = {
        "as_of": AS_OF,
        "days": 365,
        "mode": "carbon_plan",
        "factors": "electricity:0.5,gas:2",
        "options": OPTIONS,
    }
    stated.update(fields)
    return factory.ok("planning utility-cost", **stated)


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
    assert payload["verdict"] == "carbon_target_met"
    assert payload["mode"] == "carbon_plan"
    assert payload["annual_kg_co2e"] == "3050.000"
    assert payload["window_kg_co2e"] == "3050.000"
    assert payload["target_kg_co2e"] == "915.000"
    assert payload["selected_annual_kg"] == "1010.000"
    assert payload["shortfall_kg"] == "0.000"
    assert payload["achieved_reduction_pct"] == "33.11"
    assert payload["remaining_annual_kg"] == "2040.000"
    assert payload["unfactored_kinds"] == ["water"]
    assert payload["selected_options"] == ["led", "insulation", "boiler"]
    assert payload["gross_cost_cents"] == 79000
    assert payload["lifetime_saving_cents"] == 40000
    assert payload["net_cost_cents"] == 39000
    by_kind = {row["utility_kind"]: row for row in payload["rows"]}
    assert by_kind["gas"]["annual_kg_co2e"] == "2000.000"
    assert by_kind["gas"]["share_pct"] == "65.57"
    assert by_kind["electricity"]["share_pct"] == "34.43"
    assert by_kind["water"]["annual_kg_co2e"] is None
    assert by_kind["water"]["consumption"] == "500.0000"
    by_option = {row["option"]: row for row in payload["options"]}
    assert [row["option"] for row in payload["options"]] == ["led", "insulation", "boiler", "solar"]
    assert by_option["led"]["cost_per_kg_cents"] == "-4.7619"
    assert by_option["boiler"]["cost_per_kg_cents"] == "11.6667"
    assert by_option["solar"]["status"] == "not_needed"
    # A plan writes nothing: it repeats identically.
    assert _plan(factory) == payload


def test_budget_skips_dear_options_and_reports_shortfall(factory: Cli) -> None:
    _seeded(factory)
    payload = factory.negative(
        "planning utility-cost",
        as_of=AS_OF,
        days=365,
        mode="carbon_plan",
        factors="electricity:0.5,gas:2",
        options=OPTIONS,
        budget_cents=20000,
    )
    # Led (10000) and insulation (9000) fit the 20000 budget;
    # boiler and solar do not, leaving 410 of 915 kg.
    assert payload["verdict"] == "carbon_target_unmet"
    assert payload["selected_options"] == ["led", "insulation"]
    assert payload["selected_annual_kg"] == "410.000"
    assert payload["shortfall_kg"] == "505.000"
    by_option = {row["option"]: row for row in payload["options"]}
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
    assert capped["verdict"] == "carbon_target_met"
    assert capped["selected_annual_kg"] == "1050.000"
    assert [row["marginal_annual_kg"] for row in capped["options"]] == ["840.000", "210.000"]
    exact = _plan(
        factory,
        factors="electricity:100",
        options="aaa:electricity:20:4000002,zzz:electricity:10:2000000",
        target_kg="1",
        lifetime_years=1,
    )
    # Both round to 95.2381 cents/kg, but zzz is exactly cheaper
    # (2000000/21000 < 4000002/42000) and ranks first despite name.
    assert [row["cost_per_kg_cents"] for row in exact["options"]] == ["95.2381", "95.2381"]
    assert exact["selected_options"] == ["zzz"]
    assert exact["options"][1]["status"] == "not_needed"


def test_annualisation_unfactored_and_no_emissions(factory: Cli) -> None:
    _seeded(factory)
    payload = factory.negative(
        "planning utility-cost",
        as_of=AS_OF,
        days=73,
        mode="carbon_plan",
        factors="electricity:0.5,gas:2",
    )
    # A 73-day window annualises by exactly 365/73 = 5.
    assert payload["window_kg_co2e"] == "3050.000"
    assert payload["annual_kg_co2e"] == "15250.000"
    assert payload["verdict"] == "carbon_target_unmet"
    zero = factory.negative(
        "planning utility-cost",
        as_of=AS_OF,
        days=365,
        mode="carbon_plan",
        factors="electricity:0,gas:0",
        options="led:electricity:20:10000",
    )
    # Stated zero factors are factored; water stays unfactored.
    assert zero["verdict"] == "carbon_no_emissions"
    assert zero["unfactored_kinds"] == ["water"]
    assert zero["options"][0]["status"] == "skipped_no_emissions"
    assert zero["options"][0]["cost_per_kg_cents"] is None


def test_no_readings_and_default_mode_unchanged(factory: Cli) -> None:
    empty = factory.negative(
        "planning utility-cost", as_of=AS_OF, mode="carbon_plan", factors="electricity:0.5"
    )
    assert empty["verdict"] == "carbon_no_emissions"
    assert empty["annual_kg_co2e"] == "0.000"
    assert empty["rows"] == []
    factory.utility_meter()
    factory.meter_reading(value="10000")
    factory.meter_reading("RD-2", reading_date=AS_OF, value="12100")
    payload = factory.ok("planning utility-cost", as_of=AS_OF, days=30)
    assert payload["verdict"] == "utility_cost_recorded"
    assert "mode" not in payload
    assert payload["rows"][0]["consumption"] == "2100.0000"


def test_carbon_refusals(factory: Cli) -> None:
    base = {"as_of": AS_OF, "mode": "carbon_plan", "factors": "electricity:0.5"}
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
        factory.refused("planning utility-cost", expect=expect, error=code, **{**base, **fields})
    # Carbon parameters in the default mode refuse, not ignore.
    factory.refused(
        "planning utility-cost",
        expect=1,
        error="bad_requirement",
        as_of=AS_OF,
        factors="electricity:0.5",
    )
