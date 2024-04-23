"""Planning commands: shipment readiness and required output rows."""

from __future__ import annotations

from stitchledger.cli import Command, num
from stitchledger.commands_common import AS_OF, KEY, adapt, query
from stitchledger.domain_schedule import order_board, order_readiness, required_output


def planning_commands() -> list[Command]:
    return [
        query(
            "purchase-order readiness",
            adapt(
                order_readiness,
                table="purchase_orders",
                date_field="as_of",
                negative=lambda r: r["verdict"] in {"at_risk", "overdue"},
            ),
            (KEY, AS_OF),
            help="stage-by-stage shipment readiness with blockers",
        ),
        query(
            "purchase-order required-output",
            adapt(
                required_output,
                table="purchase_orders",
                fields=("efficiency_bp",),
                date_field="as_of",
                negative=lambda r: r["verdict"] in {"infeasible", "overdue"},
            ),
            (KEY, AS_OF, num("efficiency_bp", 8000)),
            help="pieces per business day needed versus demonstrated rate",
        ),
        query(
            "planning order-board",
            adapt(
                order_board,
                fields=("limit",),
                date_field="as_of",
                negative=lambda r: r["verdict"] == "overdue_orders",
            ),
            (AS_OF, num("limit", 50)),
            help="open orders with stage percentages, soonest ship first",
        ),
    ]
