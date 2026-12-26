"""Declared domain-command rows for scheduling and later round-3 areas."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command
from stitchledger.commands_commercial import commercial_commands
from stitchledger.commands_common import KEY, command_table, domain_rows, production, query_rows
from stitchledger.domain_attendance import attendance_impact, skill_matrix, training_plan
from stitchledger.domain_capacity_forecast import capacity_forecast
from stitchledger.domain_capacity_profile import schedule_capacity_profile
from stitchledger.domain_energy import energy_board, load_shift_plan, meter_history
from stitchledger.domain_inventory_ageing import fabric_ageing_board
from stitchledger.domain_labels import (
    label_payload,
    label_plan,
    print_batch,
    serial_audit,
    validate_upc_command,
    void_batch,
)
from stitchledger.domain_machine_health import machine_board_mode
from stitchledger.domain_maintenance import complete_job, machine_history
from stitchledger.domain_reliability import (
    downtime_pareto_board,
    maintenance_backlog_board,
    replacement_candidates,
)
from stitchledger.domain_reliability_forecast import reliability_forecast_board
from stitchledger.domain_schedule_risk import amendment_queue_board, tna_slippage_board
from stitchledger.domain_scheduling import (
    advance_booking,
    consolidation_plan,
    quote_comparison,
    reschedule_booking,
    schedule_board,
)
from stitchledger.domain_shipment_risk import booking_cutoff_delay_risk
from stitchledger.domain_stock_ageing import remnant_plan, trim_cover
from stitchledger.domain_utilities import (
    meter_freshness_board,
    peak_demand_board,
    wash_process_board,
)
from stitchledger.domain_washing import (
    complete_wash,
    fail_wash,
    recipe_cost,
    shrinkage_trend,
    wash_board,
)
from stitchledger.domain_washing_schedule import wash_schedule


def scheduling_commands() -> list[Command]:
    return command_table(
        (
            "write",
            "shipment-booking advance",
            advance_booking,
            {
                "args": (
                    KEY,
                    Arg("to_status", required=True, choices=("loaded", "sailed", "arrived")),
                )
            },
        ),
        ("write", "shipment-booking reschedule", reschedule_booking),
        ("query", "schedule board", schedule_board, {"unless": "clear"}),
        (
            "finance_read",
            "freight-quote compare",
            quote_comparison,
            {"table": "purchase_orders", "unless": "quoted"},
        ),
        query_rows(
            ("schedule consolidation", consolidation_plan, {"unless": "planned"}),
            ("schedule tna-slippage", tna_slippage_board, ("blocked_present", "overdue_present")),
            ("schedule amendment-queue", amendment_queue_board, ("stale_amendments",)),
            (
                "schedule capacity-profile",
                schedule_capacity_profile,
                ("infeasible_present", "tight_present"),
            ),
            (
                "schedule capacity-forecast",
                capacity_forecast,
                ("infeasible_present", "tight_present"),
            ),
            (
                "schedule booking-cutoffs",
                booking_cutoff_delay_risk,
                (
                    "cutoff_missed_present",
                    "etd_after_ship_present",
                    "cutoff_imminent_present",
                    "delay_risk",
                ),
            ),
        ),
    )


def label_commands() -> list[Command]:
    return [
        *domain_rows(
            production, ("label-batch print", print_batch), ("label-batch void", void_batch)
        ),
        *query_rows(
            ("label-batch payload", label_payload),
            ("label audit", serial_audit, {"unless": "contiguous"}),
            ("label plan", label_plan, {"table": "purchase_orders", "unless": "covered"}),
            ("barcode validate", validate_upc_command, {"unless": "valid"}),
        ),
    ]


def washing_commands() -> list[Command]:
    return command_table(
        ("production", "wash-batch complete", complete_wash, {"unless": "pass"}),
        ("production", "wash-batch fail", fail_wash),
        ("query", "wash-recipe cost", recipe_cost),
        ("query", "wash board", wash_board, {"unless": "clear"}),
        ("query", "wash shrinkage", shrinkage_trend, {"unless": "within"}),
        ("query", "wash schedule", wash_schedule, {"unless": "scheduled"}),
        ("production_read", "wash process-board", wash_process_board, ("shrinkage_over_target",)),
    )


def stock_ageing_commands() -> list[Command]:
    return command_table(
        ("query", "fabric ageing", fabric_ageing_board, {"unless": "current"}),
        ("query", "trim cover", trim_cover, {"unless": "covered"}),
        ("query", "remnant plan", remnant_plan, {"unless": "usable"}),
    )


def people_commands() -> list[Command]:
    return command_table(
        ("production_read", "sewing-line attendance", attendance_impact, {"unless": "normal"}),
        ("query", "people skill-matrix", skill_matrix, {"unless": "covered"}),
        ("production_read", "people training-plan", training_plan, {"unless": "at_target"}),
    )


def maintenance_commands() -> list[Command]:
    return command_table(
        ("production", "maintenance-job complete", complete_job),
        (
            "production_read",
            "machine board",
            machine_board_mode,
            ("maintenance_due", "critical_present", "at_risk_present", "watch_present"),
        ),
        ("query", "machine history", machine_history, {"unless": "recorded"}),
        (
            "production_read",
            "machine downtime-pareto",
            downtime_pareto_board,
            ("concentrated_downtime",),
        ),
        (
            "production_read",
            "maintenance backlog",
            maintenance_backlog_board,
            ("backlog_stale", "overdue_present"),
        ),
        (
            "production_read",
            "machine replacement-candidates",
            replacement_candidates,
            ("replacement_due", "watch_present"),
        ),
        (
            "production_read",
            "machine reliability-forecast",
            reliability_forecast_board,
            (
                "degenerate_failure_history",
                "weibull_fit_unbounded",
                "insufficient_failure_history",
                "downtime_exceeds_horizon",
                "low_confidence_forecast",
                "wear_out_pattern",
                "early_failure_pattern",
            ),
        ),
    )


def energy_commands() -> list[Command]:
    return command_table(
        ("production_read", "energy board", energy_board, {"unless": "recorded"}),
        ("query", "utility-meter history", meter_history, {"unless": "recorded"}),
        ("production_read", "energy peak-demand", peak_demand_board, ("peak_spike_present",)),
        (
            "production_read",
            "energy load-shift",
            load_shift_plan,
            {"unless": "shift_saving_available"},
        ),
        (
            "production_read",
            "energy meter-freshness",
            meter_freshness_board,
            ("stale_meter_present",),
        ),
    )


def round3_commands() -> list[Command]:
    return (
        scheduling_commands()
        + label_commands()
        + washing_commands()
        + stock_ageing_commands()
        + people_commands()
        + maintenance_commands()
        + energy_commands()
        + commercial_commands()
    )
