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


@C("finished_length_cm shrinkage_bp:bp")
def knit_shrinkage_allowance(values: Values) -> CalcResult:
    """Knit length to produce so the washed panel meets finished size.

    Shrinkage is stated on the knitted length, so the allowance
    divides by the retained share rather than adding the same
    percentage to the finished length, which would undershoot.
    """
    finished = values.positive("finished_length_cm")
    shrink = values.bp_frac("shrinkage_bp")
    if shrink >= 1:
        raise out_of_range("shrinkage cannot reach the whole panel", field="shrinkage_bp")
    knit_length = finished / (1 - shrink)
    return "shrinkage_high" if shrink > Decimal("0.08") else "shrinkage_held", {
        "knit_length_cm": v.quantize(knit_length),
        "allowance_cm": v.quantize(knit_length - finished),
        "retained_pct": v.quantize((1 - shrink) * 100),
    }


@C("original_cm stretched_cm recovered_cm")
def knit_rib_recovery(values: Values) -> CalcResult:
    """Rib recovery share after a stated stretch and release.

    Recovery is the regained extension over the imposed extension;
    a rib that keeps most of its stretch bags at cuffs and hems
    however good the panel body looks off the machine.
    """
    original = values.positive("original_cm")
    stretched = values.positive("stretched_cm")
    recovered = values.positive("recovered_cm")
    if stretched <= original:
        raise out_of_range("stretched length must exceed original", field="stretched_cm")
    if recovered < original:
        raise out_of_range("recovered length cannot shrink below original", field="recovered_cm")
    imposed = stretched - original
    regained = stretched - recovered
    recovery = regained / imposed
    return "rib_baggy" if recovery < Decimal("0.85") else "rib_recovers", {
        "recovery_pct": v.quantize(recovery * 100),
        "residual_growth_cm": v.quantize(recovered - original),
        "stretch_pct": v.quantize(imposed * 100 / original),
    }


@C("total_loops:i machine_speed_spm:i efficiency_bp:bp")
def knit_stitch_time(values: Values) -> CalcResult:
    """Machine minutes for a loop count at speed and efficiency.

    Nameplate stitches per minute overstates a shift; dividing by
    the efficiency share states the minutes the panel really
    occupies the bed, which is what capacity planning consumes.
    """
    loops = values.positive_int("total_loops")
    speed = values.positive_int("machine_speed_spm")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0:
        raise out_of_range("efficiency must be positive", field="efficiency_bp")
    raw_minutes = Decimal(loops) / speed
    planned = raw_minutes / efficiency
    return "panel_slow" if planned > 60 else "panel_quick", {
        "raw_minutes": v.quantize(raw_minutes),
        "planned_minutes": v.quantize(planned),
        "panels_per_shift": v.quantize(Decimal(480) / planned),
    }


C.models(
    "stitch-length-strength|stitches_per_cm thread_strength_n seam_length_cm|"
    "density:positive:stitches_per_cm,thread_strength:positive:thread_strength_n,"
    "seam_length:positive:seam_length_cm|stitches=density * seam_length|dense_stitch "
    "standard_stitch density > 6|stitches_in_seam=ceil(stitches);"
    "thread_load_capacity_n=v.quantize(density * thread_strength);"
    "stitch_length_mm=v.quantize(Decimal(10) / density)|Seam strength from stitch density and "
    "single-thread strength.~More stitches share the load until needle holes weaken the cloth "
    "itself, the estimate counts thread breaks only, so it is the ceiling the fabric strength "
    "then has to survive.",
    "seam-grin-risk|seam_allowance_cm fabric_weight_gsm tension_bp:bp|"
    "allowance:positive:seam_allowance_cm,fabric_gsm:positive:fabric_weight_gsm,"
    "tension:bp_frac:tension_bp|grin_index=fabric_gsm / 100 * tension / allowance|grin_risk "
    "seam_closed grin_index > 2|grin_index=v.quantize(grin_index, '0.0001');"
    "allowance_mm=v.quantize(allowance * 10);tension_pct=v.quantize(tension * 100)|Seam grin "
    "exposure from allowance, cloth weight and tension.~Grin shows thread when the seam opens "
    "under load, narrow allowances on heavy cloth with high thread tension grin first, scored "
    "here as the allowance the seam can afford to lose.",
    "needle-heat-risk|speed_spm fabric_layers:i needle_size_nm|speed:positive:speed_spm,"
    "layer_count:positive_int:fabric_layers,needle_nm:positive:needle_size_nm|heat_index=speed "
    "* layer_count / (needle_nm * 100)|melt_risk cool_running heat_index > 12|"
    "heat_index=v.quantize(heat_index, '0.0001');stitches_per_second=v.quantize(speed / 60);"
    "layer_speed_product=v.quantize(speed * layer_count, '1')|Needle heating exposure from "
    "speed, layers and needle size.~Friction heat rises with speed and ply count and falls "
    "with a heavier needle's mass, synthetic cloth melts at the needle hole long before the "
    "thread breaks, so the index gates the speed.",
    "seam-pucker-index|stitches_per_cm thread_tension_cn fabric_gsm|"
    "pucker_density:positive:stitches_per_cm,pucker_tension:positive:thread_tension_cn,"
    "pucker_gsm:positive:fabric_gsm|pucker_index=pucker_density * pucker_tension / pucker_gsm|"
    "pucker_risk flat_seam pucker_index > 2|pucker_index=v.quantize(pucker_index, '0.0001');"
    "tension_per_gsm=v.quantize(pucker_tension / pucker_gsm, '0.0001');"
    "density_over_gsm=v.quantize(pucker_density * 100 / pucker_gsm)|Seam pucker exposure from "
    "density, tension and cloth weight.~Pucker is the cloth gathering along a tight stitch "
    "line, light cloth at high density and tension puckers first, and the index ranks settings "
    "before a trial seam is sewn and washed.",
    "bartack-density-strength|bartack_stitches:i thread_strength_n bartack_length_mm|"
    "stitch_count:positive_int:bartack_stitches,thread_strength:positive:thread_strength_n,"
    "bartack_length:positive:bartack_length_mm|holding=Decimal(stitch_count) * thread_strength "
    "* Decimal('0.7')|anchor_strong anchor_light holding >= 300|"
    "holding_strength_n=v.quantize(holding);stitches_per_mm=v.quantize(Decimal(stitch_count) / "
    "bartack_length);strength_per_mm_n=v.quantize(holding / bartack_length)|Bartack holding "
    "strength from stitch count and thread strength.~A bartack anchors pocket corners and belt "
    "loops, its strength is the stitches sharing the pull, discounted because the end stitches "
    "carry more than their share at failure.",
    "snap-pull-margin|snap_pull_n required_pull_n snaps:i|snap_pull:positive:snap_pull_n,"
    "required_pull:positive:required_pull_n,snap_count:positive_int:snaps|margin=snap_pull - "
    "required_pull|snap_weak snap_holds margin < 0|pull_margin_n=v.quantize(margin);"
    "margin_pct=v.quantize(margin * 100 / required_pull);"
    "garment_pull_total_n=v.quantize(snap_pull * snap_count)|Snap fastener pull margin against "
    "the buyer requirement.~Children's wear snaps must open under a stated force yet survive "
    "wear, the margin states how far the tested pull sits above the requirement across every "
    "snap on the garment.",
    "eyelet-spacing-load|eyelet_spacing_cm load_per_eyelet_n eyelets:i|"
    "eyelet_spacing:positive:eyelet_spacing_cm,load_each:positive:load_per_eyelet_n,"
    "eyelet_count:positive_int:eyelets|edge_length=eyelet_spacing * (eyelet_count - 1) if "
    "eyelet_count > 1 else Decimal(0)|tear_out_risk load_spread eyelet_spacing < 2|"
    "total_load_n=v.quantize(load_each * eyelet_count);edge_length_cm=v.quantize(edge_length);"
    "load_per_cm_n=v.quantize(load_each / eyelet_spacing)|Lacing load shared across eyelets at "
    "the stated spacing.~Eyelets tear out when spacing crowds the load into little cloth, "
    "total load and load per centimetre of edge state whether the spacing or the eyelet size "
    "is the weak point.",
    "knit-panel-stitch-count|courses_per_cm wales_per_cm panel_width_cm panel_length_cm|"
    "courses:positive:courses_per_cm,wales:positive:wales_per_cm,"
    "width_cm:positive:panel_width_cm,length_cm:positive:panel_length_cm|rows=courses * "
    "length_cm;needles=wales * width_cm;loops=rows * needles|panel_large panel_standard loops "
    "> 200000|course_rows=v.quantize(rows, '1');needle_wales=v.quantize(needles, '1');"
    "total_loops=v.quantize(loops, '1');loops_per_cm2=v.quantize(courses * wales)|Total loops "
    "in a knitted panel from course and wale density.~Course density times panel length is the "
    "row count and wale density times width the needle count, their product is the loop count "
    "every yarn and time estimate for the panel starts from.",
    "knit-yarn-consumption|total_loops:i loop_length_mm yarn_tex|"
    "loops:positive_int:total_loops,loop_mm:positive:loop_length_mm,tex:positive:yarn_tex|"
    "metres=Decimal(loops) * loop_mm / 1000;grams=metres * tex / 1000|yarn_heavy yarn_standard "
    "grams > 500|yarn_metres=v.quantize(metres, '0.1');yarn_grams=v.quantize(grams, '0.1');"
    "grams_per_thousand_loops=v.quantize(grams * 1000 / loops, '0.001')|Yarn metres and grams "
    "for a loop count at a stated loop length.~Loop length is the yarn in one stitch, times "
    "the loop count it is the panel's yarn length, and tex (grams per kilometre) turns length "
    "into the weight the store issues against.",
    "knit-panel-weight|panel_width_cm panel_length_cm gsm|width_cm:positive:panel_width_cm,"
    "length_cm:positive:panel_length_cm,gsm:positive:gsm|area_m2=width_cm * length_cm / 10000;"
    "grams=area_m2 * gsm|panel_heavy panel_light grams > 400|area_m2=v.quantize(area_m2, "
    "'0.0001');panel_grams=v.quantize(grams, '0.1');grams_per_metre_width=v.quantize(grams / "
    "(width_cm / 100), '0.1')|Panel weight from dimensions and fabric grams per square "
    "metre.~Area times GSM is the panel weight the linking and packing stages handle, stated "
    "per panel it checks the yarn issue against what actually came off the machine.",
    "knit-machine-needle-count|gauge:i bed_width_inches|gauge:positive_int:gauge,"
    "bed_inches:positive:bed_width_inches|pitch_mm=Decimal('25.4') / gauge;"
    "needles=Decimal(gauge) * bed_inches|fine_gauge coarse_gauge gauge >= 14|"
    "pitch_mm=v.quantize(pitch_mm, '0.001');needle_count=v.quantize(needles, '1');"
    "max_panel_cm=v.quantize(bed_inches * Decimal('2.54'), '0.1')|Needle pitch and count for a "
    "flat-bed gauge and bed width.~Gauge is needles per inch, so pitch is the inch divided by "
    "gauge, bed width times gauge is the needle count that caps panel width before fashioning "
    "marks are even considered.",
    "knit-linking-capacity|panels:i linking_minutes_each operators:i|"
    "panels:positive_int:panels,minutes_each:positive:linking_minutes_each,"
    "operators:positive_int:operators|total_minutes=Decimal(panels) * minutes_each;"
    "elapsed=total_minutes / operators|linking_bottleneck linking_held elapsed > 480|"
    "total_linking_minutes=v.quantize(total_minutes, '0.1');elapsed_minutes=v.quantize(elapsed,"
    " '0.1');panels_per_operator=v.quantize(Decimal(panels) / operators)|Linking hours and "
    "elapsed shift share for a panel batch.~Linking is hand-paced work after the machine, "
    "total minutes over operators is elapsed time, and against a shift it states whether "
    "linking or knitting gates the order.",
)

SEWING_OPS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
