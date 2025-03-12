"""Declared domain-command rows for scheduling and later round-3 areas."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command
from stitchledger.commands_commercial import commercial_commands
from stitchledger.commands_common import (
    KEY,
    domain_rows,
    finance,
    production,
    production_rows,
    query,
    query_rows,
    write_rows,
)
from stitchledger.commands_common import domain_row as row
from stitchledger.domain_attendance import attendance_impact, skill_matrix, training_plan
from stitchledger.domain_capacity_profile import schedule_capacity_profile
from stitchledger.domain_energy import energy_board, meter_history
from stitchledger.domain_labels import (
    label_payload,
    label_plan,
    print_batch,
    serial_audit,
    validate_upc_command,
    void_batch,
)
from stitchledger.domain_maintenance import complete_job, machine_board, machine_history
from stitchledger.domain_reliability import (
    downtime_pareto_board,
    maintenance_backlog_board,
    replacement_candidates,
)
from stitchledger.domain_schedule_risk import (
    amendment_queue_board,
    booking_cutoff_board,
    tna_slippage_board,
)
from stitchledger.domain_scheduling import (
    advance_booking,
    consolidation_plan,
    quote_comparison,
    reschedule_booking,
    schedule_board,
)
from stitchledger.domain_stock_ageing import fabric_ageing, remnant_plan, trim_cover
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


def scheduling_commands() -> list[Command]:
    return [
        *write_rows(
            (
                "shipment-booking advance",
                advance_booking,
                {
                    "args": (
                        KEY,
                        Arg("to_status", required=True, choices=("loaded", "sailed", "arrived")),
                    )
                },
            ),
            ("shipment-booking reschedule", reschedule_booking),
        ),
        row(query, "schedule board", schedule_board, unless="clear"),
        row(
            finance,
            "freight-quote compare",
            quote_comparison,
            table="purchase_orders",
            unless="quoted",
        ),
        *query_rows(
            ("schedule consolidation", consolidation_plan, {"unless": "planned"}),
            ("schedule tna-slippage", tna_slippage_board, ("blocked_present", "overdue_present")),
            ("schedule amendment-queue", amendment_queue_board, ("stale_amendments",)),
            (
                "schedule capacity-profile",
                schedule_capacity_profile,
                ("infeasible_present", "tight_present"),
            ),
            (
                "schedule booking-cutoffs",
                booking_cutoff_board,
                ("cutoff_missed_present", "etd_after_ship_present", "cutoff_imminent_present"),
            ),
        ),
    ]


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
    return [
        *production_rows(
            ("wash-batch complete", complete_wash, {"unless": "pass"}),
            ("wash-batch fail", fail_wash),
        ),
        *query_rows(
            ("wash-recipe cost", recipe_cost),
            ("wash board", wash_board, {"unless": "clear"}),
            ("wash shrinkage", shrinkage_trend, {"unless": "within"}),
        ),
        row(
            production,
            "wash process-board",
            wash_process_board,
            negative=("shrinkage_over_target",),
            mutation=False,
        ),
    ]


def stock_ageing_commands() -> list[Command]:
    return [
        *query_rows(
            ("fabric ageing", fabric_ageing, {"unless": "current"}),
            ("trim cover", trim_cover, {"unless": "covered"}),
            ("remnant plan", remnant_plan, {"unless": "usable"}),
        )
    ]


def people_commands() -> list[Command]:
    return [
        row(
            production, "sewing-line attendance", attendance_impact, unless="normal", mutation=False
        ),
        row(query, "people skill-matrix", skill_matrix, unless="covered"),
        row(production, "people training-plan", training_plan, unless="at_target", mutation=False),
    ]


def maintenance_commands() -> list[Command]:
    return [
        *production_rows(
            ("maintenance-job complete", complete_job),
            ("machine board", machine_board, {"unless": "covered", "mutation": False}),
        ),
        row(query, "machine history", machine_history, unless="recorded"),
        *production_rows(
            (
                "machine downtime-pareto",
                downtime_pareto_board,
                ("concentrated_downtime",),
                {"mutation": False},
            ),
            (
                "maintenance backlog",
                maintenance_backlog_board,
                ("backlog_stale", "overdue_present"),
                {"mutation": False},
            ),
            (
                "machine replacement-candidates",
                replacement_candidates,
                ("replacement_due", "watch_present"),
                {"mutation": False},
            ),
        ),
    ]


def energy_commands() -> list[Command]:
    return [
        row(production, "energy board", energy_board, unless="recorded", mutation=False),
        row(query, "utility-meter history", meter_history, unless="recorded"),
        *production_rows(
            ("energy peak-demand", peak_demand_board, ("peak_spike_present",), {"mutation": False}),
            (
                "energy meter-freshness",
                meter_freshness_board,
                ("stale_meter_present",),
                {"mutation": False},
            ),
        ),
    ]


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
