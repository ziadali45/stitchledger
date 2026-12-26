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
from decimal import Decimal
from typing import NoReturn

from stitchledger.errors import refuse
from stitchledger.spec_types import CREATE_VALIDATORS, Entity
from stitchledger.store import Row, Session, Value, row_int, row_text

Values = Mapping[str, object]
CreateValidator = Callable[[Session, Entity, Values], None]
# One bound parameter of a declared probe: ("int"|"text", field name).
Param = tuple[str, str]


def _guard(entity: Entity, field_name: str, message: str, floor: object) -> NoReturn:
    refuse(
        "create_guard",
        f"{entity.name} {field_name} {message}",
        entity=entity.name,
        field=field_name,
        floor=str(floor),
    )


def _value(values: Values, name: str) -> int:
    return int(str(values[name]))


def _params(values: Values, params: tuple[Param, ...]) -> tuple[Value, ...]:
    """Bound probe parameters from coerced values, kind per field."""
    return tuple(
        _value(values, name) if kind == "int" else str(values[name]) for kind, name in params
    )


def _row(session: Session, sql: str, values: Values, *fields: str) -> Row | None:
    """The parent row a validator joins, bound by integer fields."""
    return session.fetchone(sql, tuple(_value(values, name) for name in fields))


def _unique(
    session: Session,
    entity: Entity,
    sql: str,
    params: tuple[Value, ...],
    field_name: str,
    message: str,
    floor: object,
) -> None:
    """Refuse when a COUNT probe finds the row this create would duplicate."""
    if session.scalar_int(sql, params):
        _guard(entity, field_name, message, floor)


def _unique_validator(
    sql: str, params: tuple[Param, ...], field_name: str, message: str, floor_field: str
) -> CreateValidator:
    """A uniqueness validator declared as one row: probe, bound fields,
    refused field, message (``{field}`` placeholders read the values)
    and the field stated as the floor. Pure-probe validators state
    that row in the registry instead of repeating the function shape.
    """

    def validate(session: Session, entity: Entity, values: Values) -> None:
        _unique(
            session,
            entity,
            sql,
            _params(values, params),
            field_name,
            message.format_map(values),
            values[floor_field],
        )

    return validate


def _cumulative_cap(
    session: Session,
    entity: Entity,
    field_name: str,
    sql: str,
    params: tuple[Value, ...],
    adding: int,
    cap: int,
    label: str,
) -> None:
    """Refuse when existing rows plus the new row exceed a cap."""
    existing = session.scalar_int(sql, params)
    if existing + adding > cap:
        _guard(entity, field_name, f"takes {label} over {cap}", cap - existing)


def _invoice_buyer_match(session: Session, entity: Entity, values: Values) -> None:
    order = _row(session, "SELECT buyer_id FROM purchase_orders WHERE id = ?", values, "po_id")
    if order is not None and row_int(order, "buyer_id") != _value(values, "buyer_id"):
        _guard(entity, "buyer_id", "does not match the order buyer", order["buyer_id"])


def _invoice_cumulative_cap(session: Session, entity: Entity, values: Values) -> None:
    # Order value and invoice amount are both buyer-currency cents
    # (money=buyer on both specs), so the cap compares exact integer
    # cents with no conversion. Void invoices release their amount
    # back to the order; every other state still claims it.
    if str(values.get("status", "issued")) == "void":
        return
    order = _row(
        session,
        "SELECT quantity, unit_price_cents FROM purchase_orders WHERE id = ?",
        values,
        "po_id",
    )
    if order is None:
        return
    _cumulative_cap(
        session,
        entity,
        "amount_cents",
        "SELECT COALESCE(SUM(amount_cents), 0) AS n FROM invoices"
        " WHERE po_id = ? AND status != 'void'",
        (_value(values, "po_id"),),
        _value(values, "amount_cents"),
        row_int(order, "quantity") * row_int(order, "unit_price_cents"),
        "invoiced cents for this order",
    )


def _bundle_plan_cap(session: Session, entity: Entity, values: Values) -> None:
    plan = _row(
        session, "SELECT planned_qty, status FROM cut_plans WHERE id = ?", values, "cut_plan_id"
    )
    if plan is None:
        return
    if row_text(plan, "status") in ("cut", "cancelled"):
        _guard(
            entity,
            "cut_plan_id",
            f"is {plan['status']}; bundles join a planned or cutting plan",
            plan["status"],
        )
    bundled = session.scalar_int(
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM bundles WHERE cut_plan_id = ?",
        (_value(values, "cut_plan_id"),),
    )
    if bundled + _value(values, "quantity") > row_int(plan, "planned_qty"):
        _guard(
            entity,
            "quantity",
            f"takes bundled pieces over planned {plan['planned_qty']}",
            row_int(plan, "planned_qty") - bundled,
        )


def _bundle_matrix(session: Session, entity: Entity, values: Values) -> None:
    # A bundle is cut for one cell of its order's colour-size
    # matrix, reached through the cut plan's order. Cells match
    # exactly, as po_line_unique states them; one aggregate query
    # tells a missing colour from a missing size within a colour
    # so the refusal names the field that is actually absent.
    plan = _row(session, "SELECT po_id FROM cut_plans WHERE id = ?", values, "cut_plan_id")
    if plan is None:
        return
    colour, size = str(values["colour"]), str(values["size"])
    matrix = session.fetchone(
        "SELECT COALESCE(SUM(colour = ? AND size = ?), 0) AS pair_n,"
        " COALESCE(SUM(colour = ?), 0) AS colour_n"
        " FROM po_lines WHERE po_id = ?",
        (colour, size, colour, row_int(plan, "po_id")),
    )
    if matrix is None or row_int(matrix, "pair_n"):
        return
    if not row_int(matrix, "colour_n"):
        _guard(entity, "colour", "is not in the order colour-size matrix", colour)
    _guard(entity, "size", f"has no {colour} line in the order colour-size matrix", size)


def _production_entry_bounds(session: Session, entity: Entity, values: Values) -> None:
    if _value(values, "defects") > _value(values, "produced"):
        _guard(entity, "defects", "exceeds produced pieces", values["produced"])
    line = _row(session, "SELECT operators FROM sewing_lines WHERE id = ?", values, "line_id")
    if line is not None and _value(values, "operators_present") > row_int(line, "operators"):
        _guard(entity, "operators_present", "exceeds the line roster", line["operators"])
    _unique(
        session,
        entity,
        "SELECT COUNT(*) AS n FROM production_entries WHERE line_id = ? AND po_id = ?"
        " AND entry_date = ? AND hour = ?",
        (
            _value(values, "line_id"),
            _value(values, "po_id"),
            str(values["entry_date"]),
            _value(values, "hour"),
        ),
        "hour",
        "already has an entry for this line, order and date",
        values["hour"],
    )


def _line_operator_unique(session: Session, entity: Entity, values: Values) -> None:
    # Only an active row holds a place: absent/left rows neither
    # block the operator code nor count toward the line roster
    # (the same active count the line_roster update floor uses).
    # Operator codes are stated codes, so they match exactly.
    if str(values.get("status", "active")) != "active":
        return
    _unique(
        session,
        entity,
        "SELECT COUNT(*) AS n FROM line_operators WHERE operator_code = ? AND status = 'active'",
        (str(values["operator_code"]),),
        "operator_code",
        "already holds an active line-operator row",
        values["operator_code"],
    )
    line = _row(session, "SELECT operators FROM sewing_lines WHERE id = ?", values, "line_id")
    if line is None:
        return
    _cumulative_cap(
        session,
        entity,
        "line_id",
        "SELECT COUNT(*) AS n FROM line_operators WHERE line_id = ? AND status = 'active'",
        (_value(values, "line_id"),),
        1,
        row_int(line, "operators"),
        "active roster",
    )


def _defect_record_cap(session: Session, entity: Entity, values: Values) -> None:
    inspection = _row(
        session, "SELECT sample_size FROM inspections WHERE id = ?", values, "inspection_id"
    )
    if inspection is None:
        return
    _cumulative_cap(
        session,
        entity,
        "count",
        "SELECT COALESCE(SUM(count), 0) AS n FROM defect_records WHERE inspection_id = ?",
        (_value(values, "inspection_id"),),
        _value(values, "count"),
        row_int(inspection, "sample_size"),
        "recorded defects",
    )


def _rework_bundle_cap(session: Session, entity: Entity, values: Values) -> None:
    bundle = _row(session, "SELECT quantity FROM bundles WHERE id = ?", values, "bundle_id")
    if bundle is not None and _value(values, "quantity") > row_int(bundle, "quantity"):
        _guard(entity, "quantity", "exceeds the bundle quantity", bundle["quantity"])


def _po_quantity(session: Session, values: Values) -> int | None:
    order = _row(session, "SELECT quantity FROM purchase_orders WHERE id = ?", values, "po_id")
    return None if order is None else row_int(order, "quantity")


def _finishing_process_cap(session: Session, entity: Entity, values: Values) -> None:
    po_quantity = _po_quantity(session, values)
    if po_quantity is None:
        return
    _cumulative_cap(
        session,
        entity,
        "quantity",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM finishing_entries"
        " WHERE po_id = ? AND process = ?",
        (_value(values, "po_id"), str(values["process"])),
        _value(values, "quantity"),
        po_quantity,
        f"{values['process']} finishing pieces",
    )


def _lc_share_cap(session: Session, entity: Entity, values: Values) -> None:
    _cumulative_cap(
        session,
        entity,
        "pct_bp",
        "SELECT COALESCE(SUM(pct_bp), 0) AS n FROM lc_milestones WHERE po_id = ?",
        (_value(values, "po_id"),),
        _value(values, "pct_bp"),
        10000,
        "LC shares in basis points",
    )


def _cost_actual_order(session: Session, entity: Entity, values: Values) -> None:
    order = _row(
        session, "SELECT order_date, status FROM purchase_orders WHERE id = ?", values, "po_id"
    )
    if order is None:
        return
    if row_text(order, "status") == "cancelled":
        _guard(entity, "po_id", "is cancelled; costs do not accrue to it", "cancelled")
    if str(values["recorded_date"]) < row_text(order, "order_date"):
        _guard(entity, "recorded_date", "precedes the order date", order["order_date"])


def _subcontract_cap(session: Session, entity: Entity, values: Values) -> None:
    po_quantity = _po_quantity(session, values)
    if po_quantity is None:
        return
    _cumulative_cap(
        session,
        entity,
        "quantity",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM subcontract_orders"
        " WHERE po_id = ? AND status != 'cancelled'",
        (_value(values, "po_id"),),
        _value(values, "quantity"),
        po_quantity,
        "subcontracted pieces",
    )


def _freight_route(session: Session, entity: Entity, values: Values) -> None:
    if str(values["origin"]).strip().lower() == str(values["destination"]).strip().lower():
        _guard(entity, "destination", "matches the origin", values["origin"])


def _remnant_roll_cap(session: Session, entity: Entity, values: Values) -> None:
    """Remnants are cut from the roll: their metres cannot exceed it.

    Scrapped remnants release their metres back to the roll; every
    other state still holds cloth that came off it. Decimal text
    sums through dec_sum so no float touches the comparison.
    """
    roll = _row(session, "SELECT length_m FROM fabric_rolls WHERE id = ?", values, "roll_id")
    if roll is None:
        return
    held = session.fetchone(
        "SELECT COALESCE(dec_sum(metres), '0') AS total FROM remnants"
        " WHERE roll_id = ? AND status != 'scrapped'",
        (_value(values, "roll_id"),),
    )
    length = Decimal(str(roll["length_m"]))
    existing = Decimal(str(held["total"])) if held is not None else Decimal(0)
    if existing + Decimal(str(values["metres"])) > length:
        _guard(
            entity,
            "metres",
            f"takes remnant metres over the roll length {length}",
            length - existing,
        )


CREATE_VALIDATOR_FNS: dict[str, CreateValidator] = {
    "bom_line_unique": _unique_validator(
        "SELECT COUNT(*) AS n FROM bom_lines WHERE style_id = ?"
        " AND item_kind = ? AND item_code = ?",
        (("int", "style_id"), ("text", "item_kind"), ("text", "item_code")),
        "item_code",
        "already has a {item_kind} line on this style",
        "item_code",
    ),
    "bundle_matrix": _bundle_matrix,
    "bundle_plan_cap": _bundle_plan_cap,
    "chemical_substance_unique": _unique_validator(
        "SELECT COUNT(*) AS n FROM chemical_restrictions"
        " WHERE status = 'active' AND lower(substance) = lower(?)",
        (("text", "substance"),),
        "substance",
        "already has an active restriction",
        "substance",
    ),
    "cost_actual_order": _cost_actual_order,
    "defect_record_cap": _defect_record_cap,
    "finishing_process_cap": _finishing_process_cap,
    "freight_route": _freight_route,
    "invoice_buyer_match": _invoice_buyer_match,
    "invoice_cumulative_cap": _invoice_cumulative_cap,
    "lc_share_cap": _lc_share_cap,
    "line_operator_unique": _line_operator_unique,
    "operation_seq_unique": _unique_validator(
        "SELECT COUNT(*) AS n FROM operations WHERE style_id = ? AND seq = ?",
        (("int", "style_id"), ("int", "seq")),
        "seq",
        "already names an operation on this style",
        "seq",
    ),
    "po_line_unique": _unique_validator(
        "SELECT COUNT(*) AS n FROM po_lines WHERE po_id = ? AND colour = ? AND size = ?",
        (("int", "po_id"), ("text", "colour"), ("text", "size")),
        "size",
        "already has a {colour} line on this order",
        "size",
    ),
    "production_entry_bounds": _production_entry_bounds,
    "remnant_roll_cap": _remnant_roll_cap,
    "rework_bundle_cap": _rework_bundle_cap,
    "subcontract_cap": _subcontract_cap,
}

if set(CREATE_VALIDATOR_FNS) != set(CREATE_VALIDATORS):
    raise RuntimeError("create validator registry disagrees with the declared set")
