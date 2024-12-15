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
from stitchledger.calc_packing import pack_sizes, ratio_contents
from stitchledger.domain_grading import parse_ratio_spec
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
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
) -> Payload:
    """Fewest ratio-plus-solid cartons per colour for one order."""
    per_carton = v.positive_int(pieces_per_carton, "pieces_per_carton")
    mixed_carton_order = get_record(session, entity("purchase-order"), po_id)
    matrix = session.fetchall(
        "SELECT colour, size, SUM(quantity) AS qty FROM po_lines"
        " WHERE po_id = :po_id GROUP BY colour, size ORDER BY colour, size",
        {"po_id": po_id},
    )
    if not matrix:
        raise refused(
            "no_matrix", f"purchase order {mixed_carton_order['code']} has no size matrix"
        )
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
            raise refused(
                "ratio_size_unknown",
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
                "ratio_cartons": plan.ratio_cartons,
                "solid_cartons": plan.solid_cartons,
                "total_cartons": plan.total_cartons,
                "solid_only_cartons": plan.solid_only_cartons,
                "cartons_saved": plan.saving,
                "part_cartons": plan.part_cartons,
            }
        )
    fill = (
        Decimal(total_pieces * 100) / Decimal(total_cartons * per_carton)
        if total_cartons
        else Decimal(0)
    )
    return {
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
        "verdict": "saving" if total_cartons < solid_only else "solid_only_optimal",
    }


def carton_weight_plan(
    session: Session,
    po_id: int,
    *,
    garment_weight_kg: str,
    carton_tare_kg: str = "0.5",
    max_carton_kg: str = "25",
    variance_tolerance_pct: str = "5",
) -> Payload:
    """Declared carton weights audited against garment-weight estimates."""
    garment = v.decimal_range(garment_weight_kg, "garment_weight_kg", "0.001", "10")
    tare = v.decimal_range(carton_tare_kg, "carton_tare_kg", "0", "10", allow_zero=True)
    carton_weight_limit = v.decimal_range(max_carton_kg, "max_carton_kg", "0.1", "1000")
    tolerance = v.decimal_range(
        variance_tolerance_pct, "variance_tolerance_pct", "0", "100", allow_zero=True
    )
    carton_weight_order = get_record(session, entity("purchase-order"), po_id)
    carton_weight_cartons = session.fetchall(
        "SELECT code, colour, quantity, gross_weight_kg, status FROM cartons"
        " WHERE po_id = :po_id AND status != 'held' ORDER BY code",
        {"po_id": po_id},
    )
    if not carton_weight_cartons:
        raise refused(
            "no_cartons", f"purchase order {carton_weight_order['code']} has no packed cartons"
        )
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
    return {
        "po": carton_weight_order["code"],
        "cartons": len(carton_weight_cartons),
        "pieces": total_pieces,
        "max_carton_kg": str(v.quantize(carton_weight_limit, "0.001")),
        "total_declared_kg": str(v.quantize(total_declared, "0.001")),
        "overweight_cartons": overweight,
        "variance_cartons": variance_flags,
        "undeclared_cartons": undeclared,
        "rows": carton_weight_rows,
        "verdict": carton_weight_verdict,
    }


def container_load_plan(
    session: Session,
    po_id: int,
    *,
    carton_cbm: str,
    container_cbm: str = "67",
    max_payload_kg: str = "28000",
) -> Payload:
    """Containers for an order's packed cartons, volume or payload bound."""
    carton_volume = v.decimal_range(carton_cbm, "carton_cbm", "0.001", "10")
    container_volume = v.decimal_range(container_cbm, "container_cbm", "1", "200")
    payload = v.decimal_range(max_payload_kg, "max_payload_kg", "10", "100000")
    container_load_order = get_record(session, entity("purchase-order"), po_id)
    container_load_row = session.fetchone(
        "SELECT COUNT(*) AS cartons, COALESCE(SUM(quantity), 0) AS pieces,"
        " COALESCE(SUM(CAST(gross_weight_kg AS REAL)), 0) AS gross_kg,"
        " SUM(CASE WHEN gross_weight_kg IS NULL"
        "   OR CAST(gross_weight_kg AS REAL) = 0 THEN 1 ELSE 0 END) AS unweighed"
        " FROM cartons WHERE po_id = :po_id AND status != 'held'",
        {"po_id": po_id},
    )
    container_load_cartons = row_int(container_load_row, "cartons") if container_load_row else 0
    if not container_load_cartons:
        raise refused(
            "no_cartons", f"purchase order {container_load_order['code']} has no packed cartons"
        )
    gross_kg = row_decimal(container_load_row, "gross_kg") if container_load_row else Decimal(0)
    unweighed = row_int(container_load_row, "unweighed") if container_load_row else 0
    by_volume = int(container_volume / carton_volume)
    average_kg = gross_kg / container_load_cartons if gross_kg else Decimal(0)
    by_weight = int(payload / average_kg) if average_kg else by_volume
    per_container = min(by_volume, by_weight)
    if per_container <= 0:
        raise refused(
            "carton_exceeds_container", "one carton exceeds the container volume or payload"
        )
    containers = math.ceil(container_load_cartons / per_container)
    last = container_load_cartons - (containers - 1) * per_container
    return {
        "po": container_load_order["code"],
        "cartons": container_load_cartons,
        "pieces": row_int(container_load_row, "pieces") if container_load_row else 0,
        "gross_kg": str(v.quantize(gross_kg, "0.001")),
        "unweighed_cartons": unweighed,
        "cartons_per_container_by_volume": by_volume,
        "cartons_per_container_by_weight": by_weight,
        "cartons_per_container": per_container,
        "limiting_factor": "volume" if by_volume <= by_weight else "weight",
        "containers": containers,
        "last_container_cartons": last,
        "last_container_fill_pct": str(v.quantize(Decimal(last * 100) / per_container)),
        "total_cbm": str(v.quantize(Decimal(container_load_cartons) * carton_volume, "0.001")),
        "verdict": "unweighed_present" if unweighed else "planned",
    }
