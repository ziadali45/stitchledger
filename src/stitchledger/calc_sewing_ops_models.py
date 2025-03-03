"""Sewing-operation arithmetic: stitch, seam and machine settings.

The sewing floor states its settings as numbers: stitches per
centimetre, bobbin capacity against seam length, needle heat at
speed. These calculators turn those settings into the strength,
grin and stoppage figures a line supervisor can act on before the
bundle reaches inspection.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, floor, grouped
from stitchledger.errors import out_of_range

C = grouped("production")


@C("stitches_per_cm thread_strength_n seam_length_cm")
def stitch_length_strength(values: Values) -> CalcResult:
    """Seam strength from stitch density and single-thread strength.

    More stitches share the load until needle holes weaken the cloth
    itself; the estimate counts thread breaks only, so it is the
    ceiling the fabric strength then has to survive.
    """
    density = values.positive("stitches_per_cm")
    thread_strength = values.positive("thread_strength_n")
    seam_length = values.positive("seam_length_cm")
    stitches = density * seam_length
    return "dense_stitch" if density > 6 else "standard_stitch", {
        "stitches_in_seam": ceil(stitches),
        "thread_load_capacity_n": v.quantize(density * thread_strength),
        "stitch_length_mm": v.quantize(Decimal(10) / density),
    }


@C("seam_allowance_cm fabric_weight_gsm tension_bp:bp")
def seam_grin_risk(values: Values) -> CalcResult:
    """Seam grin exposure from allowance, cloth weight and tension.

    Grin shows thread when the seam opens under load; narrow
    allowances on heavy cloth with high thread tension grin first,
    scored here as the allowance the seam can afford to lose.
    """
    allowance = values.positive("seam_allowance_cm")
    fabric_gsm = values.positive("fabric_weight_gsm")
    tension = values.bp_frac("tension_bp")
    grin_index = fabric_gsm / 100 * tension / allowance
    return "grin_risk" if grin_index > 2 else "seam_closed", {
        "grin_index": v.quantize(grin_index, "0.0001"),
        "allowance_mm": v.quantize(allowance * 10),
        "tension_pct": v.quantize(tension * 100),
    }


@C("bobbin_thread_m seam_length_m garments:i waste_bp:bp=500")
def bobbin_capacity_plan(values: Values) -> CalcResult:
    """Garments per bobbin and bobbin changes across an order.

    A bobbin change mid-seam is a join the buyer can see; planning
    garments per bobbin against the order size states how many
    changes the line will make and where to schedule them.
    """
    bobbin_thread = values.positive("bobbin_thread_m")
    seam_length = values.positive("seam_length_m")
    garment_count = values.positive_int("garments")
    waste = values.bp_frac("waste_bp")
    thread_per_garment = seam_length * (1 + waste)
    per_bobbin = floor(bobbin_thread / thread_per_garment)
    if per_bobbin < 1:
        raise out_of_range("one garment seam exceeds a full bobbin", field="seam_length_m")
    return "frequent_changes" if per_bobbin < 10 else "long_run", {
        "garments_per_bobbin": per_bobbin,
        "bobbins_for_order": ceil(Decimal(garment_count) / per_bobbin),
        "thread_per_garment_m": v.quantize(thread_per_garment),
    }


@C("speed_spm fabric_layers:i needle_size_nm")
def needle_heat_risk(values: Values) -> CalcResult:
    """Needle heating exposure from speed, layers and needle size.

    Friction heat rises with speed and ply count and falls with a
    heavier needle's mass; synthetic cloth melts at the needle hole
    long before the thread breaks, so the index gates the speed.
    """
    speed = values.positive("speed_spm")
    layer_count = values.positive_int("fabric_layers")
    needle_nm = values.positive("needle_size_nm")
    heat_index = speed * layer_count / (needle_nm * 100)
    return "melt_risk" if heat_index > 12 else "cool_running", {
        "heat_index": v.quantize(heat_index, "0.0001"),
        "stitches_per_second": v.quantize(speed / 60),
        "layer_speed_product": v.quantize(speed * layer_count, "1"),
    }


SEWING_OPS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
