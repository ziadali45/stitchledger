"""Exact outcomes for optimisation calculators: assignment and packing."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_lpt_balance_deals_largest_first() -> None:
    # 10,9,8,7,6 dealt LPT onto two operators: 10+7+6 against 9+8.
    result = run_calc("lpt-balance", {"task_minutes": "10,9,8,7,6", "operators": "2"})
    assert result["loads_minutes"] == "23.00,17.00"
    assert result["tasks_per_operator"] == "3,2"
    assert str(result["makespan_minutes"]) == "23.00"
    assert str(result["idle_minutes"]) == "6.00"
    assert str(result["balance_efficiency_pct"]) == "86.96"
    assert result["verdict"] == "rebalance"


def test_lpt_balance_even_split_is_balanced() -> None:
    result = run_calc("lpt-balance", {"task_minutes": "5,5,5,5", "operators": "2"})
    assert result["loads_minutes"] == "10.00,10.00"
    assert result["verdict"] == "balanced"
    assert str(result["balance_efficiency_pct"]) == "100.00"


def test_lpt_balance_refuses_zero_task_and_blank_entry() -> None:
    assert_calc_refusal("lpt-balance", {"task_minutes": "5,0", "operators": "2"}, "out_of_range")
    assert_calc_refusal("lpt-balance", {"task_minutes": "5,,3", "operators": "2"}, "bad_list")
    assert_calc_refusal("lpt-balance", {"task_minutes": "5,3", "operators": "0"}, "out_of_range")


def test_johnson_sequence_minimises_makespan() -> None:
    # Lots (3,4), (5,2), (2,6): front 3 then 1 by cutting, back lot 2.
    params = {"cutting_minutes": "3,5,2", "sewing_minutes": "4,2,6"}
    result = run_calc("johnson-sequence", params)
    assert result["sequence"] == "3,1,2"
    assert str(result["makespan_minutes"]) == "14.00"
    assert str(result["sewing_idle_minutes"]) == "2.00"
    assert result["verdict"] == "flow_ok"


def test_johnson_sequence_starved_sewing_and_mismatch() -> None:
    starved = run_calc("johnson-sequence", {"cutting_minutes": "30,30", "sewing_minutes": "5,5"})
    assert starved["verdict"] == "sewing_starved"
    assert str(starved["sewing_idle_minutes"]) == "55.00"
    mismatch = {"cutting_minutes": "3,5", "sewing_minutes": "4"}
    assert_calc_refusal("johnson-sequence", mismatch, "length_mismatch")
    zero = {"cutting_minutes": "3,0", "sewing_minutes": "4,2"}
    assert_calc_refusal("johnson-sequence", zero, "out_of_range")


def test_first_fit_decreasing_packs_tight() -> None:
    # 8+7 and 6+5+4 fill two 15 kg pallets exactly.
    result = run_calc("first-fit-decreasing", {"carton_kg": "8,7,6,5,4", "capacity_kg": "15"})
    assert result["pallets"] == 2
    assert result["pallet_loads_kg"] == "15.00,15.00"
    assert result["cartons_per_pallet"] == "2,3"
    assert str(result["fill_pct"]) == "100.00"
    assert result["verdict"] == "tight"


def test_first_fit_decreasing_loose_and_overweight_refusal() -> None:
    loose = run_calc("first-fit-decreasing", {"carton_kg": "6,6,6", "capacity_kg": "15"})
    assert loose["pallets"] == 2
    assert loose["verdict"] == "loose"
    heavy = {"carton_kg": "16,2", "capacity_kg": "15"}
    assert_calc_refusal("first-fit-decreasing", heavy, "carton_over_capacity")
    zero = {"carton_kg": "0,2", "capacity_kg": "15"}
    assert_calc_refusal("first-fit-decreasing", zero, "out_of_range")


def test_knapsack_carton_picks_exact_best_subset() -> None:
    # 300g/900c + 500g/1400c beats 400g+300g at an 800g capacity.
    params = {"weights_g": "300,400,500", "values_cents": "900,1000,1400", "capacity_g": "800"}
    result = run_calc("knapsack-carton", params)
    assert result["chosen"] == "1,3"
    assert result["total_value_cents"] == 2300
    assert result["packed_weight_g"] == 800
    assert result["spare_g"] == 0
    assert result["verdict"] == "subset_chosen"


def test_knapsack_carton_all_fit_and_refusals() -> None:
    params = {"weights_g": "100,200", "values_cents": "50,80", "capacity_g": "500"}
    result = run_calc("knapsack-carton", params)
    assert result["chosen"] == "1,2"
    assert result["verdict"] == "full_value"
    assert result["spare_g"] == 200
    fractional = {"weights_g": "100.5", "values_cents": "50", "capacity_g": "500"}
    assert_calc_refusal("knapsack-carton", fractional, "bad_list")
    huge = {"weights_g": "100", "values_cents": "50", "capacity_g": "200001"}
    assert_calc_refusal("knapsack-carton", huge, "out_of_range")
    mismatch = {"weights_g": "100,200", "values_cents": "50", "capacity_g": "500"}
    assert_calc_refusal("knapsack-carton", mismatch, "length_mismatch")
