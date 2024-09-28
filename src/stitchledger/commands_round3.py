"""Declared domain-command rows for scheduling and later round-3 areas."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command
from stitchledger.commands_commercial import commercial_commands
from stitchledger.commands_common import KEY, finance, production, query, write
from stitchledger.commands_common import domain_row as row
from stitchledger.domain_attendance import attendance_impact, skill_matrix, training_plan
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
        row(
            write,
            "shipment-booking advance",
            advance_booking,
            (KEY, Arg("to_status", required=True, choices=("loaded", "sailed", "arrived"))),
        ),
        row(write, "shipment-booking reschedule", reschedule_booking),
        row(query, "schedule board", schedule_board, unless="clear"),
        row(
            finance,
            "freight-quote compare",
            quote_comparison,
            table="purchase_orders",
            unless="quoted",
        ),
        row(query, "schedule consolidation", consolidation_plan, unless="planned"),
        row(
            query,
            "schedule tna-slippage",
            tna_slippage_board,
            negative=("blocked_present", "overdue_present"),
            mutation=False,
        ),
        row(
            query,
            "schedule amendment-queue",
            amendment_queue_board,
            negative=("stale_amendments",),
            mutation=False,
        ),
        row(
            query,
            "schedule booking-cutoffs",
            booking_cutoff_board,
            negative=("cutoff_missed_present", "etd_after_ship_present", "cutoff_imminent_present"),
            mutation=False,
        ),
    ]


def label_commands() -> list[Command]:
    return [
        row(production, "label-batch print", print_batch),
        row(production, "label-batch void", void_batch),
        row(query, "label-batch payload", label_payload),
        row(query, "label audit", serial_audit, unless="contiguous"),
        row(query, "label plan", label_plan, table="purchase_orders", unless="covered"),
        row(query, "barcode validate", validate_upc_command, unless="valid"),
    ]


def washing_commands() -> list[Command]:
    return [
        row(production, "wash-batch complete", complete_wash, unless="pass"),
        row(production, "wash-batch fail", fail_wash),
        row(query, "wash-recipe cost", recipe_cost),
        row(query, "wash board", wash_board, unless="clear"),
        row(query, "wash shrinkage", shrinkage_trend, unless="within"),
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
        row(query, "fabric ageing", fabric_ageing, unless="current"),
        row(query, "trim cover", trim_cover, unless="covered"),
        row(query, "remnant plan", remnant_plan, unless="usable"),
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
        row(production, "maintenance-job complete", complete_job),
        row(production, "machine board", machine_board, unless="covered", mutation=False),
        row(query, "machine history", machine_history, unless="recorded"),
        row(
            production,
            "machine downtime-pareto",
            downtime_pareto_board,
            negative=("concentrated_downtime",),
            mutation=False,
        ),
        row(
            production,
            "maintenance backlog",
            maintenance_backlog_board,
            negative=("backlog_stale", "overdue_present"),
            mutation=False,
        ),
        row(
            production,
            "machine replacement-candidates",
            replacement_candidates,
            negative=("replacement_due", "watch_present"),
            mutation=False,
        ),
    ]


def energy_commands() -> list[Command]:
    return [
        row(production, "energy board", energy_board, unless="recorded", mutation=False),
        row(query, "utility-meter history", meter_history, unless="recorded"),
        row(
            production,
            "energy peak-demand",
            peak_demand_board,
            negative=("peak_spike_present",),
            mutation=False,
        ),
        row(
            production,
            "energy meter-freshness",
            meter_freshness_board,
            negative=("stale_meter_present",),
            mutation=False,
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
