"""Planning commands: readiness, required output and dispatch rows."""

from __future__ import annotations

from stitchledger.command_types import Command
from stitchledger.commands_common import domain_row as row
from stitchledger.commands_common import query
from stitchledger.domain_dispatch import dispatch_board, dispatch_sequence, expedite_plan
from stitchledger.domain_schedule import order_board, order_readiness, required_output

PO = "purchase_orders"


def planning_commands() -> list[Command]:
    return [
        row(
            query,
            "purchase-order readiness",
            order_readiness,
            negative=("at_risk", "overdue"),
            help="stage-by-stage shipment readiness with blockers",
        ),
        row(
            query,
            "purchase-order required-output",
            required_output,
            negative=("infeasible", "overdue"),
            help="pieces per business day needed versus demonstrated rate",
        ),
        row(
            query,
            "planning order-board",
            order_board,
            negative=("overdue_orders",),
            help="open orders with stage percentages, soonest ship first",
        ),
        row(
            query,
            "planning dispatch-board",
            dispatch_board,
            negative=("expedite", "tight"),
            help="open orders ranked by critical ratio against pooled capacity",
        ),
        row(
            query,
            "planning dispatch-sequence",
            dispatch_sequence,
            negative=("late",),
            help="pooled-capacity finish dates and tardiness under one dispatch rule",
        ),
        row(
            query,
            "planning expedite-plan",
            expedite_plan,
            negative=("overdue_present", "overtime_short"),
            help="capacity uplift each expedite order needs, judged against overtime",
        ),
    ]
