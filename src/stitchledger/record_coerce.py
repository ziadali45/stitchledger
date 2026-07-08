"""Field coercion and reference resolution for the record engine.

Declared entity specs drive how raw CLI values become stored values:
references resolve by id or code, decimals and dates validate exactly,
and guarded fields refuse generic writes. ``records`` builds the
create/list/update/transition operations on these primitives.
"""

from __future__ import annotations

from stitchledger import validate as v
from stitchledger.errors import fail, not_found, refuse
from stitchledger.spec_types import Entity, Field
from stitchledger.specs import BY_TABLE
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, Value, check_table, row_int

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
            fail("blank_field", f"{name} is required", field=name)
    if kind == "code":
        return v.require_code(value, name)
    if kind == "text":
        return v.require_text(value, name, max_len=500)
    if kind == "email":
        return v.require_email(value, name) if value else ""
    if kind == "int":
        return v.require_range(
            v.parse_int(value, name), name, int(spec_field.low), int(spec_field.high)
        )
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
            low = 0 if spec_field.zero_ok else 1
            return v.require_range(value, name, low, 100_000_000_00)
        return v.money_range(value, name, allow_zero=spec_field.zero_ok)
    if kind == "decimal":
        # Plain notation always: str(Decimal) switches to exponent
        # below 1e-6, and stored text must read back through the
        # plain-notation parser that accepted it.
        return format(v.decimal_range(
            value, name, spec_field.low, spec_field.high, allow_zero=spec_field.zero_ok
        ), "f")
    if kind == "date":
        return v.parse_date(value, name).isoformat()
    if kind == "choice":
        return v.require_choice(value, name, spec_field.choices)
    if kind == "ref":
        return resolve_ref(session, spec_field.ref, value, name)
    fail("bad_field_kind", f"unknown field kind {kind!r}", field=name)


def resolve_ref(session: Session, table: str, value: object, field: str) -> int:
    """Resolve a reference given as numeric id or business code."""
    check_table(table)  # identifier allowlist; values below are bound
    if isinstance(value, bool):
        fail("bad_reference", f"{field} must be a numeric id or code, not a boolean", field=field)
    entity = BY_TABLE.get(table)
    column: str
    bound: int | str
    if isinstance(value, int) or (isinstance(value, str) and value.strip().isdigit()):
        column, bound = "id", int(value)
    elif entity is not None and entity.has_code:
        column, bound = "code", v.require_code(value, field)
    else:
        fail("bad_reference", f"{field} must be a numeric id", field=field)
    row = session.fetchone(
        declared_sql("SELECT id FROM ", table, " WHERE ", column, " = ?"), (bound,)
    )
    if row is None:
        refuse("missing_reference", f"{field} {value!r} does not exist in {table}", field=field)
    return row_int(row, "id")


def coerce(
    session: Session, entity: Entity, raw: dict[str, object], *, partial: bool = False
) -> dict[str, Value]:
    unknown = sorted(set(raw) - set(entity.field_names))
    if unknown:
        fail("unknown_field",
            f"{entity.name} has no field(s): {', '.join(unknown)}",
            entity=entity.name,
        )
    values: dict[str, Value] = {}
    for spec_field in entity.declared_fields:
        if spec_field.name not in raw:
            if partial:
                continue
            if spec_field.default is None and spec_field.required:
                fail("blank_field", f"{spec_field.name} is required", field=spec_field.name)
            if spec_field.default is None:
                continue
            raw = {**raw, spec_field.name: spec_field.default}
        values[spec_field.name] = coerce_field(session, spec_field, raw[spec_field.name])
    return values


def _buyer_currency(session: Session, row: Row) -> str:
    """The currency a buyer-linked row's cents are denominated in."""
    if isinstance(row.get("buyer_id"), int):
        found = session.fetchone(
            "SELECT currency FROM buyers WHERE id = ?", (row_int(row, "buyer_id"),)
        )
    elif isinstance(row.get("po_id"), int):
        found = session.fetchone(
            "SELECT b.currency AS currency FROM purchase_orders po"
            " JOIN buyers b ON b.id = po.buyer_id WHERE po.id = ?",
            (row_int(row, "po_id"),),
        )
    else:
        return ""
    return str(found["currency"]) if found is not None else ""


def present(entity: Entity, row: Row, session: Session | None = None) -> Row:
    """Add human money companions without hiding the stored cents value.

    Factory money is USD and says so (``*_usd``). Buyer-linked cents
    are the buyer's currency: the row carries ``currency`` and each
    companion is ``*_amount`` in that currency, never ``*_usd`` --
    an EUR invoice labelled USD misstates the receivable.
    """
    out = dict(row)
    cents_fields = [
        item for item in entity.declared_fields
        if item.kind == "cents" and isinstance(out.get(item.name), int)
    ]
    if entity.buyer_money and cents_fields and session is not None:
        currency = _buyer_currency(session, out)
        if currency:
            out["currency"] = currency
    suffix = "amount" if entity.buyer_money else "usd"
    for spec_field in cents_fields:
        out[f"{spec_field.name.removesuffix('_cents')}_{suffix}"] = v.format_money(
            row_int(out, spec_field.name)
        )
    return out


def get_record(session: Session, entity: Entity, key: object) -> Row:
    # bool is an int subclass: True must not silently address id 1.
    if isinstance(key, bool):
        fail("bad_key", f"{entity.name} key must be an id or code, not a boolean", field="key")
    check_table(entity.table)
    column: str
    bound: int | str
    if isinstance(key, int) or (isinstance(key, str) and key.strip().isdigit()):
        column, bound = "id", int(key)
    elif entity.has_code:
        column, bound = "code", v.require_code(key, "key")
    else:
        fail("bad_key", f"{entity.name} is addressed by numeric id")
    row = session.fetchone(
        declared_sql("SELECT * FROM ", entity.table, " WHERE ", column, " = ?"), (bound,)
    )
    if row is None:
        raise not_found(entity.name, key)
    return present(entity, row, session)
