"""Generic record engine driven by entity specs.

One implementation serves create/list/show/update/transition for every
declared entity; domain modules add cross-entity rules on top instead of
copying CRUD shapes. References resolve by id or code and are checked
inside the write transaction so a concurrent delete cannot slip through.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import bad_transition, duplicate, fail, refuse
from stitchledger.record_coerce import coerce, coerce_field, get_record, present, resolve_ref
from stitchledger.render import Payload
from stitchledger.spec_types import Entity, role_can
from stitchledger.specs import entity as _entity
from stitchledger.store import Session, Value, now_iso, row_decimal, row_int, row_text

Row = dict[str, object]

__all__ = [
    "coerce",
    "coerce_field",
    "create_record",
    "decimal_of",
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
    if not internal:
        for name in entity.guarded_fields:
            if name in raw:
                fail(
                    "guarded_field",
                    f"{entity.name} {name} is set by its domain command, not create",
                    field=name,
                )
        status = entity.field(entity.status_field) if entity.status_field else None
        if status is not None and raw.get(entity.status_field, status.default) != status.default:
            fail(
                "guarded_field",
                f"{entity.name} starts as {status.default}; use transition or its domain command",
                field=entity.status_field,
            )
    with session.transaction():
        values = coerce(session, entity, raw)
        if entity.has_code:
            clash = session.fetchone(
                f"SELECT id FROM {entity.table} WHERE code = ?",  # noqa: S608
                (values["code"],),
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
    limit = v.require_range(limit, "limit", 1, 500)
    offset = v.require_range(offset, "offset", 0, 1_000_000)
    if status and entity.status_field:
        v.require_choice(status, "status", entity.statuses)
    pattern = f"%{v.escape_like(search)}%" if search else ""
    searchable = [name for name in ("code", "name", "colour", "item_code") if entity.field(name)]
    search_sql = "0"
    if searchable:
        search_sql = " OR ".join(f"{name} LIKE ? ESCAPE '\\'" for name in searchable)
    status_sql = f"(? = '' OR {entity.status_field} = ?)" if entity.status_field else "1"
    where = f"{status_sql} AND (? = '' OR ({search_sql}))"
    params: list[Value] = [status, status] if entity.status_field else []
    params += [search, *([pattern] * len(searchable))]
    total_row = session.fetchone(
        f"SELECT COUNT(*) AS n FROM {entity.table} WHERE {where}",  # noqa: S608
        params,
    )
    rows = session.fetchall(
        f"SELECT * FROM {entity.table} WHERE {where} ORDER BY id LIMIT ? OFFSET ?",  # noqa: S608
        [*params, limit, offset],
    )
    return {
        "entity": entity.name,
        "total": row_int(total_row, "n") if total_row else 0,
        "limit": limit,
        "offset": offset,
        "rows": [present(entity, row) for row in rows],
    }


def update_record(
    session: Session, entity: Entity, key: object, raw: dict[str, object], *, actor: str = ""
) -> Row:
    if not raw:
        fail("empty_update", "no fields to update")
    for name in entity.guarded_fields:
        if name in raw:
            fail(
                "guarded_field",
                f"{entity.name} {name} is set by its domain command, not update",
                field=name,
            )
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
        session.update(
            entity.table,
            row_int(current, "id"),
            values,
            action=f"{entity.name}.update",
            actor=actor,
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
        if to_status not in allowed:
            raise bad_transition(
                f"{entity.name} cannot move {current_status} -> {to_status}",
                **{"from": current_status, "to": to_status, "allowed": list(allowed)},
            )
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


def decimal_of(row: Row, field: str) -> Decimal:
    return row_decimal(row, field)
