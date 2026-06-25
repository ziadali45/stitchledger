"""Cross-entity create validators for the generic record engine.

Update validators guard a merged row against floors; create
validators guard a new row against the records it joins, so a
cross-entity violation refuses at write time instead of surfacing
later as a data-quality assertion. Each validator receives the
session and the coerced values inside the create transaction and
refuses with a typed ``create_guard`` error naming the field.
Bundle import does not run these: its partial-apply contract
applies rows as stated and the DQ catalogue flags legacy states.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import NoReturn

from stitchledger.errors import refuse
from stitchledger.spec_types import CREATE_VALIDATORS, Entity
from stitchledger.store import Session, row_int, row_text

CreateValidator = Callable[[Session, Entity, Mapping[str, object]], None]


def _guard(entity: Entity, field_name: str, message: str, floor: object) -> NoReturn:
    refuse("create_guard",
        f"{entity.name} {field_name} {message}",
        entity=entity.name,
        field=field_name,
        floor=str(floor),
    )


def _value(values: Mapping[str, object], name: str) -> int:
    return int(str(values[name]))


def _invoice_buyer_match(session: Session, entity: Entity,
                         values: Mapping[str, object]) -> None:
    order = session.fetchone(
        "SELECT buyer_id FROM purchase_orders WHERE id = ?", (_value(values, "po_id"),)
    )
    if order is not None and row_int(order, "buyer_id") != _value(values, "buyer_id"):
        _guard(entity, "buyer_id", "does not match the order buyer", order["buyer_id"])


def _bundle_plan_cap(session: Session, entity: Entity,
                     values: Mapping[str, object]) -> None:
    plan = session.fetchone(
        "SELECT planned_qty, status FROM cut_plans WHERE id = ?",
        (_value(values, "cut_plan_id"),),
    )
    if plan is None:
        return
    if row_text(plan, "status") in ("cut", "cancelled"):
        _guard(entity, "cut_plan_id",
               f"is {plan['status']}; bundles join a planned or cutting plan",
               plan["status"])
    bundled = session.scalar_int(
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM bundles WHERE cut_plan_id = ?",
        (_value(values, "cut_plan_id"),),
    )
    if bundled + _value(values, "quantity") > row_int(plan, "planned_qty"):
        _guard(entity, "quantity",
               f"takes bundled pieces over planned {plan['planned_qty']}",
               row_int(plan, "planned_qty") - bundled)


CREATE_VALIDATOR_FNS: dict[str, CreateValidator] = {
    "bundle_plan_cap": _bundle_plan_cap,
    "invoice_buyer_match": _invoice_buyer_match,
}

if set(CREATE_VALIDATOR_FNS) != set(CREATE_VALIDATORS):
    raise RuntimeError("create validator registry disagrees with the declared set")
