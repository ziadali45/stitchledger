"""Order amendments: buyer changes proposed, approved, then applied.

A purchase order is a contract; quantity, price and ship date never
change by editing the row. An amendment records the proposed value,
an approver decides, and applying re-checks the factory floor:
quantity cannot drop below pieces already produced or packed, price
cannot move once an invoice has billed it, and a ship date cannot
move into the past.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record, transition_record, update_record
from stitchledger.specs import entity
from stitchledger.store import Row, Session, require_row, row_int

_KIND_FIELD = {"quantity": "new_quantity", "price": "new_price_cents", "ship_date": "new_ship_date"}
_KIND_CURRENT = {"quantity": "quantity", "price": "unit_price_cents", "ship_date": "ship_date"}
_OPEN = ("confirmed", "in_production")


def _open_order(session: Session, po_id: object) -> Row:
    order = get_record(session, entity("purchase-order"), po_id)
    if order["status"] not in _OPEN:
        raise refused(
            "order_not_open",
            f"order {order['code']} is {order['status']}; amendments need an open order",
            po_code=order["code"],
            status=order["status"],
        )
    return order


def propose_amendment(session: Session, raw: dict[str, object], *, actor: str) -> dict[str, object]:
    """Propose one buyer change against an open purchase order.

    Exactly the field matching the amendment kind may be set, and the
    proposed value must differ from the order as it stands, so the
    amendment list never fills with no-ops.
    """
    kind = str(raw.get("kind") or "")
    field = _KIND_FIELD.get(kind)
    if field is None:
        raise refused("amendment_kind", f"unknown amendment kind {kind!r}", kind=kind)
    supplied = [name for name in _KIND_FIELD.values() if raw.get(name) is not None]
    if supplied != [field]:
        raise refused(
            "amendment_field_mismatch",
            f"a {kind} amendment sets exactly {field}",
            kind=kind,
            supplied=supplied,
        )
    with session.transaction():
        order = _open_order(session, raw.get("po_id"))
        current = order[_KIND_CURRENT[kind]]
        if kind == "price":
            proposed: object = v.money_range(raw[field], field)
        elif kind == "quantity":
            proposed = v.positive_int(raw[field], field)
        else:
            proposed = v.parse_date(raw[field], field).isoformat()
        if str(proposed) == str(current):
            raise refused(
                "amendment_no_change",
                f"{kind} is already {current} on {order['code']}",
                po_code=order["code"],
                current=current,
            )
        created = create_record(session, entity("order-amendment"), raw, actor=actor)
    return {
        **created,
        "po_code": order["code"],
        "current_value": current,
        "proposed_value": proposed,
        "verdict": "proposed",
    }


def approve_amendment(session: Session, amendment_id: int, *, actor: str) -> dict[str, object]:
    """Approve a proposed amendment (approver only)."""
    amendment = get_record(session, entity("order-amendment"), amendment_id)
    if amendment["status"] != "proposed":
        raise refused(
            "amendment_not_proposed",
            f"amendment {amendment['code']} is {amendment['status']}, not proposed",
            status=amendment["status"],
        )
    moved = transition_record(
        session, entity("order-amendment"), amendment_id, "approved", actor=actor, internal=True
    )
    return {**moved, "verdict": "approved"}


def _produced_floor(session: Session, po_id: int) -> int:
    row = session.fetchone(
        "SELECT (SELECT COALESCE(SUM(produced), 0) FROM production_entries"
        " WHERE po_id = ?) AS produced,"
        " (SELECT COALESCE(SUM(quantity), 0) FROM cartons"
        " WHERE po_id = ? AND status != 'held') AS packed",
        (po_id, po_id),
    )
    row = require_row(row, "aggregate")
    return max(row_int(row, "produced"), row_int(row, "packed"))


def apply_amendment(
    session: Session, amendment_id: int, *, as_of: str, actor: str
) -> dict[str, object]:
    """Apply an approved amendment to its purchase order atomically.

    The floor checks run inside the write transaction against the
    order as it stands now, not as it stood when proposed: production
    may have moved since approval.
    """
    as_of_date = v.parse_date(as_of, "as_of")
    with session.transaction():
        amendment = get_record(session, entity("order-amendment"), amendment_id)
        if amendment["status"] != "approved":
            raise refused(
                "amendment_not_approved",
                f"amendment {amendment['code']} is {amendment['status']}, not approved",
                status=amendment["status"],
            )
        order = _open_order(session, amendment["po_id"])
        kind = str(amendment["kind"])
        field = _KIND_FIELD[kind]
        proposed = amendment[field]
        if proposed is None:
            raise refused(
                "amendment_field_mismatch", f"a {kind} amendment sets exactly {field}", kind=kind
            )
        current = order[_KIND_CURRENT[kind]]
        if kind == "quantity":
            floor = _produced_floor(session, row_int(order, "id"))
            if int(str(proposed)) < floor:
                raise refused(
                    "quantity_below_produced",
                    f"cannot amend {order['code']} to {proposed}: {floor} pieces"
                    " already produced or packed",
                    floor=floor,
                    proposed=proposed,
                )
        elif kind == "price":
            billed = session.fetchone(
                "SELECT COUNT(*) AS invoices FROM invoices WHERE po_id = ? AND status != 'void'",
                (row_int(order, "id"),),
            )
            billed = require_row(billed, "aggregate")
            if row_int(billed, "invoices"):
                raise refused(
                    "price_locked_by_invoice",
                    f"{order['code']} already has invoices; price is billed",
                    invoices=row_int(billed, "invoices"),
                )
        else:
            if v.parse_date(proposed, "new_ship_date") < as_of_date:
                raise refused(
                    "ship_date_in_past",
                    f"new ship date {proposed} is before {as_of_date.isoformat()}",
                    new_ship_date=proposed,
                )
        updated = update_record(
            session,
            entity("purchase-order"),
            order["id"],
            {_KIND_CURRENT[kind]: proposed},
            actor=actor,
        )
        moved = transition_record(
            session, entity("order-amendment"), amendment_id, "applied", actor=actor, internal=True
        )
    value_before = row_int(order, "quantity") * row_int(order, "unit_price_cents")
    value_after = row_int(updated, "quantity") * row_int(updated, "unit_price_cents")
    return {
        **moved,
        "po_code": order["code"],
        "previous_value": current,
        "applied_value": proposed,
        "order_value_before_cents": value_before,
        "order_value_after_cents": value_after,
        "value_delta_cents": value_after - value_before,
        "verdict": "applied",
    }


def amendment_impact(session: Session, po_id: int) -> dict[str, object]:
    """Open amendments on an order with value or schedule impact.

    Impact is measured against the order as it stands, so a stack of
    proposals shows what approving each one would do today.
    """
    order = get_record(session, entity("purchase-order"), po_id)
    rows = session.fetchall(
        "SELECT code, kind, new_quantity, new_price_cents, new_ship_date, status"
        " FROM order_amendments WHERE po_id = ?"
        " AND status IN ('proposed','approved') ORDER BY id",
        (po_id,),
    )
    quantity = row_int(order, "quantity")
    price = row_int(order, "unit_price_cents")
    ship = date.fromisoformat(str(order["ship_date"]))
    impact: list[dict[str, object]] = []
    total_delta = 0
    for row in rows:
        kind = str(row["kind"])
        if kind == "quantity":
            delta = (row_int(row, "new_quantity") - quantity) * price
            detail: dict[str, object] = {"value_delta_cents": delta}
        elif kind == "price":
            delta = (row_int(row, "new_price_cents") - price) * quantity
            detail = {"value_delta_cents": delta}
        else:
            delta = 0
            moved = date.fromisoformat(str(row["new_ship_date"]))
            detail = {"ship_shift_days": (moved - ship).days}
        total_delta += delta
        impact.append({"code": row["code"], "kind": kind, "status": row["status"], **detail})
    return {
        "po_code": order["code"],
        "quantity": quantity,
        "unit_price_cents": price,
        "ship_date": order["ship_date"],
        "order_value_cents": quantity * price,
        "open_amendments": impact,
        "total_value_delta_cents": total_delta,
        "verdict": "amendments_open" if impact else "no_open_amendments",
    }
