"""Declared domain-command rows for scheduling and later round-3 areas."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, req
from stitchledger.commands_common import AS_OF, KEY, domain_row, finance, query, write
from stitchledger.domain_scheduling import (
    advance_booking,
    consolidation_plan,
    quote_comparison,
    reschedule_booking,
    schedule_board,
)


def scheduling_commands() -> list[Command]:
    return [
        domain_row(
            write,
            "shipment-booking advance",
            advance_booking,
            (KEY, Arg("to_status", required=True, choices=("loaded", "sailed", "arrived"))),
            table="shipment_bookings",
            help="advance a booking; loading checks audit release and packing",
        ),
        domain_row(
            write,
            "shipment-booking reschedule",
            reschedule_booking,
            (KEY, req("etd"), req("eta"), req("cutoff_date")),
            table="shipment_bookings",
            help="move an unloaded booking to new cutoff/ETD/ETA dates",
        ),
        domain_row(
            query,
            "schedule board",
            schedule_board,
            (AS_OF,),
            unless="clear",
            help="open orders with booking, packing and cutoff risk",
        ),
        domain_row(
            finance,
            "freight-quote compare",
            quote_comparison,
            (KEY, req("cbm"), AS_OF),
            table="purchase_orders",
            unless="quoted",
            help="price valid freight quotes for an order volume",
        ),
        domain_row(
            query,
            "schedule consolidation",
            consolidation_plan,
            (AS_OF,),
            unless="planned",
            help="open orders grouped by buyer and ship week",
        ),
    ]


def round3_commands() -> list[Command]:
    return scheduling_commands()
