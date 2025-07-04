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
from stitchledger.engine import Calc, CalcResult, Values, ceil, floor, grouped, pct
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


@C("courses_per_cm wales_per_cm panel_width_cm panel_length_cm")
def knit_panel_stitch_count(values: Values) -> CalcResult:
    """Total loops in a knitted panel from course and wale density.

    Course density times panel length is the row count and wale
    density times width the needle count; their product is the loop
    count every yarn and time estimate for the panel starts from.
    """
    courses = values.positive("courses_per_cm")
    wales = values.positive("wales_per_cm")
    width_cm = values.positive("panel_width_cm")
    length_cm = values.positive("panel_length_cm")
    rows = courses * length_cm
    needles = wales * width_cm
    loops = rows * needles
    return "panel_large" if loops > 200000 else "panel_standard", {
        "course_rows": v.quantize(rows, "1"),
        "needle_wales": v.quantize(needles, "1"),
        "total_loops": v.quantize(loops, "1"),
        "loops_per_cm2": v.quantize(courses * wales),
    }


@C("total_loops:i loop_length_mm yarn_tex")
def knit_yarn_consumption(values: Values) -> CalcResult:
    """Yarn metres and grams for a loop count at a stated loop length.

    Loop length is the yarn in one stitch; times the loop count it
    is the panel's yarn length, and tex (grams per kilometre) turns
    length into the weight the store issues against.
    """
    loops = values.positive_int("total_loops")
    loop_mm = values.positive("loop_length_mm")
    tex = values.positive("yarn_tex")
    metres = Decimal(loops) * loop_mm / 1000
    grams = metres * tex / 1000
    return "yarn_heavy" if grams > 500 else "yarn_standard", {
        "yarn_metres": v.quantize(metres, "0.1"),
        "yarn_grams": v.quantize(grams, "0.1"),
        "grams_per_thousand_loops": v.quantize(grams * 1000 / loops, "0.001"),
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


@C("panel_width_cm panel_length_cm gsm")
def knit_panel_weight(values: Values) -> CalcResult:
    """Panel weight from dimensions and fabric grams per square metre.

    Area times GSM is the panel weight the linking and packing
    stages handle; stated per panel it checks the yarn issue
    against what actually came off the machine.
    """
    width_cm = values.positive("panel_width_cm")
    length_cm = values.positive("panel_length_cm")
    gsm = values.positive("gsm")
    area_m2 = width_cm * length_cm / 10000
    grams = area_m2 * gsm
    return "panel_heavy" if grams > 400 else "panel_light", {
        "area_m2": v.quantize(area_m2, "0.0001"),
        "panel_grams": v.quantize(grams, "0.1"),
        "grams_per_metre_width": v.quantize(grams / (width_cm / 100), "0.1"),
    }


@C("gauge:i bed_width_inches")
def knit_machine_needle_count(values: Values) -> CalcResult:
    """Needle pitch and count for a flat-bed gauge and bed width.

    Gauge is needles per inch, so pitch is the inch divided by
    gauge; bed width times gauge is the needle count that caps
    panel width before fashioning marks are even considered.
    """
    gauge = values.positive_int("gauge")
    bed_inches = values.positive("bed_width_inches")
    pitch_mm = Decimal("25.4") / gauge
    needles = Decimal(gauge) * bed_inches
    return "fine_gauge" if gauge >= 14 else "coarse_gauge", {
        "pitch_mm": v.quantize(pitch_mm, "0.001"),
        "needle_count": v.quantize(needles, "1"),
        "max_panel_cm": v.quantize(bed_inches * Decimal("2.54"), "0.1"),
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


@C("panels:i linking_minutes_each operators:i")
def knit_linking_capacity(values: Values) -> CalcResult:
    """Linking hours and elapsed shift share for a panel batch.

    Linking is hand-paced work after the machine; total minutes
    over operators is elapsed time, and against a shift it states
    whether linking or knitting gates the order.
    """
    panels = values.positive_int("panels")
    minutes_each = values.positive("linking_minutes_each")
    operators = values.positive_int("operators")
    total_minutes = Decimal(panels) * minutes_each
    elapsed = total_minutes / operators
    return "linking_bottleneck" if elapsed > 480 else "linking_held", {
        "total_linking_minutes": v.quantize(total_minutes, "0.1"),
        "elapsed_minutes": v.quantize(elapsed, "0.1"),
        "panels_per_operator": v.quantize(Decimal(panels) / operators),
    }


@C("denier:i filaments:i")
def hosiery_denier_per_filament(values: Values) -> CalcResult:
    """Denier per filament from yarn denier and filament count."""
    denier = values.positive_int("denier")
    filaments = values.positive_int("filaments")
    dpf = Decimal(denier) / filaments
    return "microfibre" if dpf < 1 else "standard_filament", {
        "denier_per_filament": v.quantize(dpf, "0.001")
    }


@C("courses:i machine_speed_rpm:i feeders:i")
def hosiery_knit_time(values: Values) -> CalcResult:
    """Knitting minutes from courses, machine speed and feeder count."""
    courses = values.positive_int("courses")
    speed = values.positive_int("machine_speed_rpm")
    feeders = values.positive_int("feeders")
    minutes = Decimal(courses) / (speed * feeders)
    return "knit_fast" if minutes <= 3 else "knit_slow", {
        "minutes_per_sock": v.quantize(minutes, "0.01"),
        "pairs_per_hour": v.quantize(Decimal(30) / minutes, "0.1"),
    }


@C("leg_length_cm foot_length_cm size_step_cm")
def hosiery_size_grading(values: Values) -> CalcResult:
    """Leg-to-foot proportion against the grading step."""
    leg = values.positive("leg_length_cm")
    foot = values.positive("foot_length_cm")
    step = values.positive("size_step_cm")
    return "proportion_standard" if leg >= foot else "proportion_short_leg", {
        "leg_foot_ratio": v.quantize(leg / foot, "0.001"),
        "size_step_cm": v.quantize(step, "0.1"),
    }


@C("elastic_power_cn required_cn")
def hosiery_welt_grip(values: Values) -> CalcResult:
    """Welt elastic power against the stay-up requirement."""
    power = values.positive("elastic_power_cn")
    required = values.positive("required_cn")
    return "welt_holds" if power >= required else "welt_slips", {
        "margin_cn": v.quantize(power - required, "0.1")
    }


@C("toe_seam_mm thickness_limit_mm")
def hosiery_toe_seam(values: Values) -> CalcResult:
    """Toe seam thickness against the comfort limit."""
    seam = values.positive("toe_seam_mm")
    limit = values.positive("thickness_limit_mm")
    return "toe_flat" if seam <= limit else "toe_ridge", {
        "margin_mm": v.quantize(limit - seam, "0.01")
    }


@C("boarded_length_cm spec_length_cm tolerance_cm")
def hosiery_boarding_length(values: Values) -> CalcResult:
    """Boarded leg length against specification within tolerance."""
    boarded = values.positive("boarded_length_cm")
    spec = values.positive("spec_length_cm")
    tolerance = values.positive("tolerance_cm")
    return "boarding_held" if abs(boarded - spec) <= tolerance else "boarding_off", {
        "deviation_cm": v.quantize(boarded - spec, "0.1")
    }


@C("pairs:i dye_liquor_litres_per_pair")
def hosiery_dye_liquor(values: Values) -> CalcResult:
    """Dye liquor volume for the pair count at the stated ratio."""
    pairs = values.positive_int("pairs")
    per_pair = values.positive("dye_liquor_litres_per_pair")
    total = per_pair * pairs
    return "dye_bulk" if total > 1000 else "dye_standard", {
        "total_litres": v.quantize(total, "0.1")
    }


@C("defects:i inspected_pairs:i limit_bp:bp")
def hosiery_defect_rate(values: Values) -> CalcResult:
    """Knitting defect rate against the hosiery quality limit."""
    defects = values.nonnegative_int("defects")
    inspected = values.positive_int("inspected_pairs")
    limit = values.integer("limit_bp")
    rate_bp = defects * 10000 // inspected
    return "hosiery_held" if rate_bp <= limit else "hosiery_rejected", {
        "defect_rate_bp": rate_bp,
        "margin_bp": limit - rate_bp,
    }


@C("fabric_gsm:i tog_rating")
def sleepwear_warmth_weight(values: Values) -> CalcResult:
    """Sleepwear warmth tog per fabric weight."""
    gsm = values.positive_int("fabric_gsm")
    tog = values.decimal("tog_rating")
    return "sleep_warm" if tog >= 2 else "sleep_light", {
        "tog_per_100gsm": v.quantize(tog * 100 / gsm, "0.01")
    }


@C("waistband_pressure_cn limit_cn")
def sleepwear_waistband_pressure(values: Values) -> CalcResult:
    """Pyjama waistband pressure against the comfort limit."""
    pressure = values.positive("waistband_pressure_cn")
    limit = values.positive("limit_cn")
    return "waistband_comfortable" if pressure <= limit else "waistband_tight", {
        "margin_cn": v.quantize(limit - pressure, "0.1")
    }


@C("button_spacing_cm placket_length_cm")
def sleepwear_button_spacing(values: Values) -> CalcResult:
    """Buttons required along the pyjama placket at stated spacing."""
    spacing = values.positive("button_spacing_cm")
    placket = values.positive("placket_length_cm")
    buttons = int(placket / spacing) + 1
    return "buttons_dense" if spacing < 8 else "buttons_standard", {"buttons": buttons}


@C("piping_metres garment_metres")
def sleepwear_piping_share(values: Values) -> CalcResult:
    """Piping metres as a share of garment fabric metres."""
    piping = values.decimal("piping_metres")
    garment = values.positive("garment_metres")
    return "piping_trimmed" if piping > 0 else "piping_plain", {
        "piping_share_pct": pct(piping, garment)
    }


@C("cuff_rib_cm sleeve_length_cm")
def sleepwear_cuff_rib(values: Values) -> CalcResult:
    """Rib cuff share of sleeve length."""
    rib = values.positive("cuff_rib_cm")
    sleeve = values.positive("sleeve_length_cm")
    return "cuff_long" if rib >= 8 else "cuff_standard", {"rib_share_pct": pct(rib, sleeve)}


@C("drawcord_length_cm waist_cm")
def sleepwear_drawcord(values: Values) -> CalcResult:
    """Drawcord tails beyond waist circumference, per side."""
    cord = values.positive("drawcord_length_cm")
    waist = values.positive("waist_cm")
    tail = (cord - waist) / 2
    return "cord_tails_long" if tail >= 15 else "cord_tails_short", {
        "tail_cm": v.quantize(tail, "0.1")
    }


@C("flame_spread_seconds:i required_seconds:i")
def sleepwear_flame_spread(values: Values) -> CalcResult:
    """Flame spread time against the sleepwear requirement."""
    seconds = values.positive_int("flame_spread_seconds")
    required = values.positive_int("required_seconds")
    return "flame_held" if seconds >= required else "flame_fast", {
        "margin_seconds": seconds - required
    }


@C("set_pieces:i garments:i")
def sleepwear_set_completeness(values: Values) -> CalcResult:
    """Pieces per sleepwear set across the garment count."""
    pieces = values.positive_int("set_pieces")
    garments = values.positive_int("garments")
    return "set_complete" if garments % pieces == 0 else "set_incomplete", {
        "sets": garments // pieces,
        "remainder": garments % pieces,
    }


@C("tutu_layers:i layer_length_cm")
def dance_tutu_layers(values: Values) -> CalcResult:
    """Tutu layer count and total tulle length."""
    layers = values.positive_int("tutu_layers")
    length = values.positive("layer_length_cm")
    return "tutu_full" if layers >= 8 else "tutu_light", {
        "total_tulle_cm": v.quantize(length * layers, "0.1")
    }


@C("leotard_stretch_bp:bp required_bp:bp")
def dance_leotard_stretch(values: Values) -> CalcResult:
    """Leotard fabric stretch against movement requirement."""
    stretch = values.integer("leotard_stretch_bp")
    required = values.integer("required_bp")
    return "stretch_held" if stretch >= required else "stretch_restricts", {
        "margin_bp": stretch - required
    }


@C("pointe_ribbon_cm ankle_cm wraps:i")
def dance_pointe_ribbon(values: Values) -> CalcResult:
    """Pointe shoe ribbon tails after ankle wraps."""
    ribbon = values.positive("pointe_ribbon_cm")
    ankle = values.positive("ankle_cm")
    wraps = values.positive_int("wraps")
    tail = (ribbon - ankle * wraps) / 2
    return "ribbon_tails_long" if tail >= 10 else "ribbon_tails_short", {
        "tail_cm": v.quantize(tail, "0.1")
    }


@C("skirt_sweep_cm waist_cm")
def dance_skirt_sweep(values: Values) -> CalcResult:
    """Dance skirt hem sweep flare beyond waist."""
    sweep = values.positive("skirt_sweep_cm")
    waist = values.positive("waist_cm")
    return "skirt_flared" if sweep >= waist * 3 else "skirt_straight", {
        "sweep_ratio": v.quantize(sweep / waist, "0.001")
    }


@C("warmup_weight_g body_weight_kg")
def dance_warmup_weight(values: Values) -> CalcResult:
    """Warm-up garment weight share of body weight."""
    garment = values.positive("warmup_weight_g")
    body = values.positive("body_weight_kg")
    share = pct(garment, body * 1000)
    return "warmup_heavy" if share > 2 else "warmup_light", {"share_pct": share}


@C("tights_denier:i required_denier:i")
def dance_tights_denier(values: Values) -> CalcResult:
    """Dance tights denier against durability requirement."""
    denier = values.positive_int("tights_denier")
    required = values.positive_int("required_denier")
    return "tights_durable" if denier >= required else "tights_fragile", {
        "margin_denier": denier - required
    }


@C("costume_change_seconds:i allowed_seconds:i")
def dance_quick_change(values: Values) -> CalcResult:
    """Quick-change time against the allowed interval."""
    seconds = values.positive_int("costume_change_seconds")
    allowed = values.positive_int("allowed_seconds")
    return "change_made" if seconds <= allowed else "change_missed", {
        "margin_seconds": allowed - seconds
    }


@C("seam_strain_bp:bp limit_bp:bp")
def dance_seam_strain(values: Values) -> CalcResult:
    """Costume seam strain at full extension against limit."""
    strain = values.integer("seam_strain_bp")
    limit = values.integer("limit_bp")
    return "seam_holds" if strain <= limit else "seam_strains", {"margin_bp": limit - strain}


SEWING_OPS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
