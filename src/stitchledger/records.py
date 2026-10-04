"""Generic record engine driven by entity specs.

One implementation serves create/list/show/update/transition for every
declared entity; domain modules add cross-entity rules on top instead of
copying CRUD shapes. References resolve by id or code and are checked
inside the write transaction so a concurrent delete cannot slip through.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import cast

from stitchledger import validate as v
from stitchledger.errors import bad_transition, duplicate, fail, refuse
from stitchledger.record_checks import (
    UPDATE_VALIDATOR_FNS,
    UpdateCheck,
    check_transition_guard,
    other_active_admins,
)
from stitchledger.record_coerce import (
    coerce,
    coerce_field,
    get_record,
    present,
    present_many,
    resolve_ref,
)
from stitchledger.record_create_checks import CREATE_VALIDATOR_FNS
from stitchledger.render import Payload
from stitchledger.spec_types import Entity, role_can
from stitchledger.specs import entity as _entity
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, Value, now_iso, row_int, row_text
from stitchledger.store_ident import check_table

Row = dict[str, object]

__all__ = [
    "coerce",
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
    ("order_date", "ship_date"),
    ("issued_date", "due_date"),
    ("issued_date", "expiry_date"),
    ("sent_date", "due_date"),
    ("sent_date", "decision_date"),
    ("cutoff_date", "etd"),
    ("etd", "eta"),
    ("opened_date", "closed_date"),
    ("scheduled_date", "completed_date"),
)


def _check_date_windows(entity: Entity, values: Mapping[str, object]) -> None:
    for start, end in _DATE_WINDOWS:
        first, last = values.get(start), values.get(end)
        if isinstance(first, str) and isinstance(last, str) and first and last and last < first:
            refuse("date_window", f"{entity.name} {end} {last} precedes {start} {first}", field=end)


def _refuse_guarded(entity: Entity, raw: dict[str, object], verb: str) -> None:
    """Guarded fields are set by their domain command, never generic CRUD."""
    for name in entity.guarded_fields:
        if name in raw:
            fail(
                "guarded_field",
                f"{entity.name} {name} is set by its domain command, not {verb}",
                field=name,
            )


def create_record(
    session: Session,
    entity: Entity,
    raw: dict[str, object],
    *,
    actor: str = "",
    internal: bool = False,
) -> Row:
    """Create one record; ``internal`` is for domain commands that own
    guarded fields and the starting status (inspection plan, reservation)."""
    check_table(entity.table)
    if not internal:
        _refuse_guarded(entity, raw, "create")
        status = entity.field(entity.status_field) if entity.status_field else None
        if status is not None and raw.get(entity.status_field, status.default) != status.default:
            fail(
                "guarded_field",
                f"{entity.name} starts as {status.default}; use transition or its domain command",
                field=entity.status_field,
            )
    with session.transaction():
        values = coerce(session, entity, raw)
        _check_date_windows(entity, values)
        for validator_name in entity.create_validators:
            CREATE_VALIDATOR_FNS[validator_name](session, entity, values)
        if entity.has_code:
            clash = session.fetchone(
                declared_sql("SELECT id FROM ", entity.table, " WHERE code = ?"), (values["code"],)
            )
            if clash is not None:
                raise duplicate(entity.name, values["code"])
        if entity.has_created_at:
            values["created_at"] = now_iso()
        row_id = session.insert(entity.table, values, action=f"{entity.name}.create", actor=actor)
        return get_record(session, entity, row_id)


def list_records(
    session: Session,
    entity: Entity,
    *,
    status: str = "",
    search: str = "",
    limit: int = 50,
    offset: int = 0,
) -> Payload:
    check_table(entity.table)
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
        declared_sql("SELECT COUNT(*) AS n FROM ", entity.table, " WHERE ", where), params
    )
    rows = session.fetchall(
        declared_sql(
            "SELECT * FROM ", entity.table, " WHERE ", where, " ORDER BY id LIMIT ? OFFSET ?"
        ),
        [*params, limit, offset],
    )
    return {
        "entity": entity.name,
        "total": row_int(total_row, "n"),
        "returned": len(rows),
        "limit": limit,
        "offset": offset,
        "rows": present_many(entity, rows, session),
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


def update_record(
    session: Session, entity: Entity, key: object, raw: dict[str, object], *, actor: str = ""
) -> Row:
    if not raw:
        fail("empty_update", "no fields to update")
    _refuse_guarded(entity, raw, "update")
    for forbidden in ("code", entity.status_field):
        if forbidden and forbidden in raw:
            fail(
                "immutable_field",
                f"{forbidden} cannot change through update"
                + ("; use transition" if forbidden == entity.status_field else ""),
                field=forbidden,
            )
    with session.transaction():
        current = get_record(session, entity, key)
        values = coerce(session, entity, raw, partial=True)
        merged = {**current, **values}
        _check_date_windows(entity, merged)
        changed = frozenset(name for name in values if str(values[name]) != str(current.get(name)))
        check = UpdateCheck(session, entity, current, merged, changed)
        for validator_name in entity.update_validators:
            UPDATE_VALIDATOR_FNS[validator_name](check)
        session.update(
            entity.table,
            row_int(current, "id"),
            values,
            action=f"{entity.name}.update",
            actor=actor,
            expect={name: cast(Value, current.get(name)) for name in values},
        )
        return get_record(session, entity, row_int(current, "id"))


def transition_record(
    session: Session,
    entity: Entity,
    key: object,
    to_status: str,
    *,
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
        refuse(
            "guarded_transition",
            f"{entity.name} reaches {to_status} through its domain command, not transition",
            to=to_status,
        )
    with session.transaction():
        current = get_record(session, entity, key)
        current_status = row_text(current, entity.status_field)
        allowed = entity.transitions.get(current_status, ())
        if (
            entity.name == "actor"
            and to_status == "suspended"
            and row_text(current, "role") == "admin"
            and other_active_admins(session, row_int(current, "id")) == 0
        ):
            refuse("last_admin", "the last active admin cannot be suspended", actor=current["code"])
        if to_status not in allowed:
            raise bad_transition(
                f"{entity.name} cannot move {current_status} -> {to_status}",
                **{"from": current_status, "to": to_status, "allowed": list(allowed)},
            )
        # The graph allows the move; dependent records may still
        # forbid it (open CAPA, open orders, an assigned roster).
        # The probe runs in this transaction, so the count and the
        # write it guards cannot be split by a concurrent change.
        check_transition_guard(session, entity, current, to_status)
        session.update(
            entity.table,
            row_int(current, "id"),
            {entity.status_field: to_status},
            action=f"{entity.name}.transition",
            actor=actor,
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
        refuse(
            "permission_denied",
            f"actor {code!r} with role {require_actor_row['role']} lacks permission {permission!r}",
            actor=code,
            permission=permission,
        )
    return require_actor_row
