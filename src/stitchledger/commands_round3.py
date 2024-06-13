"""Declared domain-command rows for scheduling and later round-3 areas."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, req
from stitchledger.commands_common import AS_OF, KEY, approve, finance, query, write
from stitchledger.commands_common import domain_row as row
from stitchledger.domain_penalty import (
    accrue_penalties,
    penalty_exposure,
    settle_debit_note,
    waive_accrual,
)
from stitchledger.domain_scheduling import (
    advance_booking,
    consolidation_plan,
    quote_comparison,
    reschedule_booking,
    schedule_board,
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


def penalty_commands() -> list[Command]:
    return [
        row(finance, "penalty accrue", accrue_penalties, (AS_OF,), mutation=True),
        row(finance, "penalty exposure", penalty_exposure, (AS_OF,), unless="clear"),
        row(
            approve,
            "penalty-accrual waive",
            waive_accrual,
            (KEY, req("reason")),
            table="penalty_accruals",
        ),
        row(
            finance,
            "debit-note settle",
            settle_debit_note,
            (KEY, req("amount")),
            table="debit_notes",
            mutation=True,
        ),
    ]


def round3_commands() -> list[Command]:
    return scheduling_commands() + penalty_commands()
