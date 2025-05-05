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


@C("needle_tension_cn bobbin_tension_cn")
def thread_tension_balance(values: Values) -> CalcResult:
    """Needle-to-bobbin tension balance for a lockstitch seam.

    The stitch locks mid-cloth when needle tension runs about twice
    bobbin tension; a ratio far from two pulls the lock to one face
    and the seam shows loops on the other.
    """
    needle_tension = values.positive("needle_tension_cn")
    bobbin_tension = values.positive("bobbin_tension_cn")
    tension_ratio = needle_tension / bobbin_tension
    verdict = (
        "needle_tight"
        if tension_ratio > Decimal("2.5")
        else "bobbin_tight"
        if tension_ratio < Decimal("1.5")
        else "balanced_lock"
    )
    return verdict, {
        "tension_ratio": v.quantize(tension_ratio, "0.0001"),
        "total_tension_cn": v.quantize(needle_tension + bobbin_tension),
        "ratio_over_two": v.quantize(tension_ratio - 2, "0.0001"),
    }


@C("spring_force_n foot_area_cm2 fabric_layers:i")
def presser_foot_pressure(values: Values) -> CalcResult:
    """Presser-foot pressure over the stated foot area and layers.

    Too little pressure lets plies creep and the seam wanders; too
    much marks the face cloth. Pressure per layer is the setting a
    mechanic states when a new fabric reaches the line.
    """
    spring_force = values.positive("spring_force_n")
    foot_area = values.positive("foot_area_cm2")
    layer_count = values.positive_int("fabric_layers")
    pressure = spring_force / foot_area
    return "marking_risk" if pressure > 8 else "feeding" if pressure >= 2 else "ply_creep", {
        "foot_pressure_n_cm2": v.quantize(pressure, "0.0001"),
        "pressure_per_layer": v.quantize(pressure / layer_count, "0.0001"),
        "force_per_layer_n": v.quantize(spring_force / layer_count),
    }


@C("stitches_per_cm thread_tension_cn fabric_gsm")
def seam_pucker_index(values: Values) -> CalcResult:
    """Seam pucker exposure from density, tension and cloth weight.

    Pucker is the cloth gathering along a tight stitch line; light
    cloth at high density and tension puckers first, and the index
    ranks settings before a trial seam is sewn and washed.
    """
    pucker_density = values.positive("stitches_per_cm")
    pucker_tension = values.positive("thread_tension_cn")
    pucker_gsm = values.positive("fabric_gsm")
    pucker_index = pucker_density * pucker_tension / pucker_gsm
    return "pucker_risk" if pucker_index > 2 else "flat_seam", {
        "pucker_index": v.quantize(pucker_index, "0.0001"),
        "tension_per_gsm": v.quantize(pucker_tension / pucker_gsm, "0.0001"),
        "density_over_gsm": v.quantize(pucker_density * 100 / pucker_gsm),
    }


@C("bartack_stitches:i thread_strength_n bartack_length_mm")
def bartack_density_strength(values: Values) -> CalcResult:
    """Bartack holding strength from stitch count and thread strength.

    A bartack anchors pocket corners and belt loops; its strength is
    the stitches sharing the pull, discounted because the end
    stitches carry more than their share at failure.
    """
    stitch_count = values.positive_int("bartack_stitches")
    thread_strength = values.positive("thread_strength_n")
    bartack_length = values.positive("bartack_length_mm")
    holding = Decimal(stitch_count) * thread_strength * Decimal("0.7")
    return "anchor_strong" if holding >= 300 else "anchor_light", {
        "holding_strength_n": v.quantize(holding),
        "stitches_per_mm": v.quantize(Decimal(stitch_count) / bartack_length),
        "strength_per_mm_n": v.quantize(holding / bartack_length),
    }


@C("snap_pull_n required_pull_n snaps:i")
def snap_pull_margin(values: Values) -> CalcResult:
    """Snap fastener pull margin against the buyer requirement.

    Children's wear snaps must open under a stated force yet survive
    wear; the margin states how far the tested pull sits above the
    requirement across every snap on the garment.
    """
    snap_pull = values.positive("snap_pull_n")
    required_pull = values.positive("required_pull_n")
    snap_count = values.positive_int("snaps")
    margin = snap_pull - required_pull
    return "snap_weak" if margin < 0 else "snap_holds", {
        "pull_margin_n": v.quantize(margin),
        "margin_pct": v.quantize(margin * 100 / required_pull),
        "garment_pull_total_n": v.quantize(snap_pull * snap_count),
    }


@C("eyelet_spacing_cm load_per_eyelet_n eyelets:i")
def eyelet_spacing_load(values: Values) -> CalcResult:
    """Lacing load shared across eyelets at the stated spacing.

    Eyelets tear out when spacing crowds the load into little cloth;
    total load and load per centimetre of edge state whether the
    spacing or the eyelet size is the weak point.
    """
    eyelet_spacing = values.positive("eyelet_spacing_cm")
    load_each = values.positive("load_per_eyelet_n")
    eyelet_count = values.positive_int("eyelets")
    edge_length = eyelet_spacing * (eyelet_count - 1) if eyelet_count > 1 else Decimal(0)
    return "tear_out_risk" if eyelet_spacing < 2 else "load_spread", {
        "total_load_n": v.quantize(load_each * eyelet_count),
        "edge_length_cm": v.quantize(edge_length),
        "load_per_cm_n": v.quantize(load_each / eyelet_spacing),
    }


SEWING_OPS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
