"""Planning commands: shipment readiness and required output rows."""

from __future__ import annotations

from stitchledger.cli import Command, num
from stitchledger.commands_common import AS_OF, KEY, domain_row, query
from stitchledger.domain_schedule import order_board, order_readiness, required_output

PO = "purchase_orders"


def planning_commands() -> list[Command]:
    return [
        domain_row(
            query,
            "purchase-order readiness",
            order_readiness,
            (KEY, AS_OF),
            table=PO,
            date_field="as_of",
            negative=("at_risk", "overdue"),
            help="stage-by-stage shipment readiness with blockers",
        ),
        domain_row(
            query,
            "purchase-order required-output",
            required_output,
            (KEY, AS_OF, num("efficiency_bp", 8000)),
            table=PO,
            fields=("efficiency_bp",),
            date_field="as_of",
            negative=("infeasible", "overdue"),
            help="pieces per business day needed versus demonstrated rate",
        ),
        domain_row(
            query,
            "planning order-board",
            order_board,
            (AS_OF, num("limit", 50)),
            fields=("limit",),
            date_field="as_of",
            negative=("overdue_orders",),
            help="open orders with stage percentages, soonest ship first",
        ),
    ]
