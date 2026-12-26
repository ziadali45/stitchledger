"""Planning commands: readiness, required output and dispatch rows."""

from __future__ import annotations

from stitchledger.command_types import Command
from stitchledger.commands_common import query_rows
from stitchledger.domain_dispatch import dispatch_board, dispatch_sequence
from stitchledger.domain_expedite import expedite_plan
from stitchledger.domain_order_book import order_board
from stitchledger.domain_schedule import order_readiness, required_output

PO = "purchase_orders"


def planning_commands() -> list[Command]:
    return query_rows(
        ("purchase-order readiness", order_readiness, ("at_risk", "overdue")),
        ("purchase-order required-output", required_output, ("infeasible", "overdue")),
        (
            "planning order-board",
            order_board,
            ("overdue_orders", "order_book_overdue", "order_book_concentrated", "order_book_empty"),
        ),
        ("planning dispatch-board", dispatch_board, ("expedite", "tight")),
        ("planning dispatch-sequence", dispatch_sequence, ("late",)),
        ("planning expedite-plan", expedite_plan, ("overdue_present", "overtime_short")),
    )
