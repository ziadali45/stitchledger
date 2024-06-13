"""Planning commands: shipment readiness and required output rows."""

from __future__ import annotations

from stitchledger.cli import Command, num
from stitchledger.commands_common import AS_OF, KEY, query
from stitchledger.commands_common import domain_row as row
from stitchledger.domain_schedule import order_board, order_readiness, required_output

PO = "purchase_orders"


def planning_commands() -> list[Command]:
    return [
        row(
            query,
            "purchase-order readiness",
            order_readiness,
            (KEY, AS_OF),
            table=PO,
            negative=("at_risk", "overdue"),
            help="stage-by-stage shipment readiness with blockers",
        ),
        row(
            query,
            "purchase-order required-output",
            required_output,
            (KEY, AS_OF, num("efficiency_bp", 8000)),
            table=PO,
            negative=("infeasible", "overdue"),
            help="pieces per business day needed versus demonstrated rate",
        ),
        row(
            query,
            "planning order-board",
            order_board,
            (AS_OF, num("limit", 50)),
            negative=("overdue_orders",),
            help="open orders with stage percentages, soonest ship first",
        ),
    ]
