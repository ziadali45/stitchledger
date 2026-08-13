"""Packing plans over live orders: mixed cartons, weights, containers.

The mixed-carton plan runs the exact ratio-plus-solid solver per
colour over the order's size matrix, because cartons do not mix
colours. Without a stated ratio it derives one from the matrix
proportions reduced by their greatest common divisor, which is the
ratio the buyer effectively ordered. Weight audit compares declared
carton gross weights with the estimate from garment weight and tare,
so a mis-declared carton shows before the forwarder weighs it.
Container load judges packed cartons against volume and payload,
whichever binds first.
"""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_packing import pack_sizes, ratio_contents, stowage_fields
from stitchledger.domain_grading import parse_ratio_spec
from stitchledger.domain_packing_stowage import StowCaps, StowCarton, bin_weight, stowage_plan
from stitchledger.errors import refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int


def _derived_ratio(sizes: dict[str, int]) -> dict[str, int]:
    """Matrix proportions reduced by gcd: the ratio actually ordered."""
    divisor = 0
    for qty in sizes.values():
        divisor = math.gcd(divisor, qty)
    if divisor <= 1:
        return dict(sizes)
    return {size: qty // divisor for size, qty in sizes.items()}


def mixed_carton_plan(
    session: Session, po_id: int, *, pieces_per_carton: int = 24, ratio_spec: str = ""
) -> BoardResult:
    """Fewest ratio-plus-solid cartons per colour for one order."""
    per_carton = v.positive_int(pieces_per_carton, "pieces_per_carton")
    mixed_carton_order = fetch_record(session, "purchase-order", po_id)
    matrix = session.fetchall( "SELECT colour, size, SUM(quantity) AS qty FROM po_lines"
        " WHERE po_id = :po_id GROUP BY colour, size ORDER BY colour, size",
        {"po_id": po_id},
    )
    if not matrix:
        refuse("no_matrix", f"purchase order {mixed_carton_order['code']} has no size matrix")
    stated_ratio = dict(parse_ratio_spec(ratio_spec)) if ratio_spec.strip() else None
    by_colour: dict[str, dict[str, int]] = {}
    for line in matrix:
        by_colour.setdefault(str(line["colour"]), {})[str(line["size"])] = row_int(line, "qty")
    mixed_carton_rows: list[Payload] = []
    total_cartons = solid_only = total_pieces = part_cartons = 0
    for colour in sorted(by_colour):
        sizes = by_colour[colour]
        ratio = stated_ratio if stated_ratio is not None else _derived_ratio(sizes)
        unknown = sorted(set(ratio) - set(sizes))
        if unknown:
            refuse("ratio_size_unknown",
                f"ratio names sizes {unknown} absent from colour {colour}",
                colour=colour,
                sizes=unknown,
            )
        plan = pack_sizes(sizes, ratio, per_carton)
        total_cartons += plan.total_cartons
        solid_only += plan.solid_only_cartons
        total_pieces += plan.pieces
        part_cartons += plan.part_cartons
        mixed_carton_rows.append(
            {
                "colour": colour,
                "sizes": sizes,
                "ratio": ratio,
                "ratio_carton_contents": ratio_contents(ratio, per_carton),
                **plan.payload(),
            }
        )
    fill = (
        Decimal(total_pieces * 100) / Decimal(total_cartons * per_carton)
        if total_cartons
        else Decimal(0)
    )
    return ("saving" if total_cartons < solid_only else "solid_only_optimal"), {
        "po": mixed_carton_order["code"],
        "pieces_per_carton": per_carton,
        "ratio_source": "stated" if stated_ratio is not None else "derived_from_matrix",
        "colours": len(mixed_carton_rows),
        "pieces": total_pieces,
        "total_cartons": total_cartons,
        "solid_only_cartons": solid_only,
        "cartons_saved": solid_only - total_cartons,
        "part_cartons": part_cartons,
        "fill_pct": str(v.quantize(fill)),
        "rows": mixed_carton_rows,
    }


def carton_weight_plan(session: Session, po_id: int, *,
    garment_weight_kg: str,
    carton_tare_kg: str = "0.5",
    max_carton_kg: str = "25",
    variance_tolerance_pct: str = "5") -> BoardResult:
    """Declared carton weights audited against garment-weight estimates."""
    garment = v.decimal_range(garment_weight_kg, "garment_weight_kg", "0.001", "10")
    tare = v.decimal_range(carton_tare_kg, "carton_tare_kg", "0", "10", allow_zero=True)
    carton_weight_limit = v.decimal_range(max_carton_kg, "max_carton_kg", "0.1", "1000")
    tolerance = v.decimal_range(
        variance_tolerance_pct, "variance_tolerance_pct", "0", "100", allow_zero=True
    )
    carton_weight_order = fetch_record(session, "purchase-order", po_id)
    carton_weight_cartons = session.fetchall(
        "SELECT code, colour, quantity, gross_weight_kg, status FROM cartons"
        " WHERE po_id = :po_id AND status != 'held' ORDER BY code",
        {"po_id": po_id},
    )
    if not carton_weight_cartons:
        refuse("no_cartons", f"purchase order {carton_weight_order['code']} has no packed cartons")
    carton_weight_rows: list[Payload] = []
    overweight: list[str] = []
    variance_flags: list[str] = []
    undeclared: list[str] = []
    total_pieces = 0
    total_declared = Decimal(0)
    for carton in carton_weight_cartons:
        carton_weight_pieces = row_int(carton, "quantity")
        total_pieces += carton_weight_pieces
        estimate = Decimal(carton_weight_pieces) * garment + tare
        declared = carton["gross_weight_kg"]
        # A packed carton cannot weigh nothing: 0 means undeclared,
        # whether the column stored NULL or its numeric default.
        if declared is None or row_decimal(carton, "gross_weight_kg") == 0:
            undeclared.append(str(carton["code"]))
            declared_text = None
            variance_pct = None
            carton_weight_state = "undeclared"
        else:
            declared_kg = row_decimal(carton, "gross_weight_kg")
            total_declared += declared_kg
            declared_text = str(v.quantize(declared_kg, "0.001"))
            variance_pct = str(v.quantize(abs(declared_kg - estimate) * 100 / estimate))
            if declared_kg > carton_weight_limit:
                overweight.append(str(carton["code"]))
                carton_weight_state = "overweight"
            elif abs(declared_kg - estimate) * 100 / estimate > tolerance:
                variance_flags.append(str(carton["code"]))
                carton_weight_state = "variance"
            else:
                carton_weight_state = "ok"
        carton_weight_rows.append(
            {
                "carton": carton["code"],
                "colour": carton["colour"],
                "pieces": carton_weight_pieces,
                "estimated_kg": str(v.quantize(estimate, "0.001")),
                "declared_kg": declared_text,
                "variance_pct": variance_pct,
                "state": carton_weight_state,
            }
        )
    if overweight:
        carton_weight_verdict = "overweight_present"
    elif variance_flags or undeclared:
        carton_weight_verdict = "variance_present"
    else:
        carton_weight_verdict = "weights_ok"
    return carton_weight_verdict, {
        "po": carton_weight_order["code"],
        "cartons": len(carton_weight_cartons),
        "pieces": total_pieces,
        "max_carton_kg": str(v.quantize(carton_weight_limit, "0.001")),
        "total_declared_kg": str(v.quantize(total_declared, "0.001")),
        "overweight_cartons": overweight,
        "variance_cartons": variance_flags,
        "undeclared_cartons": undeclared,
        "rows": carton_weight_rows,
    }


def container_load_plan(session: Session, po_id: int, *,
    carton_cbm: str,
    container_cbm: str = "67",
    max_payload_kg: str = "28000",
    max_containers: int = 0,
    max_cartons_per_container: int = 0) -> BoardResult:
    """Containers for an order's packed cartons, with a stowage plan.

    The aggregate fields judge volume against payload on the average
    carton, whichever binds first. The stowage plan then places each
    carton by its declared weight under the same capacities, plus
    optional container and per-container carton caps (0 = uncapped),
    minimising containers by first-fit decreasing with a bounded
    relocate/swap local search, then balancing weight across
    containers. It writes nothing; unplaced and unweighed cartons
    are named rather than silently dropped or assumed weighed.
    """
    carton_volume = v.decimal_range(carton_cbm, "carton_cbm", "0.001", "10")
    container_volume = v.decimal_range(container_cbm, "container_cbm", "1", "200")
    payload = v.decimal_range(max_payload_kg, "max_payload_kg", "10", "100000")
    container_cap = v.nonnegative_int(max_containers, "max_containers", high=100000)
    slot_cap = v.nonnegative_int(
        max_cartons_per_container, "max_cartons_per_container", high=100000
    )
    container_load_order = fetch_record(session, "purchase-order", po_id)
    carton_rows = session.fetchall(
        "SELECT code, quantity, gross_weight_kg FROM cartons"
        " WHERE po_id = :po_id AND status != 'held' ORDER BY code",
        {"po_id": po_id},
    )
    if not carton_rows:
        refuse("no_cartons", f"purchase order {container_load_order['code']} has no packed cartons")
    cartons = []
    for row in carton_rows:
        declared = row["gross_weight_kg"]
        weighed = declared is not None and row_decimal(row, "gross_weight_kg") != 0
        cartons.append(StowCarton(
            code=str(row["code"]),
            pieces=row_int(row, "quantity"),
            weight_kg=row_decimal(row, "gross_weight_kg") if weighed else Decimal(0),
            weighed=weighed,
        ))
    gross_kg = bin_weight(cartons)
    unweighed = sum(1 for item in cartons if not item.weighed)
    by_volume = int(container_volume / carton_volume)
    average_kg = gross_kg / len(cartons) if gross_kg else Decimal(0)
    by_weight = int(payload / average_kg) if average_kg else by_volume
    fields = stowage_fields(len(cartons), by_volume, by_weight)
    if fields is None:
        refuse("carton_exceeds_container", "one carton exceeds the container volume or payload")
    fields["last_container_fill_pct"] = str(fields["last_container_fill_pct"])
    plan = stowage_plan(
        cartons,
        StowCaps(carton_volume, container_volume, payload, slot_cap),
        container_cap,
    )
    if plan["unplaced_cartons"]:
        verdict = "unplaced_present"
    elif unweighed:
        verdict = "unweighed_present"
    else:
        verdict = "planned"
    return verdict, {
        "po": container_load_order["code"],
        "cartons": len(cartons),
        "pieces": sum(item.pieces for item in cartons),
        "gross_kg": str(v.quantize(gross_kg, "0.001")),
        "unweighed_cartons": unweighed,
        **fields,
        "total_cbm": str(v.quantize(Decimal(len(cartons)) * carton_volume, "0.001")),
        "stowage": plan,
    }
