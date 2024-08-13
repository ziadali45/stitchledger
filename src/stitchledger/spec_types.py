"""Declarative entity specifications: fields, choices and transitions.

Specs drive validation, generic record commands and bundle import field
checks from one declaration. They never generate DDL: shipped schema lives
as frozen literals in :mod:`stitchledger.migrations`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

ROLES = (
    "admin",
    "manager",
    "merchandiser",
    "storekeeper",
    "supervisor",
    "inspector",
    "operator",
    "viewer",
)

# Permission sets per role. "admin" implicitly holds every permission.
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": frozenset(
        {"read", "write", "approve", "finance", "fabric", "production", "quality", "admin"}
    ),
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
    def integer(cls, name: str, *, required: bool = True, default: object = None) -> Field:
        return cls(name, "int", required=required, default=default)

    @classmethod
    def positive(cls, name: str, *, required: bool = True, default: object = None) -> Field:
        return cls(name, "pos_int", required=required, default=default)

    @classmethod
    def nonnegative(cls, name: str, *, default: int = 0) -> Field:
        return cls(name, "nonneg_int", required=False, default=default)

    @classmethod
    def cents(cls, name: str, *, required: bool = True, default: object = None) -> Field:
        return cls(name, "cents", required=required, default=default)

    @classmethod
    def decimal(
        cls,
        name: str,
        *,
        required: bool = True,
        default: object = None,
        low: str = "0",
        high: str = "1000000",
    ) -> Field:
        return cls(name, "decimal", required=required, default=default, low=low, high=high)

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
            return cls.decimal(name, low=low or "0", high=high or "1000000")
        if kind == "date":
            return cls.day(name, required=not optional, default="" if optional else None)
        if kind == "pos":
            return cls.positive(
                name, required=not optional and not spec, default=int(spec) if spec else None
            )
        if kind == "int":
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


@dataclass(frozen=True)
class Entity:
    name: str
    table: str
    fields: tuple[Field, ...] | str
    transitions: dict[str, tuple[str, ...]] = field(default_factory=dict)
    status_field: str = "status"
    create_permission: str = "write"
    has_created_at: bool = True
    # Fields owned by a domain command (derived verdicts, paid amounts,
    # inspected metres): generic create/update never accepts them.
    guarded_fields: tuple[str, ...] = ()
    # Status targets owned by a domain command (pay, inspect, issue):
    # generic transition never offers them.
    guarded_transitions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.fields, str):
            object.__setattr__(self, "fields", Field.parse_all(self.fields))

    @property
    def declared_fields(self) -> tuple[Field, ...]:
        assert isinstance(self.fields, tuple)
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


def _table_for(name: str) -> str:
    """Default table for an entity name: snake_case, pluralised.

    Rows whose table does not follow the rule (mass nouns such as
    trim-stock) declare ``table=`` explicitly in their options.
    """
    base = name.replace("-", "_")
    if base.endswith("y") and base[-2] not in "aeiou":
        return base[:-1] + "ies"
    if base.endswith(("ch", "sh", "s", "x")):
        return base + "es"
    return base + "s"


def _parse_transitions(declared: str, entity_name: str) -> dict[str, tuple[str, ...]]:
    transitions: dict[str, tuple[str, ...]] = {}
    for token in declared.split():
        source, separator, targets = token.partition(">")
        if not separator or not source or source in transitions:
            raise ValueError(f"entity {entity_name}: bad transition token {token!r}")
        transitions[source] = tuple(targets.split(",")) if targets else ()
    return transitions


def _parse_entity(declared: str) -> Entity:
    """Parse one declared entity row.

    Grammar: ``name | field tokens | transitions | options`` where
    transitions are ``source>target,target`` tokens naming every
    status (terminal states as ``source>``) and options are
    ``key=value`` tokens: ``table=``, ``create=<permission>``,
    ``status=none|<field>``, ``created=no``, ``guarded=<fields>``
    and ``guarded_to=<statuses>`` (comma-separated). Trailing empty
    sections are omitted; defaults are the Entity defaults.
    """
    sections = [section.strip() for section in declared.split("|")]
    if not 2 <= len(sections) <= 4 or not sections[0] or not sections[1]:
        raise ValueError(
            f"entity row must be 'name | fields | transitions | options': {declared!r}"
        )
    name, field_spec = sections[0], sections[1]
    transitions = _parse_transitions(sections[2], name) if len(sections) > 2 else {}
    options: dict[str, str] = {}
    if len(sections) > 3:
        for token in sections[3].split():
            key, separator, value = token.partition("=")
            if not separator or key in options:
                raise ValueError(f"entity {name}: bad option token {token!r}")
            options[key] = value
    unknown = set(options) - {"table", "create", "status", "created", "guarded", "guarded_to"}
    if unknown:
        raise ValueError(f"entity {name}: unknown options {sorted(unknown)}")
    status_field = options.get("status", "status")
    entity = Entity(
        name=name,
        table=options.get("table") or _table_for(name),
        fields=field_spec,
        transitions=transitions,
        status_field="" if status_field == "none" else status_field,
        create_permission=options.get("create", "write"),
        has_created_at=options.get("created", "yes") != "no",
        guarded_fields=tuple(options.get("guarded", "").split(",")) if "guarded" in options else (),
        guarded_transitions=(
            tuple(options.get("guarded_to", "").split(",")) if "guarded_to" in options else ()
        ),
    )
    permissions = set().union(*ROLE_PERMISSIONS.values())
    if entity.create_permission not in permissions:
        raise ValueError(f"entity {name}: unknown create permission {entity.create_permission!r}")
    if options.get("created", "yes") not in ("yes", "no"):
        raise ValueError(f"entity {name}: created must be yes or no")
    missing = [item for item in entity.guarded_fields if entity.field(item) is None]
    if missing:
        raise ValueError(f"entity {name}: guarded fields not declared: {missing}")
    if entity.status_field:
        if set(transitions) != set(entity.statuses):
            raise ValueError(f"entity {name}: transitions must name every status {entity.statuses}")
        bad = [
            target
            for targets in transitions.values()
            for target in targets
            if target not in entity.statuses
        ]
        if bad:
            raise ValueError(f"entity {name}: transition targets not statuses: {bad}")
        bad_guarded = [item for item in entity.guarded_transitions if item not in entity.statuses]
        if bad_guarded:
            raise ValueError(f"entity {name}: guarded transitions not statuses: {bad_guarded}")
    elif transitions or entity.guarded_transitions:
        raise ValueError(f"entity {name}: transitions declared without a status field")
    return entity


def entities(*declared: str) -> tuple[Entity, ...]:
    """Parse a family of declared entity rows, refusing duplicates."""
    parsed = tuple(_parse_entity(row) for row in declared)
    names = [entity.name for entity in parsed]
    if len(set(names)) != len(names):
        raise ValueError("duplicate entity name declared")
    return parsed
