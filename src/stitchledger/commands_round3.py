"""Declared domain-command rows for scheduling and later round-3 areas."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, req
from stitchledger.commands_commercial import commercial_commands
from stitchledger.commands_common import AS_OF, KEY, finance, production, query, write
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
from stitchledger.domain_scheduling import (
    advance_booking,
    consolidation_plan,
    quote_comparison,
    reschedule_booking,
    schedule_board,
)
from stitchledger.domain_stock_ageing import fabric_ageing, remnant_plan, trim_cover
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
            table="shipment_bookings",
            help="advance a booking; loading checks audit release and packing",
        ),
        row(
            write,
            "shipment-booking reschedule",
            reschedule_booking,
            (KEY, req("etd"), req("eta"), req("cutoff_date")),
            table="shipment_bookings",
            help="move an unloaded booking to new cutoff/ETD/ETA dates",
        ),
        row(query, "schedule board", schedule_board, (AS_OF,), unless="clear"),
        row(
            finance,
            "freight-quote compare",
            quote_comparison,
            (KEY, req("cbm"), AS_OF),
            table="purchase_orders",
            unless="quoted",
            help="price valid freight quotes for an order volume",
        ),
        row(query, "schedule consolidation", consolidation_plan, (AS_OF,), unless="planned"),
    ]


def label_commands() -> list[Command]:
    return [
        row(production, "label-batch print", print_batch, (KEY,), table="label_batches"),
        row(
            production, "label-batch void", void_batch, (KEY, req("reason")), table="label_batches"
        ),
        row(
            query,
            "label-batch payload",
            label_payload,
            (KEY, Arg("serial", kind="int", required=True)),
            table="label_batches",
        ),
        row(query, "label audit", serial_audit, (req("prefix"),), unless="contiguous"),
        row(
            query,
            "label plan",
            label_plan,
            (KEY, Arg("pieces_per_carton", kind="int", required=True)),
            table="purchase_orders",
            unless="covered",
        ),
        row(query, "barcode validate", validate_upc_command, (req("upc"),), unless="valid"),
    ]


def washing_commands() -> list[Command]:
    return [
        row(
            production,
            "wash-batch complete",
            complete_wash,
            (KEY, Arg("shrinkage_bp", kind="int", required=True), req("completed_date")),
            table="wash_batches",
            unless="pass",
        ),
        row(production, "wash-batch fail", fail_wash, (KEY, req("reason")), table="wash_batches"),
        row(
            query,
            "wash-recipe cost",
            recipe_cost,
            (
                KEY,
                Arg("quantity", kind="int", required=True),
                req("garment_weight_kg"),
                Arg("chemical_cents_per_kg", kind="int", required=True),
                Arg("water_cents_per_1000l", kind="int", required=True),
                Arg("energy_cents_per_kwh", kind="int", required=True),
            ),
            table="wash_recipes",
        ),
        row(query, "wash board", wash_board, (), unless="clear"),
        row(query, "wash shrinkage", shrinkage_trend, (), unless="within"),
    ]


def stock_ageing_commands() -> list[Command]:
    return [
        row(query, "fabric ageing", fabric_ageing, (AS_OF,), unless="current"),
        row(query, "trim cover", trim_cover, (), unless="covered"),
        row(query, "remnant plan", remnant_plan, (req("min_metres"),), unless="usable"),
    ]


def people_commands() -> list[Command]:
    return [
        row(
            production,
            "sewing-line attendance",
            attendance_impact,
            (KEY, req("period")),
            table="sewing_lines",
            unless="normal",
            mutation=False,
        ),
        row(query, "people skill-matrix", skill_matrix, (), unless="covered"),
        row(
            production,
            "people training-plan",
            training_plan,
            (Arg("target_efficiency_bp", kind="int", required=True),),
            unless="at_target",
            mutation=False,
        ),
    ]


def maintenance_commands() -> list[Command]:
    return [
        row(
            production,
            "maintenance-job complete",
            complete_job,
            (
                KEY,
                req("completed_date"),
                Arg("downtime_minutes", kind="int", required=True),
                req("cost"),
            ),
            table="maintenance_jobs",
        ),
        row(production, "machine board", machine_board, (AS_OF,), unless="covered", mutation=False),
        row(query, "machine history", machine_history, (KEY,), table="machines", unless="recorded"),
    ]


def energy_commands() -> list[Command]:
    return [
        row(
            production,
            "energy board",
            energy_board,
            (req("period"),),
            unless="recorded",
            mutation=False,
        ),
        row(
            query,
            "utility-meter history",
            meter_history,
            (KEY,),
            table="utility_meters",
            unless="recorded",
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
