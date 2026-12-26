"""Cash-forecast scenarios: FX shock, receipt delay and haircut.

Seeded book, as of Friday 2026-03-20 over four ISO weeks starting
2026-03-16: EUR buyer B-02 owes an LC milestone of 62500 due in
week one and a 100000 invoice due in week two; USD buyer B-01 owes
a 100000 invoice due in week two. Baseline cumulative is therefore
EUR 62500/162500/162500/162500 and USD 0/100000/100000/100000, and
every scenario expectation below is that book transformed by hand.
"""

from __future__ import annotations

import pytest

from tests.conftest import Cli, assert_fields, outcome_run

AS_OF = "2026-03-20"
WEEKS = 4


def _eur_order(factory: Cli) -> None:
    """EUR buyer B-02 and its order PO-2, as the book states them."""
    factory.buyer("B-02", name="Southwind", country="FR", currency="EUR")
    factory.purchase_order("PO-2", buyer_id="B-02", quantity=500, penalty_bp_per_week=100)


def _invoice(factory: Cli, code: str, amount: str, **fields: object) -> None:
    """One book invoice: issued 2026-03-01, due 2026-03-25."""
    factory.invoice(
        code, amount_cents=amount, issued_date="2026-03-01", due_date="2026-03-25", **fields
    )


def seeded_book(factory: Cli) -> None:
    _eur_order(factory)
    _invoice(factory, "INV-1", "1000.00")
    _invoice(factory, "INV-2", "1000.00", buyer_id="B-02", po_id="PO-2")
    factory.lc_milestone("LC-2", po_id="PO-2", name="sight", pct_bp=2000, due_date="2026-03-18")


def forecast(factory: Cli, *, outcome: str = "ok", **scenario: object) -> dict:
    """The cash forecast over the seeded book, in the stated outcome."""
    return outcome_run(factory, outcome)(
        "finance cash-forecast", as_of=AS_OF, weeks=WEEKS, **scenario
    )


@pytest.fixture()
def book(factory: Cli) -> Cli:
    """The seeded EUR/USD book stated in the module docstring."""
    seeded_book(factory)
    return factory


def currencies(scenario: dict) -> tuple[dict, dict]:
    """The (EUR, USD) scenario blocks, in that order."""
    return scenario["by_currency"]["EUR"], scenario["by_currency"]["USD"]


def test_baseline_without_scenario_args_is_identity(book: Cli) -> None:
    baseline = forecast(book)
    assert_fields(
        baseline,
        verdict="scheduled",
        forecast_total_cents_by_currency={"EUR": 162500, "USD": 100000},
    )
    assert len(baseline["rows"]) == 8
    # Explicit zeroes are the same answer as no scenario arguments,
    # byte for byte over the whole payload.
    assert forecast(book, fx_shock_bp=0, delay_weeks=0, haircut_bp=0) == baseline
    scenario = baseline["scenario"]
    assert_fields(scenario, baseline_verdict="scheduled", scenario_verdict="scheduled")
    assert scenario["verdict_changed"] is False
    assert scenario["first_gap_week"] is None
    eur, usd = currencies(scenario)
    assert_fields(
        eur, minimum_cumulative_usd_equivalent_cents=62500, baseline_minimum_cumulative_cents=62500
    )
    assert eur["first_gap_week"] is None
    assert eur["baseline_first_gap_week"] is None
    assert_fields(
        eur,
        final_cumulative_usd_equivalent_cents=162500,
        pushed_beyond_horizon_usd_equivalent_cents=0,
    )
    assert_fields(
        usd, minimum_cumulative_usd_equivalent_cents=0, final_cumulative_usd_equivalent_cents=100000
    )


def test_fx_shock_revalues_only_non_usd(book: Cli) -> None:
    baseline = forecast(book)
    shocked = forecast(book, fx_shock_bp=1000)
    # Baseline rows and verdict never move under a scenario; the
    # what-if lives in the scenario block beside them.
    assert shocked["rows"] == baseline["rows"]
    assert shocked["verdict"] == "scheduled"
    scenario = shocked["scenario"]
    assert scenario["fx_assumed_rate_usd_per_unit"] == "0.9000"
    assert "assumed par" in scenario["fx_rate_source"]
    assert_fields(scenario, baseline_verdict="scheduled", scenario_verdict="cash_gap")
    assert scenario["verdict_changed"] is True
    assert scenario["first_gap_week"] == "2026-03-16"
    eur, usd = currencies(scenario)
    assert_fields(
        eur,
        minimum_cumulative_usd_equivalent_cents=56250,
        baseline_minimum_cumulative_cents=62500,
        first_gap_week="2026-03-16",
        gap_usd_equivalent_cents_at_first_gap_week=6250,
        final_cumulative_usd_equivalent_cents=146250,
        baseline_final_cumulative_cents=162500,
    )
    assert usd["first_gap_week"] is None
    assert usd["final_cumulative_usd_equivalent_cents"] == 100000


def test_delay_shifts_receipts_and_states_pushed_beyond(book: Cli) -> None:
    delayed = forecast(book, delay_weeks=1)["scenario"]
    eur, usd = currencies(delayed)
    assert eur["cumulative_usd_equivalent_cents_by_week"] == {
        "2026-03-16": 0,
        "2026-03-23": 62500,
        "2026-03-30": 162500,
        "2026-04-06": 162500,
    }
    assert_fields(
        eur,
        minimum_cumulative_usd_equivalent_cents=0,
        first_gap_week="2026-03-16",
        gap_usd_equivalent_cents_at_first_gap_week=62500,
        pushed_beyond_horizon_usd_equivalent_cents=0,
    )
    assert usd["first_gap_week"] == "2026-03-23"
    assert delayed["scenario_verdict"] == "cash_gap"
    assert delayed["verdict_changed"] is True

    # Three weeks of delay pushes both invoices past the horizon;
    # the money is stated as pushed beyond, never dropped.
    pushed = forecast(book, delay_weeks=3)["scenario"]
    eur, usd = currencies(pushed)
    assert_fields(
        eur,
        final_cumulative_usd_equivalent_cents=62500,
        pushed_beyond_horizon_usd_equivalent_cents=100000,
    )
    assert_fields(
        usd,
        final_cumulative_usd_equivalent_cents=0,
        pushed_beyond_horizon_usd_equivalent_cents=100000,
        first_gap_week="2026-03-23",
    )


def test_haircut_collects_only_part_of_every_currency(book: Cli) -> None:
    scenario = forecast(book, haircut_bp=2500)["scenario"]
    eur, usd = currencies(scenario)
    assert_fields(
        eur,
        minimum_cumulative_usd_equivalent_cents=46875,
        first_gap_week="2026-03-16",
        gap_usd_equivalent_cents_at_first_gap_week=15625,
        final_cumulative_usd_equivalent_cents=121875,
    )
    assert_fields(usd, first_gap_week="2026-03-23", final_cumulative_usd_equivalent_cents=75000)
    assert scenario["verdict_changed"] is True


def test_scenario_levers_compose(book: Cli) -> None:
    scenario = forecast(book, fx_shock_bp=1000, delay_weeks=1, haircut_bp=2000)["scenario"]
    # EUR factor is 0.9 * 0.8 = 0.72 applied after the one-week
    # shift; USD sees only the 0.8 haircut factor.
    eur, usd = currencies(scenario)
    assert eur["cumulative_usd_equivalent_cents_by_week"] == {
        "2026-03-16": 0,
        "2026-03-23": 45000,
        "2026-03-30": 117000,
        "2026-04-06": 117000,
    }
    assert eur["first_gap_week"] == "2026-03-16"
    assert_fields(usd, final_cumulative_usd_equivalent_cents=80000, first_gap_week="2026-03-23")
    assert scenario["first_gap_week"] == "2026-03-16"


def test_scenario_rounds_half_up_once_per_week(factory: Cli) -> None:
    _eur_order(factory)
    _invoice(factory, "INV-2", "1000.05", buyer_id="B-02", po_id="PO-2")
    scenario = forecast(factory, fx_shock_bp=1000)["scenario"]
    # 100005 * 0.9 = 90004.5 exactly: half-up answers 90005, where
    # banker's rounding would answer 90004.
    eur = scenario["by_currency"]["EUR"]
    assert eur["final_cumulative_usd_equivalent_cents"] == 90005
    assert set(scenario["by_currency"]) == {"EUR"}


def test_scenario_boundaries_and_empty_book(factory: Cli) -> None:
    empty = forecast(factory, fx_shock_bp=1000, delay_weeks=2, haircut_bp=500)["scenario"]
    assert empty["by_currency"] == {}
    assert empty["first_gap_week"] is None
    assert empty["verdict_changed"] is False

    seeded_book(factory)
    wiped = forecast(factory, fx_shock_bp=10000)["scenario"]
    assert wiped["fx_assumed_rate_usd_per_unit"] == "0.0000"
    wiped_eur, wiped_usd = currencies(wiped)
    assert wiped_eur["final_cumulative_usd_equivalent_cents"] == 0
    assert wiped_usd["final_cumulative_usd_equivalent_cents"] == 100000
    uncollected = forecast(factory, haircut_bp=10000)["scenario"]
    uncollected_eur, uncollected_usd = currencies(uncollected)
    assert uncollected_eur["final_cumulative_usd_equivalent_cents"] == 0
    assert uncollected_usd["final_cumulative_usd_equivalent_cents"] == 0


def test_scenario_arguments_refuse_out_of_range(book: Cli) -> None:
    for scenario in (
        {"fx_shock_bp": 10001},
        {"fx_shock_bp": -10001},
        {"delay_weeks": -1},
        {"delay_weeks": 53},
        {"haircut_bp": -1},
        {"haircut_bp": 10001},
    ):
        forecast(book, outcome="refused", expect=2, error="out_of_range", **scenario)


def test_scenario_never_writes(book: Cli) -> None:
    before = forecast(book)
    forecast(book, fx_shock_bp=1000, delay_weeks=2, haircut_bp=2500)
    assert forecast(book) == before
