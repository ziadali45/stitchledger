"""Packing arithmetic: mixed-carton solver, weights and stowage.

The solver chooses how many ratio cartons (mixed sizes in the buyer's
ratio) versus solid cartons (one size) pack a size matrix into the
fewest cartons at a stated pieces-per-carton. It searches every
feasible ratio-carton count exactly; the matrix sizes and carton
capacity in a garment order keep that search small, and an exact
answer beats a heuristic that sometimes wastes a carton.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range, unusable

C = grouped("planning")


@dataclass(frozen=True)
class PackingPlan:
    """One colour's optimal split of ratio and solid cartons."""

    ratio_cartons: int
    solid_cartons: dict[str, int]
    total_cartons: int
    solid_only_cartons: int
    part_cartons: int
    pieces: int

    @property
    def saving(self) -> int:
        return self.solid_only_cartons - self.total_cartons

    def payload(self) -> dict[str, object]:
        """The plan's reported fields, one home for calc and board."""
        return {
            "ratio_cartons": self.ratio_cartons,
            "solid_cartons": self.solid_cartons,
            "total_cartons": self.total_cartons,
            "solid_only_cartons": self.solid_only_cartons,
            "cartons_saved": self.saving,
            "part_cartons": self.part_cartons,
        }


def ratio_contents(ratio: dict[str, int], pieces_per_carton: int) -> dict[str, int]:
    """Pieces of each size in one ratio carton, largest-remainder exact."""
    total_ratio = sum(ratio.values())
    if total_ratio <= 0:
        raise unusable("bad_ratio", "ratio must sum above zero")
    exact = {
        size: Decimal(pieces_per_carton * weight) / Decimal(total_ratio)
        for size, weight in ratio.items()
    }
    contents = {size: int(ratio_contents_value) for size, ratio_contents_value in exact.items()}
    remainder = pieces_per_carton - sum(contents.values())
    order = sorted(exact, key=lambda size: (-(exact[size] - contents[size]), size))
    for size in order[:remainder]:
        contents[size] += 1
    return contents


def pack_sizes(sizes: dict[str, int], ratio: dict[str, int], pieces_per_carton: int) -> PackingPlan:
    """Fewest cartons packing ``sizes`` with ratio plus solid cartons.

    A ratio carton holds ``ratio_contents`` pieces; whatever a size
    has left after the chosen ratio cartons packs solid, part cartons
    included. Ties break toward more ratio cartons, which leave fewer
    part-filled solid cartons for the warehouse to handle.
    """
    if pieces_per_carton <= 0:
        raise out_of_range("pieces_per_carton must be positive")
    if any(qty < 0 for qty in sizes.values()):
        raise out_of_range("size quantities must not be negative")
    contents = ratio_contents(ratio, pieces_per_carton)
    max_ratio = min(
        (sizes.get(size, 0) // per_carton for size, per_carton in contents.items() if per_carton),
        default=0,
    )
    solid_only = sum(math.ceil(qty / pieces_per_carton) for qty in sizes.values() if qty)
    best: PackingPlan | None = None
    for ratio_cartons in range(max_ratio + 1):
        solid: dict[str, int] = {}
        part = 0
        for size, qty in sizes.items():
            left = qty - ratio_cartons * contents.get(size, 0)
            cartons = math.ceil(left / pieces_per_carton) if left else 0
            if cartons:
                solid[size] = cartons
                if left % pieces_per_carton:
                    part += 1
        pack_sizes_total = ratio_cartons + sum(solid.values())
        candidate = PackingPlan(
            ratio_cartons=ratio_cartons,
            solid_cartons=solid,
            total_cartons=pack_sizes_total,
            solid_only_cartons=solid_only,
            part_cartons=part,
            pieces=sum(sizes.values()),
        )
        if best is None or (pack_sizes_total, -ratio_cartons) < (
            best.total_cartons,
            -best.ratio_cartons,
        ):
            best = candidate
    if best is None:  # max_ratio >= 0 always yields the solid-only plan
        raise unusable("no_plan", "no packing plan exists")
    return best


@C("size_a:i size_b:i size_c:i ratio_a:i ratio_b:i ratio_c:i pieces_per_carton:i")
def mixed_carton_solver(values: Values) -> dict[str, object]:
    """Fewest ratio-plus-solid cartons for a three-size matrix."""
    sizes = {
        "A": values.integer("size_a"),
        "B": values.integer("size_b"),
        "C": values.integer("size_c"),
    }
    ratio = {
        "A": values.integer("ratio_a"),
        "B": values.integer("ratio_b"),
        "C": values.integer("ratio_c"),
    }
    per_carton = values.positive_int("pieces_per_carton")
    plan = pack_sizes(sizes, ratio, per_carton)
    contents = ratio_contents(ratio, per_carton)
    return {
        "ratio_carton_contents": contents,
        **plan.payload(),
        "fill_pct": pct(Decimal(plan.pieces), Decimal(plan.total_cartons * per_carton))
        if plan.total_cartons
        else Decimal(0),
    }


def stowage_fields(cartons: int, by_volume: int, by_weight: int) -> dict[str, object] | None:
    """Container stowage fields, or None when one carton cannot fit.

    Whichever of volume or payload binds sets cartons per container;
    the caller owns the refusal wording for its own surface.
    """
    per_container = min(by_volume, by_weight)
    if per_container <= 0:
        return None
    containers = math.ceil(cartons / per_container)
    last = cartons - (containers - 1) * per_container
    return {
        "cartons_per_container_by_volume": by_volume,
        "cartons_per_container_by_weight": by_weight,
        "cartons_per_container": per_container,
        "limiting_factor": "volume" if by_volume <= by_weight else "weight",
        "containers": containers,
        "last_container_cartons": last,
        "last_container_fill_pct": pct(Decimal(last), Decimal(per_container)),
    }


@C("cartons:i carton_cbm container_cbm carton_kg max_payload_kg")
def container_stowage(values: Values) -> dict[str, object]:
    """Containers needed, limited by whichever of volume/weight binds."""
    cartons = values.positive_int("cartons")
    carton_cbm = values.positive("carton_cbm")
    container_cbm = values.positive("container_cbm")
    carton_kg = values.positive("carton_kg")
    payload = values.positive("max_payload_kg")
    fields = stowage_fields(cartons, int(container_cbm / carton_cbm), int(payload / carton_kg))
    if fields is None:
        raise unusable("carton_exceeds_container", "one carton exceeds the container")
    return fields


@C("pieces:i air_cents_per_piece:i sea_cents_per_piece:i air_share_bp:bp")
def freight_mode_split(values: Values) -> dict[str, object]:
    """Blended air/sea freight cost at a stated air share."""
    freight_mode_pieces = values.positive_int("pieces")
    air = Decimal(values.integer("air_cents_per_piece"))
    sea = Decimal(values.integer("sea_cents_per_piece"))
    freight_mode_share = Decimal(values.integer("air_share_bp")) / 10000
    air_pieces = ceil(Decimal(freight_mode_pieces) * freight_mode_share)
    sea_pieces = freight_mode_pieces - air_pieces
    blended = Decimal(air_pieces) * air + Decimal(sea_pieces) * sea
    all_air = Decimal(freight_mode_pieces) * air
    return {
        "air_pieces": air_pieces,
        "sea_pieces": sea_pieces,
        "blended_cost_cents": v.quantize(blended, "1"),
        "all_air_cost_cents": v.quantize(all_air, "1"),
        "saving_vs_all_air_cents": v.quantize(all_air - blended, "1"),
        "blended_cents_per_piece": v.quantize(blended / freight_mode_pieces),
    }


@C("pieces:i pieces_per_carton:i carton_cbm garment_weight_kg")
def shipment_volume_weight(values: Values) -> dict[str, object]:
    """Cartons, volume and gross weight for a piece count in one step."""
    shipment_volume_pieces = values.positive_int("pieces")
    per_carton = values.positive_int("pieces_per_carton")
    carton_cbm = values.positive("carton_cbm")
    garment = values.positive("garment_weight_kg")
    cartons = math.ceil(shipment_volume_pieces / per_carton)
    return {
        "cartons": cartons,
        "last_carton_pieces": shipment_volume_pieces - (cartons - 1) * per_carton,
        "total_cbm": v.quantize(Decimal(cartons) * carton_cbm, "0.001"),
        "net_weight_kg": v.quantize(Decimal(shipment_volume_pieces) * garment, "0.001"),
        "density_kg_per_cbm": v.quantize(
            Decimal(shipment_volume_pieces) * garment / (Decimal(cartons) * carton_cbm), "0.01"
        ),
    }


C.models(
    "carton-weight-check|pieces:i garment_weight_kg carton_tare_kg=0.5 max_carton_kg=25|"
    "carton_weight_pieces:positive_int:pieces,garment:positive:garment_weight_kg,"
    "tare:decimal:carton_tare_kg,carton_weight_limit:positive:max_carton_kg|"
    "gross=Decimal(carton_weight_pieces) * garment + tare;max_pieces=int((carton_weight_limit "
    "- tare) / garment) if carton_weight_limit > tare else 0|overweight within_limit gross > "
    "carton_weight_limit|gross_weight_kg=v.quantize(gross, '0.001');"
    "headroom_kg=v.quantize(carton_weight_limit - gross, '0.001');"
    "max_pieces_at_limit=max_pieces|Gross carton weight against a handling limit, with "
    "headroom..",
    "packing-labour|cartons:i minutes_per_carton packers:i shift_minutes:i=480|"
    "cartons:positive_int:cartons,minutes_each:positive:minutes_per_carton,"
    "packers:positive_int:packers,shift:positive_int:shift_minutes|"
    "total_minutes=Decimal(cartons) * minutes_each;per_day=Decimal(packers * shift)|-|"
    "total_packing_minutes=v.quantize(total_minutes, '0.01');"
    "cartons_per_packer_day=v.quantize(Decimal(shift) / minutes_each, '0.01');"
    "elapsed_days=v.quantize(total_minutes / per_day, '0.01');whole_days=ceil(total_minutes / "
    "per_day)|Packer-days to pack a carton count at a stated rate..",
)

PACKING_CALCS: tuple[Calc, ...] = C.calcs
