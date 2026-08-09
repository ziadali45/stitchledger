"""Load-shift plan outcomes: stated tariff window, exact cents, cap sim.

The oracle recomputes the plan from the seeded intervals with plain
Decimal arithmetic, independently of the domain code: uniform load
within an interval puts window_hours/24 of its energy in the peak
window, the stated shiftable share of that moves to off-peak, and
saving is the integer-cent difference of the two tariff costs.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from tests.conftest import Cli, reading

# (kwh, days) intervals ending in 2026-03 for the seeded meter.
INTERVALS = [(Decimal(2400), 10), (Decimal(4200), 21)]


def seed(cli: Cli) -> None:
    cli.utility_meter("ELEC-1")
    reading(cli, "RD-1", "2026-02-28", "10000")
    reading(cli, "RD-2", "2026-03-10", "12400")  # 2400 kWh / 10d = 10 kW avg
    reading(cli, "RD-3", "2026-03-31", "16600")  # 4200 kWh / 21d = 8.333 kW avg


def oracle(window_hours: int, shiftable_bp: int, peak: str, offpeak: str) -> dict:
    total = sum(kwh for kwh, _ in INTERVALS)
    peak_kwh = total * Decimal(window_hours) / 24
    shiftable = peak_kwh * Decimal(shiftable_bp) / 10000
    cents = lambda amount: int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))  # noqa: E731
    current = cents(peak_kwh * Decimal(peak) + (total - peak_kwh) * Decimal(offpeak))
    planned = cents((peak_kwh - shiftable) * Decimal(peak)
                    + (total - peak_kwh + shiftable) * Decimal(offpeak))
    return {"total": total, "peak_kwh": peak_kwh, "shiftable": shiftable,
            "current": current, "planned": planned, "saving": current - planned}


def plan(cli: Cli, *extra: str) -> dict:
    return cli.ok("energy", "load-shift", "--period", "2026-03",
                  "--peak-rate-cents-per-kwh", "30",
                  "--offpeak-rate-cents-per-kwh", "10", *extra)


def test_load_shift_plan_exact_cents(factory: Cli) -> None:
    seed(factory)
    # A water meter's readings never enter an electricity load plan.
    factory.utility_meter("WATER-1", name="Main water", kind="water", unit="m3",
                          rate_cents_per_unit="0.30")
    reading(factory, "RD-W1", "2026-02-28", "500", meter="WATER-1")
    reading(factory, "RD-W2", "2026-03-31", "900", meter="WATER-1")
    expected = oracle(4, 3000, "30", "10")
    result = plan(factory, "--shiftable-bp", "3000")
    assert result["verdict"] == "shift_saving_available"
    assert result["peak_window"] == "17:00-21:00"
    assert result["meters"] == 1 and result["excluded_readings"] == 0
    row = result["rows"][0]
    assert row["meter"] == "ELEC-1" and row["intervals"] == 2
    assert Decimal(row["total_kwh"]) == expected["total"] == 6600
    assert Decimal(row["peak_window_kwh"]) == expected["peak_kwh"] == 1100
    assert Decimal(row["shiftable_kwh"]) == expected["shiftable"] == 330
    assert row["peak_interval_kw"] == "10.000"
    assert row["current_cost_cents"] == expected["current"] == 88000
    assert row["planned_cost_cents"] == expected["planned"] == 81400
    assert row["saving_cents"] == result["saving_cents"] == expected["saving"] == 6600
    assert "cap_simulation" not in result
    # The plan is a simulation: readings and history are untouched.
    history = factory.ok("utility-meter history", key="ELEC-1")
    assert history["total_consumption"] == "6600.00"
    assert len(history["readings"]) == 3


def test_peak_cap_simulation_reachable_and_unreachable(factory: Cli) -> None:
    seed(factory)
    # Cap 9 kW: only the 10 kW interval exceeds, by 1 kW x 240 h = 240
    # kWh, within the 330 kWh shiftable estimate.
    capped = plan(factory, "--shiftable-bp", "3000", "--peak-cap-kw", "9")
    sim = capped["rows"][0]["cap_simulation"]
    assert sim["excess_kwh"] == "240.000" and sim["moved_kwh"] == "240.000"
    assert sim["residual_excess_kwh"] == "0.000" and sim["cap_reachable"] is True
    assert sim["simulated_peak_kw"] == "9.000"
    assert sim["cap_saving_cents"] == 240 * (30 - 10)
    assert capped["cap_simulation"]["cap_reachable"] is True
    # Cap 7 kW: excess 720 + 672 = 1392 kWh, only 330 can move, spent
    # on the highest interval first: (2400-330)/240 = 8.625 kW remains.
    short = factory.negative(
        "energy", "load-shift", "--period", "2026-03",
        "--peak-rate-cents-per-kwh", "30", "--offpeak-rate-cents-per-kwh", "10",
        "--shiftable-bp", "3000", "--peak-cap-kw", "7")
    assert short["verdict"] == "peak_cap_unreachable"
    sim = short["rows"][0]["cap_simulation"]
    assert sim["excess_kwh"] == "1392.000" and sim["moved_kwh"] == "330.000"
    assert sim["residual_excess_kwh"] == "1062.000" and sim["cap_reachable"] is False
    assert sim["simulated_peak_kw"] == "8.625"
    assert short["cap_simulation"]["residual_excess_kwh"] == "1062.000"


def test_load_shift_refusals_and_empty(factory: Cli) -> None:
    seed(factory)
    base = ("energy", "load-shift", "--period", "2026-03")
    inverted = factory.refused(*base, "--peak-rate-cents-per-kwh", "10",
                               "--offpeak-rate-cents-per-kwh", "10")
    assert inverted["error"] == "tariff_window_inverted"
    empty_window = factory.refused(
        *base, "--peak-rate-cents-per-kwh", "30",
        "--offpeak-rate-cents-per-kwh", "10",
        "--peak-start-hour", "21", "--peak-end-hour", "17")
    assert empty_window["error"] == "peak_window_empty"
    bad_share = factory.refused(*base, "--peak-rate-cents-per-kwh", "30",
                                "--offpeak-rate-cents-per-kwh", "10",
                                "--shiftable-bp", "10001", expect=2)
    assert bad_share["error"] == "out_of_range"
    bad_cap = factory.refused(*base, "--peak-rate-cents-per-kwh", "30",
                              "--offpeak-rate-cents-per-kwh", "10",
                              "--peak-cap-kw", "0", expect=2)
    assert bad_cap["error"] == "out_of_range"
    none = factory.negative("energy", "load-shift", "--period", "2026-01",
                            "--peak-rate-cents-per-kwh", "30",
                            "--offpeak-rate-cents-per-kwh", "10")
    assert none["verdict"] == "no_readings"
    assert none["rows"] == [] and none["saving_cents"] == 0
    # Zero shiftable share is a stated answer, not a saving.
    zero = factory.negative(*base, "--peak-rate-cents-per-kwh", "30",
                            "--offpeak-rate-cents-per-kwh", "10",
                            "--shiftable-bp", "0")
    assert zero["verdict"] == "no_shiftable_saving"
    assert zero["saving_cents"] == 0
