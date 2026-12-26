"""Declarative entity specifications: fields, choices and transitions.

Specs drive validation, generic record commands and bundle import field
checks from one declaration. They never generate DDL: shipped schema lives
as frozen literals in :mod:`stitchledger.migrations`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Every permission a command may require, stated once; roles below
# hold subsets and "admin" holds the whole set.
PERMISSIONS: frozenset[str] = frozenset(
    {"read", "write", "approve", "finance", "fabric", "production", "quality", "admin"}
)

# Permission sets per role. "admin" implicitly holds every permission.
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": PERMISSIONS,
    "manager": frozenset(
        {"read", "write", "approve", "finance", "fabric", "production", "quality"}
    ),
    "merchandiser": frozenset({"read", "write", "finance"}),
    "storekeeper": frozenset({"read", "fabric"}),
    "supervisor": frozenset({"read", "production", "quality"}),
    "inspector": frozenset({"read", "quality"}),
    "operator": frozenset({"read", "production"}),
    "viewer": frozenset({"read"}),
}

# Role names derive from the permission table, in declaration order.
ROLES = tuple(ROLE_PERMISSIONS)

PRIVILEGED_ROLES = frozenset(
    role for role, perms in ROLE_PERMISSIONS.items() if "admin" in perms or "approve" in perms
)


def role_can(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


@dataclass(frozen=True)
class Field:
    name: str
    kind: str = "text"
    required: bool = True
    default: object = None
    choices: tuple[str, ...] = ()
    ref: str = ""
    low: str = "0"
    high: str = "1000000"
    # Zero is a stated opt-in for cents/decimal fields (a stated
    # zero default, or the ``0z`` low marker in the spec grammar);
    # every other money/decimal field refuses zero.
    zero_ok: bool = False

    @classmethod
    def code(cls) -> Field:
        return cls("code", "code")

    @classmethod
    def text(cls, name: str, *, required: bool = True, default: object = None) -> Field:
        return cls(name, "text", required=required, default=default)

    @classmethod
    def choice(cls, name: str, choices: tuple[str, ...], default: str) -> Field:
        return cls(name, "choice", required=False, default=default, choices=choices)

    @classmethod
    def status(cls, *states: str) -> Field:
        """Status choice defaulting to the first declared state."""
        return cls.choice("status", states, states[0])

    @classmethod
    def ref_to(cls, name: str, table: str, *, required: bool = True) -> Field:
        return cls(name, "ref", required=required, ref=table)

    @classmethod
    def integer(
        cls,
        name: str,
        *,
        required: bool = True,
        default: object = None,
        low: str = "-10000000",
        high: str = "10000000",
    ) -> Field:
        return cls(name, "int", required=required, default=default, low=low, high=high)

    @classmethod
    def positive(cls, name: str, *, required: bool = True, default: object = None) -> Field:
        return cls(name, "pos_int", required=required, default=default)

    @classmethod
    def nonnegative(cls, name: str, *, default: int = 0) -> Field:
        return cls(name, "nonneg_int", required=False, default=default)

    @classmethod
    def cents(cls, name: str, *, required: bool = True, default: object = None) -> Field:
        return cls(name, "cents", required=required, default=default, zero_ok=str(default) == "0")

    @classmethod
    def decimal(
        cls,
        name: str,
        *,
        required: bool = True,
        default: object = None,
        low: str = "0",
        high: str = "1000000",
        zero_ok: bool = False,
    ) -> Field:
        return cls(
            name,
            "decimal",
            required=required,
            default=default,
            low=low,
            high=high,
            zero_ok=zero_ok or str(default) == "0",
        )

    @classmethod
    def day(cls, name: str, *, required: bool = True, default: object = None) -> Field:
        return cls(name, "date", required=required, default=default)

    @classmethod
    def bp(cls, name: str, *, default: int = 0) -> Field:
        return cls(name, "bp", required=False, default=default)

    @classmethod
    def parse(cls, declared: str) -> Field:
        """Parse one compact field token.

        Grammar: ``name[?][:kind[=spec]]`` where ``?`` marks optional,
        kind defaults to text, and spec carries the kind's detail:
        choice/status ``a/b/c@default``, ref table, decimal
        ``low..high`` (optional: ``default..high``), numeric/text
        default value (``+`` encodes a space in text defaults).
        ``code`` alone is the business-code field.
        """
        if declared == "code":
            return cls.code()
        head, _, rest = declared.partition(":")
        optional = head.endswith("?")
        name = head.rstrip("?")
        kind, _, spec = rest.partition("=")
        kind = kind or "text"
        if kind == "text":
            return cls.text(
                name, required=not optional, default=spec.replace("+", " ") if optional else None
            )
        if kind == "email":
            return cls(name, "email", required=not optional, default="" if optional else None)
        if kind in ("choice", "status"):
            choices_text, _, default = spec.partition("@")
            choices = tuple(choices_text.split("/"))
            return cls.choice(name, choices, default or choices[0])
        if kind == "ref":
            return cls.ref_to(name, spec, required=not optional)
        if kind == "decimal":
            if optional:
                default, _, high = spec.partition("..")
                return cls.decimal(name, required=False, default=default, high=high or "1000000")
            low, _, high = spec.partition("..")
            # ``0z`` low: zero is a legitimate stated value here
            # (a baseline meter reading), not a missing quantity.
            return cls.decimal(
                name,
                low="0" if low == "0z" else low or "0",
                high=high or "1000000",
                zero_ok=low == "0z",
            )
        if kind == "date":
            return cls.day(name, required=not optional, default="" if optional else None)
        if kind == "pos":
            return cls.positive(
                name, required=not optional and not spec, default=int(spec) if spec else None
            )
        if kind == "int":
            if ".." in spec:  # stated range, e.g. hour:int=0..23
                low, _, high = spec.partition("..")
                return cls.integer(name, required=not optional, low=low, high=high)
            return cls.integer(
                name, required=not optional and not spec, default=int(spec) if spec else None
            )
        if kind == "nonneg":
            return cls.nonnegative(name, default=int(spec) if spec else 0)
        if kind == "cents":
            return cls.cents(name, required=not optional and not spec, default=spec or None)
        if kind == "bp":
            return cls.bp(name, default=int(spec) if spec else 0)
        raise ValueError(f"unknown field kind in token {declared!r}")

    @classmethod
    def parse_all(cls, spec: str) -> tuple[Field, ...]:
        return tuple(cls.parse(token) for token in spec.split())


# Update validators an entity row may declare (``validators=`` in the
# spec grammar). The implementations live in records.py; naming the
# set here lets the parser refuse a misspelled validator at import
# instead of silently skipping a cross-entity floor on update.
CREATE_VALIDATORS = frozenset(
    {
        "bom_line_unique",
        "bundle_matrix",
        "bundle_plan_cap",
        "chemical_substance_unique",
        "cost_actual_order",
        "defect_record_cap",
        "finishing_process_cap",
        "freight_route",
        "invoice_buyer_match",
        "invoice_cumulative_cap",
        "lc_share_cap",
        "line_operator_unique",
        "operation_seq_unique",
        "po_line_unique",
        "production_entry_bounds",
        "remnant_roll_cap",
        "rework_bundle_cap",
        "subcontract_cap",
    }
)

UPDATE_VALIDATORS = frozenset(
    {
        "buyer_currency",
        "bundle_quantity",
        "carton_reassign",
        "cutplan_floor",
        "debit_reassign",
        "inspection_floor",
        "invoice_floor",
        "lc_terms",
        "last_admin",
        "line_roster",
        "penalty_reassign",
        "po_floor",
        "po_reassign",
        "roll_floor",
        "sample_reassign",
        "shipment_floor",
        "subcontract_floor",
    }
)


@dataclass(frozen=True)
class Entity:
    name: str
    table: str
    fields: tuple[Field, ...] | str
    transitions: dict[str, tuple[str, ...]] = field(default_factory=dict)
    status_field: str = "status"
    create_permission: str = "write"
    # Read gate for list/show/search; empty derives from the create
    # permission (write-default entities read as plain "read", a
    # finance/fabric/production/quality/admin entity reads under
    # that same permission, so a viewer never reads finance).
    read_permission: str = ""
    # Cents fields are the buyer's currency (order price, invoice,
    # LC, penalty, debit note, price amendment), not factory USD:
    # present() labels them with the buyer currency, never *_usd.
    buyer_money: bool = False
    has_created_at: bool = True
    # Fields owned by a domain command (derived verdicts, paid amounts,
    # inspected metres): generic create/update never accepts them.
    guarded_fields: tuple[str, ...] = ()
    # Status targets owned by a domain command (pay, inspect, issue):
    # generic transition never offers them.
    guarded_transitions: tuple[str, ...] = ()
    # Cross-entity floors/reassignment rules generic update enforces
    # against the merged row (invoice amount over paid, roll length
    # over reservations); implementations in records.py.
    update_validators: tuple[str, ...] = ()
    # Cross-entity rules generic create enforces against the records
    # a new row joins; implementations in record_create_checks.py.
    create_validators: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.fields, str):
            object.__setattr__(self, "fields", Field.parse_all(self.fields))
        if not self.read_permission:
            derived = "read" if self.create_permission == "write" else self.create_permission
            object.__setattr__(self, "read_permission", derived)

    @property
    def declared_fields(self) -> tuple[Field, ...]:
        if not isinstance(self.fields, tuple):
            raise TypeError("entity fields were not parsed")
        return self.fields

    @property
    def field_names(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.declared_fields)

    def field(self, name: str) -> Field | None:
        for item in self.declared_fields:
            if item.name == name:
                return item
        return None

    @property
    def has_code(self) -> bool:
        return self.field("code") is not None

    @property
    def statuses(self) -> tuple[str, ...]:
        item = self.field(self.status_field)
        return item.choices if item else ()
