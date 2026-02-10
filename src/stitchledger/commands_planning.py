"""Planning commands: readiness, required output and dispatch rows."""

from __future__ import annotations

from stitchledger.command_types import Command
from stitchledger.commands_common import command_table
from stitchledger.domain_dispatch import dispatch_board, dispatch_sequence
from stitchledger.domain_expedite import expedite_plan
from stitchledger.domain_schedule import order_board, order_readiness, required_output

PO = "purchase_orders"


def planning_commands() -> list[Command]:
    return command_table(
        ("query", "purchase-order readiness", order_readiness, ("at_risk", "overdue")),
        ("query", "purchase-order required-output", required_output, ("infeasible", "overdue")),
        ("query", "planning order-board", order_board, ("overdue_orders",)),
        ("query", "planning dispatch-board", dispatch_board, ("expedite", "tight")),
        ("query", "planning dispatch-sequence", dispatch_sequence, ("late",)),
        ("query", "planning expedite-plan", expedite_plan, ("overdue_present", "overtime_short")),
    )
