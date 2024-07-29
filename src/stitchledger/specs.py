"""Entity registry: the single lookup from CLI name to declaration."""

from __future__ import annotations

from stitchledger.errors import unusable
from stitchledger.spec_types import Entity
from stitchledger.specs_commercial import COMMERCIAL_ENTITIES
from stitchledger.specs_core import CORE_ENTITIES
from stitchledger.specs_logistics import LOGISTICS_ENTITIES
from stitchledger.specs_more import MORE_ENTITIES
from stitchledger.specs_ops import OPS_ENTITIES

ENTITIES: tuple[Entity, ...] = (
    CORE_ENTITIES + OPS_ENTITIES + MORE_ENTITIES + LOGISTICS_ENTITIES + COMMERCIAL_ENTITIES
)
BY_NAME: dict[str, Entity] = {entity.name: entity for entity in ENTITIES}
BY_TABLE: dict[str, Entity] = {entity.table: entity for entity in ENTITIES}


def entity(name: str) -> Entity:
    found = BY_NAME.get(name)
    if found is None:
        raise unusable("unknown_entity", f"unknown entity {name!r}", entity=name)
    return found


def entity_for_table(table: str) -> Entity | None:
    return BY_TABLE.get(table)
