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


def test_newsvendor_quantity_critical_fractile() -> None:
    # Margin 800c against 200c markdown loss: fractile 0.8, z 0.8416,
    # buffer 0.8416*200 = 168.32 over mean demand 1000.
    params = {
        "demand_mean": "1000",
        "demand_std": "200",
        "margin_cents": "800",
        "markdown_loss_cents": "200",
    }
    result = run_calc("newsvendor-quantity", params)
    assert str(result["critical_fractile"]) == "0.8000"
    assert str(result["order_quantity"]) == "1168.32"
    assert result["verdict"] == "order_above_mean"
    cheap_margin = {**params, "margin_cents": "100", "markdown_loss_cents": "900"}
    below = run_calc("newsvendor-quantity", cheap_margin)
    assert below["verdict"] == "order_below_mean"
    assert float(str(below["order_quantity"])) < 1000


def test_erlang_c_wait_inspection_queue() -> None:
    # 6 arrivals/hour at 20 minutes is 2 erlangs over 3 inspectors.
    params = {"arrivals_per_hour": "6", "service_minutes": "20", "inspectors": "3"}
    result = run_calc("erlang-c-wait", params)
    assert str(result["offered_load_erlangs"]) == "2.0000"
    assert str(result["utilisation_pct"]) == "66.67"
    assert str(result["wait_probability"]) == "0.4444"
    assert str(result["expected_wait_minutes"]) == "8.89"
    assert result["verdict"] == "staffing_ok"
    unstable = {"arrivals_per_hour": "12", "service_minutes": "20", "inspectors": "3"}
    assert_calc_refusal("erlang-c-wait", unstable, "queue_unstable")
    busy = {"arrivals_per_hour": "8", "service_minutes": "20", "inspectors": "3"}
    assert run_calc("erlang-c-wait", busy)["verdict"] == "add_inspector"


def test_shade_sequence_chains_nearest_lots() -> None:
    result = run_calc("shade-sequence", {"shade_delta_e": "0.2,1.4,0.5,2.0"})
    assert result["chained_order"] == "1,3,2,4"
    assert str(result["stated_order_jump"]) == "3.60"
    assert str(result["chained_jump"]) == "1.80"
    assert str(result["jump_saved"]) == "1.80"
    assert result["verdict"] == "resequence"
    already = run_calc("shade-sequence", {"shade_delta_e": "0.1,0.3,0.6"})
    assert already["verdict"] == "order_ok"
    assert_calc_refusal("shade-sequence", {"shade_delta_e": "0.4"}, "out_of_range")


def test_size_curve_allocation_largest_remainder() -> None:
    # 1:2:3:2:1 over 1000 pieces: exact 111.1/222.2/333.3/222.2/111.1,
    # the single leftover piece goes to the middle size.
    result = run_calc("size-curve-allocation", {"size_ratios": "1,2,3,2,1", "total_pieces": "1000"})
    assert result["allocated_pieces"] == "111,222,334,222,111"
    assert result["total_pieces"] == 1000
    assert result["verdict"] == "exact_total"
    zero_ratio = {"size_ratios": "0,0", "total_pieces": "100"}
    assert_calc_refusal("size-curve-allocation", zero_ratio, "out_of_range")
