"""Generic record engine driven by entity specs.

One implementation serves create/list/show/update/transition for every
declared entity; domain modules add cross-entity rules on top instead of
copying CRUD shapes. References resolve by id or code and are checked
inside the write transaction so a concurrent delete cannot slip through.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import NoReturn, cast

from stitchledger import validate as v
from stitchledger.errors import bad_transition, duplicate, fail, refuse
from stitchledger.record_coerce import coerce, coerce_field, get_record, present, resolve_ref
from stitchledger.render import Payload
from stitchledger.spec_types import UPDATE_VALIDATORS, Entity, role_can
from stitchledger.specs import entity as _entity
from stitchledger.store import Session, Value, now_iso, row_decimal, row_int, row_text

Row = dict[str, object]

__all__ = [ "coerce",
    "coerce_field",
    "create_record",
    "fetch_record",
    "get_record",
    "list_records",
    "present",
    "require_actor",
    "resolve_ref",
    "transition_record",
    "update_record",
]


def fetch_record(session: Session, entity_name: str, key: object) -> Row:
    """One record by entity name and id-or-code key.

    Domain rules name the entity they read; resolving the
    declaration here keeps that lookup in one home instead of
    repeating ``get_record(session, entity(name), key)`` per rule.
    """
    return get_record(session, _entity(entity_name), key)


# Date windows every entity states by field name: the end date may
# not precede the start date, on create and on update alike. A
# planned/done pair is absent on purpose -- finishing early is
# legitimate; an expiry before issue never is.
_DATE_WINDOWS = (
    ("order_date", "ship_date"), ("issued_date", "due_date"),
    ("issued_date", "expiry_date"), ("sent_date", "due_date"),
    ("sent_date", "decision_date"), ("cutoff_date", "etd"),
    ("etd", "eta"), ("opened_date", "closed_date"),
    ("scheduled_date", "completed_date"),
)


def _check_date_windows(entity: Entity, values: Mapping[str, object]) -> None:
    for start, end in _DATE_WINDOWS:
        first, last = values.get(start), values.get(end)
        if isinstance(first, str) and isinstance(last, str) and first and last and last < first:
            refuse("date_window",
                f"{entity.name} {end} {last} precedes {start} {first}",
                field=end,
            )


def create_record(session: Session, entity: Entity,
    raw: dict[str, object], *,
    actor: str = "",
    internal: bool = False,
) -> Row:
    """Create one record; ``internal`` is for domain commands that own
    guarded fields and the starting status (inspection plan, reservation)."""
    if not internal:
        for name in entity.guarded_fields:
            if name in raw:
                fail("guarded_field",
                    f"{entity.name} {name} is set by its domain command, not create",
                    field=name,
                )
        status = entity.field(entity.status_field) if entity.status_field else None
        if status is not None and raw.get(entity.status_field, status.default) != status.default:
            fail("guarded_field",
                f"{entity.name} starts as {status.default}; use transition or its domain command",
                field=entity.status_field,
            )
    with session.transaction():
        values = coerce(session, entity, raw)
        _check_date_windows(entity, values)
        if entity.has_code:
            clash = session.fetchone( f"SELECT id FROM {entity.table} WHERE code = ?",  # noqa: S608
                (values["code"],),
            )
            if clash is not None:
                raise duplicate(entity.name, values["code"])
        if entity.has_created_at:
            values["created_at"] = now_iso()
        row_id = session.insert(entity.table, values, action=f"{entity.name}.create", actor=actor)
        return get_record(session, entity, row_id)


def list_records(session: Session,
    entity: Entity, *,
    status: str = "",
    search: str = "",
    limit: int = 50,
    offset: int = 0) -> Payload:
    limit = v.require_range(limit, "limit", 1, 500)
    offset = v.require_range(offset, "offset", 0, 1_000_000)
    if status and not entity.status_field:
        fail("no_status", f"{entity.name} records have no status to filter by", field="status")
    if status:
        v.require_choice(status, "status", entity.statuses)
    pattern = f"%{v.escape_like(search)}%" if search else ""
    searchable = [name for name in ("code", "name", "colour", "item_code") if entity.field(name)]
    if search and not searchable:
        # A search over no searchable field silently answered zero
        # rows; refuse it the way a status-less status filter does.
        fail("no_search", f"{entity.name} records have no searchable field", field="search")
    search_sql = "0"
    if searchable:
        search_sql = " OR ".join(f"{name} LIKE ? ESCAPE '\\'" for name in searchable)
    status_sql = f"(? = '' OR {entity.status_field} = ?)" if entity.status_field else "1"
    where = f"{status_sql} AND (? = '' OR ({search_sql}))"
    params: list[Value] = [status, status] if entity.status_field else []
    params += [search, *([pattern] * len(searchable))]
    total_row = session.fetch_aggregate(
        f"SELECT COUNT(*) AS n FROM {entity.table} WHERE {where}",  # noqa: S608
        params,
    )
    rows = session.fetchall(
        f"SELECT * FROM {entity.table} WHERE {where} ORDER BY id LIMIT ? OFFSET ?",  # noqa: S608
        [*params, limit, offset],
    )
    return {"entity": entity.name,
        "total": row_int(total_row, "n"),
        "returned": len(rows),
        "limit": limit,
        "offset": offset,
        "rows": [present(entity, row, session) for row in rows],
    }


# --- Declared update validators -------------------------------------
# Generic update merges the proposed fields over the stored row and
# runs the entity's declared validators against that merged row,
# inside the write transaction. A validator refuses with the typed
# ``update_guard`` code naming the field and the floor it broke, so
# cross-entity invariants (paid money, shipped pieces, reserved
# metres) cannot be rewritten underneath the records that rely on
# them. Validators only read; the update itself stays one audited
# write through Session.update with an expect guard on every field
# being changed.

@dataclass(frozen=True)
class UpdateCheck:
    """One proposed update: stored row, merged row and changed fields.

    Validators receive this single value instead of five positional
    arguments, and the guard shapes they repeat (a floor the merged
    row may not cross, a reassignment locked by dependent records)
    live here once; each validator states only its own invariant.
    """

    session: Session
    entity: Entity
    current: Row
    merged: Row
    changed: frozenset[str]

    def guard(self, field_name: str, message: str, floor: object) -> NoReturn:
        refuse("update_guard",
            f"{self.entity.name} {field_name} {message}",
            entity=self.entity.name,
            field=field_name,
            floor=str(floor),
        )

    def floor(self, field_name: str, floor: int, label: str) -> None:
        if row_int(self.merged, field_name) < floor:
            self.guard(field_name, f"is below {label} {floor}", floor)

    def sql_floor(self, field_name: str, sql: str, label: str) -> int:
        """Floor from a dependent-row aggregate; returns the floor."""
        floor = self.session.scalar_int(sql, (row_int(self.current, "id"),))
        self.floor(field_name, floor, label)
        return floor

    def reassign(self, fields: tuple[str, ...], reason: str) -> None:
        moved = [name for name in fields if name in self.changed]
        if moved:
            self.guard(moved[0], f"cannot change once {reason}", reason)


Validator = Callable[[UpdateCheck], None]


def _exists(session: Session, sql: str, row_id: int) -> bool:
    return session.scalar_int(sql, (row_id,)) > 0


def _buyer_currency(check: UpdateCheck) -> None:
    if "currency" in check.changed and _exists(check.session,
        "SELECT COUNT(*) AS n FROM invoices WHERE buyer_id = ? AND status != 'void'",
        row_int(check.current, "id"), ):
        check.guard("currency", "cannot change with live invoices", "live invoices")


def _po_floor(check: UpdateCheck) -> None:
    po_id = row_int(check.current, "id")
    quantity = row_int(check.merged, "quantity")
    check.sql_floor("quantity",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM shipments"
        " WHERE po_id = ? AND status != 'cancelled'",
        "shipped pieces",
    )
    invoiced = check.session.scalar_int(
        "SELECT COALESCE(SUM(amount_cents), 0) AS n FROM invoices"
        " WHERE po_id = ? AND status != 'void'",
        (po_id,),
    )
    if quantity * row_int(check.merged, "unit_price_cents") < invoiced:
        field_name = "unit_price_cents" if "unit_price_cents" in check.changed else "quantity"
        check.guard(field_name, f"takes order value below invoiced {invoiced}", invoiced)
    if row_text(check.merged, "ship_date") < row_text(check.merged, "order_date"):
        check.guard("ship_date", "precedes the order date", check.merged["order_date"])


def _po_reassign(check: UpdateCheck) -> None:
    if not check.changed & {"buyer_id", "style_id"}:
        return
    po_id = row_int(check.current, "id")
    dependents = (
        "SELECT (SELECT COUNT(*) FROM invoices WHERE po_id = ?)"
        " + (SELECT COUNT(*) FROM shipments WHERE po_id = ?)"
        " + (SELECT COUNT(*) FROM production_entries WHERE po_id = ?)"
        " + (SELECT COUNT(*) FROM inspections WHERE po_id = ?)"
        " + (SELECT COUNT(*) FROM cut_plans WHERE po_id = ?) AS n"
    )
    row = check.session.fetch_aggregate(dependents, (po_id, po_id, po_id, po_id, po_id))
    if row_int(row, "n") > 0 or row_text(check.current, "status") in (
        "shipped", "closed", "cancelled"
    ):
        check.reassign(("buyer_id", "style_id"), "dependent records exist")


def _roll_floor(check: UpdateCheck) -> None:
    length = row_decimal(check.merged, "length_m")
    inspected = check.merged.get("inspected_m")
    if inspected is not None and length < Decimal(str(inspected)):
        check.guard("length_m", f"is below inspected metres {inspected}", inspected)
    reserved_row = check.session.fetch_aggregate(
        "SELECT dec_sum(metres) AS total FROM reservations"
        " WHERE roll_id = ? AND status IN ('held', 'issued')",
        (row_int(check.current, "id"),),
    )
    reserved = reserved_row["total"]
    if reserved is not None and length < Decimal(str(reserved)):
        check.guard("length_m", f"is below reserved metres {reserved}", reserved)


def _invoice_floor(check: UpdateCheck) -> None:
    paid = row_int(check.merged, "paid_cents")
    check.floor("amount_cents", paid, "paid cents")
    if paid > 0 or row_text(check.current, "status") in ("part_paid", "paid"):
        check.reassign(("buyer_id", "po_id"), "payment has been recorded")
    order = check.session.fetchone(
        "SELECT buyer_id FROM purchase_orders WHERE id = ?", (row_int(check.merged, "po_id"),)
    )
    if order is not None and row_int(order, "buyer_id") != row_int(check.merged, "buyer_id"):
        check.guard("buyer_id", "does not match the order buyer", order["buyer_id"])
    if row_text(check.merged, "due_date") < row_text(check.merged, "issued_date"):
        check.guard("due_date", "precedes the issued date", check.merged["issued_date"])


def _subcontract_floor(check: UpdateCheck) -> None:
    accounted = row_int(check.merged, "received_qty") + row_int(check.merged, "rejected_qty")
    check.floor("quantity", accounted, "received plus rejected")
    if row_text(check.current, "status") not in ("sent", "cancelled"):
        check.reassign(("po_id", "vendor"), "goods have moved")


def _cutplan_floor(check: UpdateCheck) -> None:
    bundled = check.sql_floor("planned_qty",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM bundles WHERE cut_plan_id = ?",
        "bundled pieces",
    )
    if bundled > 0:
        check.reassign(("po_id",), "bundles are cut against it")


def _bundle_quantity(check: UpdateCheck) -> None:
    # Only live rework constrains the bundle: a done or scrapped
    # order is history, and shrinking below its pieces is honest.
    check.sql_floor("quantity",
        "SELECT COALESCE(MAX(quantity), 0) AS n FROM rework_orders"
        " WHERE bundle_id = ? AND status IN ('open', 'in_progress')",
        "open rework pieces",
    )
    if row_text(check.current, "stage") != "cut":
        check.reassign(("cut_plan_id",), "the bundle has left cutting")


def _line_roster(check: UpdateCheck) -> None:
    check.sql_floor("operators",
        "SELECT COUNT(*) AS n FROM line_operators WHERE line_id = ? AND status = 'active'",
        "active roster",
    )


def _inspection_floor(check: UpdateCheck) -> None:
    check.floor("lot_size", row_int(check.merged, "sample_size"), "sample size")
    if row_text(check.current, "result") != "pending":
        check.reassign(("po_id", "kind"), "a result is recorded")


def _carton_reassign(check: UpdateCheck) -> None:
    linked = _exists(
        check.session, "SELECT COUNT(*) AS n FROM shipment_cartons WHERE carton_id = ?",
        row_int(check.current, "id"),
    )
    if linked or row_text(check.current, "status") == "shipped":
        check.reassign(("po_id", "quantity"), "the carton is shipped")


def _shipment_floor(check: UpdateCheck) -> None:
    cartoned = check.sql_floor("quantity",
        "SELECT COALESCE(SUM(c.quantity), 0) AS n FROM shipment_cartons sc"
        " JOIN cartons c ON c.id = sc.carton_id WHERE sc.shipment_id = ?",
        "cartoned pieces",
    )
    if cartoned > 0 or row_text(check.current, "status") in ("in_transit", "delivered"):
        check.reassign(("po_id",), "cartons are loaded against it")


def _lc_terms(check: UpdateCheck) -> None:
    if row_text(check.current, "status") in ("claimed", "paid"):
        check.reassign(("po_id", "pct_bp"), "the milestone is claimed")
    others = check.session.scalar_int(
        "SELECT COALESCE(SUM(pct_bp), 0) AS n FROM lc_milestones WHERE po_id = ? AND id != ?",
        (row_int(check.merged, "po_id"), row_int(check.current, "id")),
    )
    if others + row_int(check.merged, "pct_bp") > 10000:
        check.guard("pct_bp", "takes LC shares over 100 percent", 10000 - others)


def _penalty_reassign(check: UpdateCheck) -> None:
    if row_text(check.current, "status") in ("invoiced", "settled", "waived"):
        check.reassign(("po_id", "week_no"), "the accrual is decided")


def _debit_reassign(check: UpdateCheck) -> None:
    if row_int(check.merged, "paid_cents") > 0 or row_text(check.current, "status") == "settled":
        check.reassign(("po_id",), "payment has been recorded")


def _sample_reassign(check: UpdateCheck) -> None:
    if row_text(check.current, "status") in ("approved", "rejected") or check.current.get(
        "decision_date"
    ):
        check.reassign(("style_id", "po_id"), "a decision is recorded")
    if row_text(check.merged, "due_date") < row_text(check.merged, "sent_date"):
        check.guard("due_date", "precedes the sent date", check.merged["sent_date"])


def _other_active_admins(session: Session, actor_id: int) -> int:
    return session.scalar_int( "SELECT COUNT(*) AS n FROM actors WHERE role = 'admin'"
        " AND status = 'active' AND id != ?",
        (actor_id,),
    )


def _last_admin(check: UpdateCheck) -> None:
    """Demoting the last active admin would lock out administration."""
    if ( "role" in check.changed
        and row_text(check.current, "role") == "admin"
        and row_text(check.current, "status") == "active"
        and _other_active_admins(check.session, row_int(check.current, "id")) == 0 ):
        refuse("last_admin", "the last active admin cannot be demoted",
            actor=check.current["code"])


UPDATE_VALIDATOR_FNS: dict[str, Validator] = {
    "buyer_currency": _buyer_currency,
    "bundle_quantity": _bundle_quantity,
    "carton_reassign": _carton_reassign,
    "cutplan_floor": _cutplan_floor,
    "debit_reassign": _debit_reassign,
    "inspection_floor": _inspection_floor,
    "invoice_floor": _invoice_floor,
    "last_admin": _last_admin,
    "lc_terms": _lc_terms,
    "line_roster": _line_roster,
    "penalty_reassign": _penalty_reassign,
    "po_floor": _po_floor,
    "po_reassign": _po_reassign,
    "roll_floor": _roll_floor,
    "sample_reassign": _sample_reassign,
    "shipment_floor": _shipment_floor,
    "subcontract_floor": _subcontract_floor,
}
if set(UPDATE_VALIDATOR_FNS) != set(UPDATE_VALIDATORS):
    raise RuntimeError("update validator registry disagrees with the declared set")



def update_record(
    session: Session, entity: Entity, key: object, raw: dict[str, object], *, actor: str = ""
) -> Row:
    if not raw:
        fail("empty_update", "no fields to update")
    for name in entity.guarded_fields:
        if name in raw:
            fail("guarded_field", f"{entity.name} {name} is set by its domain command, not update",
                field=name,
            )
    for forbidden in ("code", entity.status_field):
        if forbidden and forbidden in raw:
            fail("immutable_field",
                f"{forbidden} cannot change through update"
                + ("; use transition" if forbidden == entity.status_field else ""),
                field=forbidden,
            )
    with session.transaction():
        current = get_record(session, entity, key)
        values = coerce(session, entity, raw, partial=True)
        merged = {**current, **values}
        _check_date_windows(entity, merged)
        changed = frozenset(
            name for name in values if str(values[name]) != str(current.get(name))
        )
        check = UpdateCheck(session, entity, current, merged, changed)
        for validator_name in entity.update_validators:
            UPDATE_VALIDATOR_FNS[validator_name](check)
        session.update(entity.table, row_int(current, "id"),
            values,
            action=f"{entity.name}.update", actor=actor,
            expect={name: cast(Value, current.get(name)) for name in values},
        )
        return get_record(session, entity, row_int(current, "id"))


def transition_record(session: Session, entity: Entity,
    key: object,
    to_status: str, *,
    actor: str = "",
    internal: bool = False,
) -> Row:
    """Move a record along its declared transitions; ``internal`` is for
    the domain command that owns a guarded target and has already run
    its checks (loading, approval, payment)."""
    if not entity.status_field or not entity.transitions:
        fail("no_transitions", f"{entity.name} has no status transitions")
    v.require_choice(to_status, "to", entity.statuses)
    if to_status in entity.guarded_transitions and not internal:
        refuse("guarded_transition",
            f"{entity.name} reaches {to_status} through its domain command, not transition",
            to=to_status,
        )
    with session.transaction():
        current = get_record(session, entity, key)
        current_status = row_text(current, entity.status_field)
        allowed = entity.transitions.get(current_status, ())
        if ( entity.name == "actor"
            and to_status == "suspended"
            and row_text(current, "role") == "admin"
            and _other_active_admins(session, row_int(current, "id")) == 0 ):
            refuse("last_admin",
                "the last active admin cannot be suspended",
                actor=current["code"],
            )
        if to_status not in allowed:
            raise bad_transition(f"{entity.name} cannot move {current_status} -> {to_status}",
                **{"from": current_status, "to": to_status, "allowed": list(allowed)},
            )
        session.update(entity.table, row_int(current, "id"),
            {entity.status_field: to_status},
            action=f"{entity.name}.transition", actor=actor,
            expect={entity.status_field: current_status},
        )
        return get_record(session, entity, row_int(current, "id"))


def require_actor(session: Session, actor: str, permission: str) -> Row:
    """Resolve the acting user and check one permission.

    The actor is attribution for the audit trail, not authentication; the
    role check still keeps viewer/storekeeper accounts from mutating areas
    outside their remit. See SECURITY.md for the trust model.
    """
    code = v.require_code(actor, "actor")
    require_actor_row = session.fetchone("SELECT * FROM actors WHERE code = ?", (code,))
    if require_actor_row is None:
        refuse("actor_unknown", f"actor {code!r} is not registered", actor=code)
    if require_actor_row["status"] != "active":
        refuse("actor_suspended", f"actor {code!r} is suspended", actor=code)
    if not role_can(row_text(require_actor_row, "role"), permission):
        refuse("permission_denied",
            f"actor {code!r} with role {require_actor_row['role']} lacks permission {permission!r}",
            actor=code,
            permission=permission,
        )
    return require_actor_row

