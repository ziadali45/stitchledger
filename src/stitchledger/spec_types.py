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


@dataclass(frozen=True)
class Entity:
    name: str
    table: str
    fields: tuple[Field, ...]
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

    @property
    def field_names(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.fields)

    def field(self, name: str) -> Field | None:
        for item in self.fields:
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
