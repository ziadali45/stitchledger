"""Pooled multi-order cutting: shared rolls, orders, and plans.

Orders sharing one fabric and colour need not each strand their
own roll remnants: pooled, one roll can carry lays for several
orders and a remnant too short for one order's marker may still
carry another's. The comparison baseline is the siloed plan --
orders planned in stated order, an opened roll consumed wholly by
its order (its remnant retained as stock but unavailable to later
orders), unopened rolls carrying over. Both sides are measured on
one boundary, the smallest effective lay among the orders: a
remnant at or above it can still carry some order's lay and is
reusable, below it stranded. Waste is stranded metres plus
end-loss trim, as in the single-order analysis.

Remnant reuse valuation prices that retained stock: reusable
metres at the stated rate per metre, stranded metres at zero, so
net fabric value (opened value minus remnant value) is exactly
marker plus waste priced at the same rate. The rate is a stated
input, never a looked-up price; zero states no valuation and the
value figures are then exact zeroes, not estimates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from stitchledger.errors import out_of_range
from stitchledger.render import Payload

_MAX_POOLED_ORDERS = 8
_ORDER_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


@dataclass(frozen=True)
class OrderDemand:
    """One order's lay demand in a pooled cutting simulation."""

    code: str
    lay_length_m: Decimal
    lays_required: int

    def effective_lay_m(self, end_loss_m: Decimal) -> Decimal:
        return self.lay_length_m + end_loss_m


def parse_pooled_orders(spec: str) -> tuple[OrderDemand, ...]:
    """Parse ``CODE:LAY_MxLAYS`` entries separated by commas.

    Typed refusals for anything malformed: a silently dropped or
    misread order would price a pool nobody asked for. At least
    two orders are required -- one order is the plain plan.
    """
    orders: list[OrderDemand] = []
    for entry in spec.split(","):
        code, sep, demand = entry.strip().partition(":")
        lay_text, cross, lays_text = demand.partition("x")
        if not sep or not cross or not _ORDER_CODE.match(code):
            raise out_of_range(
                "pooled_orders entries must be CODE:LAY_MxLAYS", field="pooled_orders"
            )
        try:
            lay_length = Decimal(lay_text)
        except InvalidOperation:
            raise out_of_range(
                f"pooled_orders lay length for {code} is not a number",
                field="pooled_orders",
            ) from None
        if not lays_text.isdigit():
            raise out_of_range(
                f"pooled_orders lays for {code} must be a positive integer",
                field="pooled_orders",
            )
        orders.append(OrderDemand(code, lay_length, int(lays_text)))
    if len(orders) < 2:
        raise out_of_range("pooled_orders needs at least two orders", field="pooled_orders")
    if len(orders) > _MAX_POOLED_ORDERS:
        raise out_of_range(
            f"pooled_orders allows at most {_MAX_POOLED_ORDERS} orders", field="pooled_orders"
        )
    if len({order.code for order in orders}) != len(orders):
        raise out_of_range("pooled_orders order codes must be unique", field="pooled_orders")
    for order in orders:
        if not order.lay_length_m.is_finite() or not 0 < order.lay_length_m <= 100_000:
            raise out_of_range(
                f"pooled_orders lay length for {order.code} must be in (0, 100000]",
                field="pooled_orders",
            )
        if not 0 < order.lays_required <= 100_000:
            raise out_of_range(
                f"pooled_orders lays for {order.code} must be in [1, 100000]",
                field="pooled_orders",
            )
    return tuple(orders)


@dataclass(frozen=True)
class PooledCut:
    """One opened roll's lays, split by the orders they serve."""

    code: str
    shade_lot: str
    free_m: Decimal
    lays_by_order: tuple[tuple[str, int], ...]
    used_m: Decimal

    @property
    def lays(self) -> int:
        return sum(count for _code, count in self.lays_by_order)

    @property
    def remnant_m(self) -> Decimal:
        return self.free_m - self.used_m

    def payload(self, boundary_m: Decimal) -> Payload:
        remnant = self.remnant_m
        return {
            "roll": self.code,
            "shade_lot": self.shade_lot,
            "free_m": str(self.free_m),
            "lays_by_order": dict(self.lays_by_order),
            "lays": self.lays,
            "used_m": str(self.used_m),
            "remnant_m": str(remnant),
            "remnant_state": (
                "exhausted" if remnant == 0
                else "reusable" if remnant >= boundary_m
                else "stranded"
            ),
        }


@dataclass(frozen=True)
class MultiOrderPlan:
    """A lay assignment for several orders over shared rolls."""

    cuts: tuple[PooledCut, ...]
    orders: tuple[OrderDemand, ...]
    planned_by_order: tuple[int, ...]
    end_loss_m: Decimal
    boundary_m: Decimal
    method: str

    @property
    def lays_planned(self) -> int:
        return sum(self.planned_by_order)

    @property
    def lays_required(self) -> int:
        return sum(order.lays_required for order in self.orders)

    @property
    def shortfall_lays(self) -> int:
        return self.lays_required - self.lays_planned

    @property
    def opened_m(self) -> Decimal:
        return sum((cut.free_m for cut in self.cuts), Decimal(0))

    @property
    def used_m(self) -> Decimal:
        return sum((cut.used_m for cut in self.cuts), Decimal(0))

    @property
    def stranded_m(self) -> Decimal:
        return sum(
            (cut.remnant_m for cut in self.cuts if Decimal(0) < cut.remnant_m < self.boundary_m),
            Decimal(0),
        )

    @property
    def reusable_m(self) -> Decimal:
        return sum(
            (cut.remnant_m for cut in self.cuts if cut.remnant_m >= self.boundary_m),
            Decimal(0),
        )

    @property
    def waste_m(self) -> Decimal:
        """Stranded metres plus end-loss trim on every planned lay."""
        return self.stranded_m + self.end_loss_m * self.lays_planned

    def objective(self) -> tuple[int, Decimal, int, Decimal, Decimal]:
        """Lexicographic cost, the pooled analogue of the plan's."""
        return (
            self.shortfall_lays,
            self.waste_m,
            len(self.cuts),
            -self.reusable_m,
            self.opened_m,
        )

    def payload(self, remnant_value_per_m: Decimal) -> Payload:
        rate = remnant_value_per_m
        return {
            "method": self.method,
            "lays_planned": self.lays_planned,
            "shortfall_lays": self.shortfall_lays,
            "planned_by_order": {
                order.code: planned
                for order, planned in zip(self.orders, self.planned_by_order, strict=True)
            },
            "shortfall_by_order": {
                order.code: order.lays_required - planned
                for order, planned in zip(self.orders, self.planned_by_order, strict=True)
            },
            "rolls_opened": len(self.cuts),
            "opened_m": str(self.opened_m),
            "used_m": str(self.used_m),
            "marker_m": str(self.used_m - self.end_loss_m * self.lays_planned),
            "end_loss_total_m": str(self.end_loss_m * self.lays_planned),
            "stranded_m": str(self.stranded_m),
            "reusable_m": str(self.reusable_m),
            "waste_m": str(self.waste_m),
            "valuation": {
                "remnant_value_per_m": str(rate),
                "reusable_remnant_value": str(self.reusable_m * rate),
                "stranded_remnant_value": str(Decimal(0) * rate),
                "opened_value": str(self.opened_m * rate),
                "waste_value": str(self.waste_m * rate),
                "net_fabric_value": str((self.opened_m - self.reusable_m) * rate),
            },
            "rolls": [cut.payload(self.boundary_m) for cut in self.cuts],
        }


def multi_order_plan(
    cuts: list[PooledCut],
    orders: tuple[OrderDemand, ...],
    end_loss_m: Decimal,
    method: str,
) -> MultiOrderPlan:
    planned = [0] * len(orders)
    index = {order.code: position for position, order in enumerate(orders)}
    for cut in cuts:
        for code, count in cut.lays_by_order:
            planned[index[code]] += count
    return MultiOrderPlan(
        cuts=tuple(cuts),
        orders=orders,
        planned_by_order=tuple(planned),
        end_loss_m=end_loss_m,
        boundary_m=min(order.effective_lay_m(end_loss_m) for order in orders),
        method=method,
    )
