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
        row(query, "purchase-order readiness", order_readiness, negative=("at_risk", "overdue")),
        row(
            query,
            "purchase-order required-output",
            required_output,
            negative=("infeasible", "overdue"),
        ),
        row(query, "planning order-board", order_board, negative=("overdue_orders",)),
        row(query, "planning dispatch-board", dispatch_board, negative=("expedite", "tight")),
        row(query, "planning dispatch-sequence", dispatch_sequence, negative=("late",)),
        row(
            query,
            "planning expedite-plan",
            expedite_plan,
            negative=("overdue_present", "overtime_short"),
        ),
    ]
