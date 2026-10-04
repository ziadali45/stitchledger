"""Parser for declared entity-spec rows.

Grammar and validation for the one-line entity declarations the spec
families state; the parsed :class:`Entity` and :class:`Field` types
live in :mod:`stitchledger.spec_types`. Parsing never generates DDL.
"""

from __future__ import annotations

from stitchledger.spec_types import CREATE_VALIDATORS, PERMISSIONS, UPDATE_VALIDATORS, Entity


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
    ``read=<permission>`` (default derived from ``create=``),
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
    unknown = set(options) - {
        "table",
        "create",
        "read",
        "money",
        "status",
        "created",
        "guarded",
        "guarded_to",
        "validators",
        "create_validators",
    }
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
        read_permission=options.get("read", ""),
        buyer_money=options.get("money", "factory") == "buyer",
        has_created_at=options.get("created", "yes") != "no",
        guarded_fields=tuple(options.get("guarded", "").split(",")) if "guarded" in options else (),
        guarded_transitions=(
            tuple(options.get("guarded_to", "").split(",")) if "guarded_to" in options else ()
        ),
        update_validators=(
            tuple(options.get("validators", "").split(",")) if "validators" in options else ()
        ),
        create_validators=(
            tuple(options.get("create_validators", "").split(","))
            if "create_validators" in options
            else ()
        ),
    )
    for label, permission in (
        ("create", entity.create_permission),
        ("read", entity.read_permission),
    ):
        if permission not in PERMISSIONS:
            raise ValueError(f"entity {name}: unknown {label} permission {permission!r}")
    if options.get("money", "factory") not in ("buyer", "factory"):
        raise ValueError(f"entity {name}: money must be buyer or factory")
    if options.get("created", "yes") not in ("yes", "no"):
        raise ValueError(f"entity {name}: created must be yes or no")
    bad_validators = [item for item in entity.update_validators if item not in UPDATE_VALIDATORS]
    if bad_validators:
        raise ValueError(f"entity {name}: unknown update validators {bad_validators}")
    bad_create = [item for item in entity.create_validators if item not in CREATE_VALIDATORS]
    if bad_create:
        raise ValueError(f"entity {name}: unknown create validators {bad_create}")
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
