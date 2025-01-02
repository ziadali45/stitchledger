"""Refusal and verdict branches the happy-path family tables miss.

Every case states inputs a planner can plausibly type — a zero
tariff, a horizon of zero days, defectives above inspected — and
asserts the typed refusal or verdict, never a crash or a silently
clamped answer. Board parameter refusals run through the real CLI.
"""

from __future__ import annotations

from tests.conftest import Cli, calc_refusals

from stitchledger.engine import run_calc
from stitchledger.observability import get_logger, init_sentry, record_command


@calc_refusals(
    [
        (
            "np-chart-limits",
            {"subgroup_size": "50", "total_defectives": "600", "subgroups": "10"},
            "out_of_range",
        ),
        ("certification-coverage", {"operators": "10", "certified_current": "11"}, "out_of_range"),
        (
            "process-drift",
            {
                "early_defects": "5",
                "early_inspected": "100",
                "late_defects": "120",
                "late_inspected": "100",
            },
            "out_of_range",
        ),
        (
            "defect-clustering",
            {
                "total_defects": "10",
                "worst_bundle_defects": "11",
                "worst_bundle_pieces": "50",
                "total_pieces": "500",
            },
            "out_of_range",
        ),
        (
            "p-chart-limits",
            {"total_inspected": "0", "total_defects": "0", "subgroup_size": "50"},
            "out_of_range",
        ),
        (
            "aql-switching",
            {"severity": "normal", "consecutive_accepts": "3", "rejects_in_last_five": "6"},
            "out_of_range",
        ),
        (
            "sample-lead-time",
            {
                "making_days": "5",
                "courier_days": "2",
                "review_days": "3",
                "first_pass_bp": "0",
                "available_days": "20",
            },
            "out_of_range",
        ),
        (
            "utility-load-profile",
            {
                "hourly_kw": "0,0",
                "demand_rate_cents_per_kw": "500",
                "energy_rate_cents_per_kwh": "12",
            },
            "out_of_range",
        ),
        (
            "motor-efficiency-upgrade",
            {
                "motor_kw": "10",
                "load_bp": "8000",
                "old_efficiency_bp": "8000",
                "new_efficiency_bp": "9000",
                "hours_per_year": "2000",
                "tariff_cents_per_kwh": "0",
                "upgrade_cost_cents": "100000",
            },
            "out_of_range",
        ),
        (
            "boiler-steam-balance",
            {"steam_demand_kg_h": ",".join(["100"] * 25), "boiler_capacity_kg_h": "2000"},
            "out_of_range",
        ),
        (
            "generator-fuel-autonomy",
            {"tank_litres": "500", "load_bp": "0", "full_load_litres_per_hour": "40"},
            "out_of_range",
        ),
        (
            "solar-rooftop-yield",
            {
                "capacity_kwp": "100",
                "sun_hours_per_day": "5",
                "derate_bp": "1500",
                "self_consumption_bp": "8000",
                "tariff_cents_per_kwh": "0",
                "install_cost_cents": "1000000",
            },
            "out_of_range",
        ),
        (
            "lighting-energy-audit",
            {
                "fixtures": "100",
                "old_watts": "60",
                "new_watts": "20",
                "hours_per_day": "25",
                "days_per_year": "300",
                "tariff_cents_per_kwh": "15",
                "fixture_cost_cents": "2000",
            },
            "out_of_range",
        ),
        (
            "lighting-energy-audit",
            {
                "fixtures": "100",
                "old_watts": "60",
                "new_watts": "20",
                "hours_per_day": "12",
                "days_per_year": "367",
                "tariff_cents_per_kwh": "15",
                "fixture_cost_cents": "2000",
            },
            "out_of_range",
        ),
        (
            "lighting-energy-audit",
            {
                "fixtures": "100",
                "old_watts": "60",
                "new_watts": "20",
                "hours_per_day": "12",
                "days_per_year": "300",
                "tariff_cents_per_kwh": "0",
                "fixture_cost_cents": "2000",
            },
            "out_of_range",
        ),
        (
            "water-pumping-energy",
            {
                "flow_m3_per_hour": "20",
                "head_m": "30",
                "pump_efficiency_bp": "0",
                "hours": "100",
                "tariff_cents_per_kwh": "15",
            },
            "out_of_range",
        ),
        ("shrinkage-compensation", {"target_cm": "70", "shrinkage_bp": "10000"}, "out_of_range"),
        (
            "learning-payback",
            {
                "training_cost_cents": "50000",
                "pieces_per_week": "1000",
                "efficiency_gain_bp": "0",
                "contribution_cents_per_piece": "50",
            },
            "out_of_range",
        ),
        (
            "marker-length",
            {
                "consumption_m_per_garment": "1.2",
                "garments_per_lay": "100",
                "marker_efficiency_bp": "0",
            },
            "out_of_range",
        ),
        (
            "fabric-roll-yield",
            {
                "roll_length_m": "100",
                "defect_bp": "200",
                "remnant_m": "100",
                "consumption_m_per_garment": "1.2",
            },
            "out_of_range",
        ),
        (
            "fabric-roll-yield",
            {
                "roll_length_m": "100",
                "defect_bp": "9900",
                "remnant_m": "5",
                "consumption_m_per_garment": "1.2",
            },
            "out_of_range",
        ),
        (
            "operator-rotation",
            {"shift_minutes": "480", "max_stretch_minutes": "500", "operators": "20"},
            "out_of_range",
        ),
        (
            "label-roll-usage",
            {"labels": "10000", "labels_per_roll": "1000", "waste_bp": "10000"},
            "out_of_range",
        ),
        (
            "serial-capacity",
            {"start_serial": "5000", "end_serial": "4000", "daily_labels": "500"},
            "out_of_range",
        ),
        (
            "print-waste",
            {"printed": "1000", "misprints": "1001", "cost_cents_per_label": "3"},
            "out_of_range",
        ),
        (
            "warehouse-space",
            {
                "cartons": "500",
                "cartons_per_pallet": "20",
                "stack_levels": "3",
                "aisle_bp": "10000",
            },
            "out_of_range",
        ),
        (
            "penalty-cap-headroom",
            {"order_value_cents": "1000000", "penalty_bp_per_week": "0", "accrued_cents": "0"},
            "out_of_range",
        ),
        (
            "rebate-tier",
            {
                "quantity": "10000",
                "price_cents": "500",
                "tier_quantity": "8000",
                "rebate_bp": "200",
                "next_tier_quantity": "8000",
                "next_rebate_bp": "300",
            },
            "out_of_range",
        ),
        ("sample-size", {"expected_rate_pct": "0", "margin_pct": "2"}, "out_of_range"),
        (
            "shipment-window",
            {
                "window_start_day": "20",
                "window_end_day": "10",
                "transit_min_days": "18",
                "transit_max_days": "25",
            },
            "out_of_range",
        ),
        ("aql-plan", {"lot_size": "0"}, "out_of_range"),
        ("defect-rate-ci", {"inspected": "100", "defective": "101"}, "out_of_range"),
        (
            "process-capability",
            {"mean": "10", "std_dev": "0", "lower_spec": "9", "upper_spec": "11"},
            "out_of_range",
        ),
        (
            "gauge-rr",
            {"gauge_std_dev": "0.1", "total_std_dev": "0", "tolerance": "2"},
            "out_of_range",
        ),
        ("sigma-level", {"defects": "11", "opportunities": "10"}, "out_of_range"),
        (
            "ergonomic-lift-index",
            {
                "load_kg": "10",
                "horizontal_cm": "30",
                "vertical_cm": "500",
                "travel_cm": "40",
                "asymmetry_deg": "0",
                "frequency_multiplier": "0.9",
                "coupling_multiplier": "0.95",
            },
            "out_of_range",
        ),
        (
            "fire-exit-capacity",
            {"occupants": "200", "exit_widths_m": "0,1.2", "travel_distance_m": "30"},
            "out_of_range",
        ),
        (
            "chemical-storage-risk",
            {
                "quantities_kg": "100,50",
                "hazard_weights": "0,2",
                "largest_container_litres": "200",
                "bund_capacity_litres": "250",
            },
            "out_of_range",
        ),
        (
            "bundle-flow-time",
            {"stage_minutes": "0,10", "stations": "2,1", "bundles": "10"},
            "out_of_range",
        ),
        (
            "sewing-line-ramp-plan",
            {
                "target_daily_pieces": "1000",
                "start_efficiency_bp": "0",
                "daily_gain_bp": "500",
                "days": "10",
            },
            "out_of_range",
        ),
        (
            "press-capacity-plan",
            {"pieces": "1000", "cycle_seconds": "20", "stations": "4", "efficiency_bp": "0"},
            "out_of_range",
        ),
        (
            "finishing-line-balance",
            {"operation_minutes": "0,2", "operators": "2,2", "target_pitch_minutes": "1"},
            "out_of_range",
        ),
        ("dye-machine-scheduling", {"cycle_minutes": "0,60", "machines": "2"}, "out_of_range"),
        (
            "print-table-repeat",
            {
                "pieces": "1000",
                "colours": "4",
                "setup_minutes_per_colour": "30",
                "speed_pieces_per_hour": "200",
                "tables": "2",
                "efficiency_bp": "0",
            },
            "out_of_range",
        ),
    ]
)
def test_calculator_refusal_branches() -> None:
    pass


def test_kappa_verdict_bands() -> None:
    almost = run_calc(
        "kappa-agreement", {"observed_agreement_bp": "9900", "expected_agreement_bp": "5000"}
    )
    assert almost["verdict"] == "almost_perfect"
    moderate = run_calc(
        "kappa-agreement", {"observed_agreement_bp": "7500", "expected_agreement_bp": "5000"}
    )
    assert moderate["verdict"] == "moderate"
    fair = run_calc(
        "kappa-agreement", {"observed_agreement_bp": "6000", "expected_agreement_bp": "5000"}
    )
    assert fair["verdict"] == "fair_or_slight"


def test_audit_score_grade_bands() -> None:
    critical = run_calc(
        "audit-score", {"points_earned": "95", "points_possible": "100", "critical_findings": "1"}
    )
    assert critical["grade"] == "fail_critical"
    excellent = run_calc("audit-score", {"points_earned": "95", "points_possible": "100"})
    assert excellent["grade"] == "excellent"
    improvement = run_calc("audit-score", {"points_earned": "70", "points_possible": "100"})
    assert improvement["grade"] == "improvement_required"
    failing = run_calc("audit-score", {"points_earned": "40", "points_possible": "100"})
    assert failing["grade"] == "fail"


def test_heat_stress_workload_bands_and_switching_return() -> None:
    heavy = run_calc(
        "heat-stress-wbgt",
        {"natural_wet_bulb_c": "25", "globe_c": "30", "dry_bulb_c": "32", "metabolic_watts": "400"},
    )
    assert heavy["workload"] == "heavy"
    very_heavy = run_calc(
        "heat-stress-wbgt",
        {"natural_wet_bulb_c": "25", "globe_c": "30", "dry_bulb_c": "32", "metabolic_watts": "500"},
    )
    assert very_heavy["workload"] == "very_heavy"
    returned = run_calc(
        "aql-switching",
        {"severity": "tightened", "consecutive_accepts": "5", "rejects_in_last_five": "0"},
    )
    assert returned["next_severity"] == "normal"
    assert returned["reason"] == "five consecutive accepts under tightened"


def test_board_parameter_refusals_through_cli(factory: Cli) -> None:
    refusals = [
        ("quality certificate-horizon", {"horizon_days": 0}),
        ("quality certification-gap", {"horizon_days": 731}),
        ("quality inspector-workload", {"days": 6}),
        ("quality severity-mix", {"days": 366}),
        ("quality rework-ageing-cost", {"cost_cents_per_piece": 0}),
        ("planning machine-downtime", {"days": 6}),
        ("finance freight-quotes", {"expiring_days": 181}),
        ("planning booking-cutoffs", {"horizon_days": 0}),
        ("finance lc-milestones", {"horizon_days": 367}),
        ("fabric trim-cover", {"daily_pieces": 0}),
        ("planning wash-batches", {"days": 6}),
    ]
    for command, fields in refusals:
        payload = factory.unusable(command, as_of="2026-03-25", **fields)
        assert isinstance(payload, dict), command
        assert payload["error"] == "out_of_range", command


def test_final_audit_uninspected_states(factory: Cli) -> None:
    urgent = factory.negative("quality audit-readiness", as_of="2026-03-25")
    states = {row["po"]: row["state"] for row in urgent["rows"]}
    assert states["PO-1"] == "uninspected_urgent"
    early = factory.ok("quality audit-readiness", as_of="2026-01-15")
    early_states = {row["po"]: row["state"] for row in early["rows"]}
    assert early_states["PO-1"] == "uninspected"


def test_observability_entry_points() -> None:
    assert init_sentry("") is False
    assert init_sentry("https://public@example.com/1") is True
    logger = get_logger("stitchledger.test")
    assert logger is not None
    record_command("ok")
