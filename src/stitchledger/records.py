"""Generic record engine driven by entity specs.

One implementation serves create/list/show/update/transition for every
declared entity; domain modules add cross-entity rules on top instead of
copying CRUD shapes. References resolve by id or code and are checked
inside the write transaction so a concurrent delete cannot slip through.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import duplicate, not_found, refused, unusable
from stitchledger.render import Payload
from stitchledger.spec_types import Entity, Field, role_can
from stitchledger.specs import BY_TABLE
from stitchledger.store import Session, Value, check_table, now_iso, row_decimal, row_int, row_text

Row = dict[str, object]


def coerce_field(session: Session, spec_field: Field, value: object) -> Value:
    kind = spec_field.kind
    name = spec_field.name
    if value is None or value == "":
        if spec_field.default not in (None, ""):
            value = spec_field.default
        elif not spec_field.required:
            return None if kind == "ref" else ""
        else:
            raise unusable("blank_field", f"{name} is required", field=name)
    if kind == "code":
        return v.require_code(value, name)
    if kind == "text":
        return v.require_text(value, name, max_len=500)
    if kind == "email":
        return v.require_email(value, name) if value else ""
    if kind == "int":
        return v.require_range(v.parse_int(value, name), name, -10_000_000, 10_000_000)
    if kind == "pos_int":
        return v.positive_int(value, name)
    if kind == "nonneg_int":
        return v.nonnegative_int(value, name)
    if kind == "bp":
        return v.bp_range(value, name)
    if kind == "cents":
        # CLI input is a dollar string ("12.34"); bundle rows carry the
        # stored integer cents. Both must land on the same exact value.
        if isinstance(value, int) and not isinstance(value, bool):
            return v.require_range(value, name, 0, 100_000_000_00)
        return v.money_range(value, name, allow_zero=True)
    if kind == "decimal":
        return str(v.decimal_range(value, name, spec_field.low, spec_field.high, allow_zero=True))
    if kind == "date":
        return v.parse_date(value, name).isoformat()
    if kind == "choice":
        return v.require_choice(value, name, spec_field.choices)
    if kind == "ref":
        return resolve_ref(session, spec_field.ref, value, name)
    raise unusable("bad_field_kind", f"unknown field kind {kind!r}", field=name)


def resolve_ref(session: Session, table: str, value: object, field: str) -> int:
    """Resolve a reference given as numeric id or business code."""
    check_table(table)  # identifier allowlist; values below are bound
    entity = BY_TABLE.get(table)
    if isinstance(value, int) and not isinstance(value, bool):
        row = session.fetchone(f"SELECT id FROM {table} WHERE id = ?", (value,))  # noqa: S608
    elif isinstance(value, str) and value.strip().isdigit():
        row = session.fetchone(
            f"SELECT id FROM {table} WHERE id = ?",  # noqa: S608
            (int(value.strip()),),
        )
    elif entity is not None and entity.has_code:
        row = session.fetchone(
            f"SELECT id FROM {table} WHERE code = ?",  # noqa: S608
            (v.require_code(value, field),),
        )
    else:
        raise unusable("bad_reference", f"{field} must be a numeric id", field=field)
    if row is None:
        raise refused(
            "missing_reference", f"{field} {value!r} does not exist in {table}", field=field
        )
    return row_int(row, "id")


def coerce(
    session: Session, entity: Entity, raw: dict[str, object], *, partial: bool = False
) -> dict[str, Value]:
    unknown = sorted(set(raw) - set(entity.field_names))
    if unknown:
        raise unusable(
            "unknown_field",
            f"{entity.name} has no field(s): {', '.join(unknown)}",
            entity=entity.name,
        )
    values: dict[str, Value] = {}
    for spec_field in entity.declared_fields:
        if spec_field.name not in raw:
            if partial:
                continue
            if spec_field.default is None and spec_field.required:
                raise unusable(
                    "blank_field", f"{spec_field.name} is required", field=spec_field.name
                )
            if spec_field.default is None:
                continue
            raw = {**raw, spec_field.name: spec_field.default}
        values[spec_field.name] = coerce_field(session, spec_field, raw[spec_field.name])
    return values


def present(entity: Entity, row: Row) -> Row:
    """Add human money companions without hiding the stored cents value."""
    out = dict(row)
    for spec_field in entity.declared_fields:
        if spec_field.kind == "cents" and isinstance(out.get(spec_field.name), int):
            out[f"{spec_field.name.removesuffix('_cents')}_usd"] = v.format_money(
                row_int(out, spec_field.name)
            )
    return out


def get_record(session: Session, entity: Entity, key: object) -> Row:
    if isinstance(key, int) or (isinstance(key, str) and key.strip().isdigit()):
        row = session.fetchone(
            f"SELECT * FROM {entity.table} WHERE id = ?",  # noqa: S608
            (int(key),),
        )
    elif entity.has_code:
        row = session.fetchone(
            f"SELECT * FROM {entity.table} WHERE code = ?",  # noqa: S608
            (v.require_code(key, "key"),),
        )
    else:
        raise unusable("bad_key", f"{entity.name} is addressed by numeric id")
    if row is None:
        raise not_found(entity.name, key)
    return present(entity, row)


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
                raise unusable(
                    "guarded_field",
                    f"{entity.name} {name} is set by its domain command, not create",
                    field=name,
                )
        status = entity.field(entity.status_field) if entity.status_field else None
        if status is not None and raw.get(entity.status_field, status.default) != status.default:
            raise unusable(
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
    params: list[Value] = []
    status_sql = "1"
    if entity.status_field:
        status_sql = f"(? = '' OR {entity.status_field} = ?)"
        params.extend([status, status])
    where = f"{status_sql} AND (? = '' OR ({search_sql}))"
    params.append(search)
    params.extend([pattern] * len(searchable))
    total_row = session.fetchone(
        f"SELECT COUNT(*) AS n FROM {entity.table} WHERE {where}",  # noqa: S608
        params,
    )
    list_records_rows = session.fetchall(
        f"SELECT * FROM {entity.table} WHERE {where} ORDER BY id LIMIT ? OFFSET ?",  # noqa: S608
        [*params, limit, offset],
    )
    return {
        "entity": entity.name,
        "total": row_int(total_row, "n") if total_row else 0,
        "limit": limit,
        "offset": offset,
        "rows": [present(entity, row) for row in list_records_rows],
    }


def update_record(
    session: Session, entity: Entity, key: object, raw: dict[str, object], *, actor: str = ""
) -> Row:
    if not raw:
        raise unusable("empty_update", "no fields to update")
    for name in entity.guarded_fields:
        if name in raw:
            raise unusable(
                "guarded_field",
                f"{entity.name} {name} is set by its domain command, not update",
                field=name,
            )
    for forbidden in ("code", entity.status_field):
        if forbidden and forbidden in raw:
            raise unusable(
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
        raise unusable("no_transitions", f"{entity.name} has no status transitions")
    v.require_choice(to_status, "to", entity.statuses)
    if to_status in entity.guarded_transitions and not internal:
        raise refused(
            "guarded_transition",
            f"{entity.name} reaches {to_status} through its domain command, not transition",
            to=to_status,
        )
    with session.transaction():
        current = get_record(session, entity, key)
        current_status = row_text(current, entity.status_field)
        allowed = entity.transitions.get(current_status, ())
        if to_status not in allowed:
            raise refused(
                "bad_transition",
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
    row = session.fetchone("SELECT * FROM actors WHERE code = ?", (code,))
    if row is None:
        raise refused("actor_unknown", f"actor {code!r} is not registered", actor=code)
    if row["status"] != "active":
        raise refused("actor_suspended", f"actor {code!r} is suspended", actor=code)
    if not role_can(row_text(row, "role"), permission):
        raise refused(
            "permission_denied",
            f"actor {code!r} with role {row['role']} lacks permission {permission!r}",
            actor=code,
            permission=permission,
        )
    return row


def decimal_of(row: Row, field: str) -> Decimal:
    return row_decimal(row, field)
