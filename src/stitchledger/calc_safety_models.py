"""Safety arithmetic: injury frequency and severity, near-miss reporting, evacuation
margin, audit-finding closure."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("lost_time_injuries:i hours_worked:i benchmark_rate=5")
def injury_frequency_rate(values: Values) -> CalcResult:
    """Lost-time injury frequency rate per million hours worked.

    LTIFR normalises injuries by exposure hours so factories of
    different sizes compare honestly. The stated benchmark is a
    parameter because buyer codes and insurers set different bars.
    """
    injuries = values.nonnegative_int("lost_time_injuries")
    hours = values.positive_int("hours_worked")
    benchmark = values.positive("benchmark_rate")
    rate = Decimal(injuries) * 1_000_000 / hours
    return "within_benchmark" if rate <= benchmark else "above_benchmark", {
        "ltifr_per_million_hours": v.quantize(rate),
        "benchmark_rate": v.quantize(benchmark),
        "injuries_at_benchmark": v.quantize(benchmark * hours / 1_000_000),
        "excess_injuries": v.quantize(
            max(Decimal(injuries) - benchmark * hours / 1_000_000, Decimal(0))
        ),
        "hours_per_injury": v.quantize(Decimal(hours) / injuries) if injuries else None,
    }


@C("days_lost:i hours_worked:i lost_time_injuries:i")
def injury_severity_rate(values: Values) -> CalcResult:
    """Days lost per million hours and average days per injury.

    Frequency counts events; severity counts consequence. A low
    frequency with long absences is a different safety problem from
    frequent minor injuries, and the average days per injury states
    which.
    """
    days = values.nonnegative_int("days_lost")
    hours = values.positive_int("hours_worked")
    injuries = values.nonnegative_int("lost_time_injuries")
    if injuries == 0 and days > 0:
        raise out_of_range("days_lost without lost-time injuries is inconsistent")
    rate = Decimal(days) * 1_000_000 / hours
    average = Decimal(days) / injuries if injuries else Decimal(0)
    return "severe" if average >= 30 else "moderate" if average >= 7 else "minor", {
        "severity_rate_per_million_hours": v.quantize(rate),
        "avg_days_per_injury": v.quantize(average),
        "days_lost": days,
        "lost_time_injuries": injuries,
    }


@C("near_misses:i lost_time_injuries:i target_ratio=10")
def near_miss_reporting_ratio(values: Values) -> CalcResult:
    """Near-miss reports per lost-time injury against a target ratio.

    A healthy reporting culture surfaces many near misses for each
    injury. A ratio near zero usually means silence, not safety, so
    under-reporting is named as its own verdict.
    """
    near = values.nonnegative_int("near_misses")
    injuries = values.nonnegative_int("lost_time_injuries")
    target = values.positive("target_ratio")
    ratio = Decimal(near) / injuries if injuries else None
    return (
        "no_injuries_reported"
        if injuries == 0
        else "reporting_healthy"
        if ratio is not None and ratio >= target
        else "under_reporting"
    ), {
        "near_misses_per_injury": v.quantize(ratio) if ratio is not None else None,
        "target_ratio": v.quantize(target),
        "near_misses_needed_for_target": max(ceil(target * injuries) - near, 0) if injuries else 0,
    }


@C("occupants:i evacuation_minutes target_minutes=3 exit_width_m")
def fire_drill_evacuation_margin(values: Values) -> CalcResult:
    """Evacuation time against target, with flow per metre of exit.

    Drill time is the outcome; occupants per metre of exit width
    states whether a slow drill is a behaviour problem or a building
    problem. Margin is signed so an overrun is never rounded away.
    """
    occupants = values.positive_int("occupants")
    minutes = values.positive("evacuation_minutes")
    target = values.positive("target_minutes")
    width = values.positive("exit_width_m")
    margin = target - minutes
    return "within_target" if minutes <= target else "evacuation_overrun", {
        "evacuation_minutes": v.quantize(minutes),
        "target_minutes": v.quantize(target),
        "margin_minutes": v.quantize(margin),
        "occupants_per_exit_metre": v.quantize(Decimal(occupants) / width),
        "flow_occupants_per_minute": v.quantize(Decimal(occupants) / minutes),
        "required_flow_per_minute": v.quantize(Decimal(occupants) / target),
    }


@C("findings:i closed:i closed_on_time:i overdue_critical:i")
def audit_finding_closure_rate(values: Values) -> CalcResult:
    """Audit finding closure, on-time share and critical overdues.

    Closure rate alone rewards closing easy findings. On-time share
    and overdue criticals are reported beside it, and any overdue
    critical fails the verdict however high closure runs.
    """
    findings = values.positive_int("findings")
    closed = values.nonnegative_int("closed")
    on_time = values.nonnegative_int("closed_on_time")
    overdue_critical = values.nonnegative_int("overdue_critical")
    if closed > findings or on_time > closed or overdue_critical > findings - closed:
        raise out_of_range("closure counts must nest inside findings")
    closure = pct(Decimal(closed), Decimal(findings))
    return (
        "critical_overdue"
        if overdue_critical
        else "closure_healthy"
        if closure >= 90
        else "closure_lagging"
    ), {
        "open_findings": findings - closed,
        "closure_rate_pct": closure,
        "on_time_pct": pct(Decimal(on_time), Decimal(closed)) if closed else Decimal(0),
        "late_closures": closed - on_time,
        "overdue_critical": overdue_critical,
    }


@C("reflective_area_m2 background_area_m2 required_reflective_m2")
def hivis_reflective_coverage(values: Values) -> CalcResult:
    """Reflective and background material areas against the class requirement."""
    reflective = values.positive("reflective_area_m2")
    background = values.positive("background_area_m2")
    required = values.positive("required_reflective_m2")

    return "hivis_covered" if reflective >= required else "hivis_short", {
        "reflective_margin_m2": v.quantize(reflective - required, "0.01"),
        "reflective_share_pct": pct(reflective, reflective + background),
    }


@C("arc_rating_cal_cm2 incident_energy_cal_cm2")
def arc_flash_margin(values: Values) -> CalcResult:
    """Garment arc rating against calculated incident energy at working distance."""
    rating = values.positive("arc_rating_cal_cm2")
    incident = values.positive("incident_energy_cal_cm2")

    return "arc_protected" if rating >= incident else "arc_underrated", {
        "margin_cal_cm2": v.quantize(rating - incident, "0.1"),
        "headroom_pct": pct(rating - incident, incident),
    }


@C("char_length_mm limit_mm afterflame_seconds:i")
def flame_char_assessment(values: Values) -> CalcResult:
    """Char length and afterflame against the flame-spread limit."""
    char = values.decimal("char_length_mm")
    limit = values.positive("limit_mm")
    afterflame = values.nonnegative_int("afterflame_seconds")

    return "flame_held" if char <= limit and afterflame <= 2 else "flame_failed", {
        "char_margin_mm": v.quantize(limit - char, "0.1"),
        "afterflame_seconds": afterflame,
    }


@C("abrasion_cycles:i required_cycles:i mass_loss_mg")
def abrasion_endurance(values: Values) -> CalcResult:
    """Abrasion cycles survived against requirement, with mass loss rate."""
    cycles = values.positive_int("abrasion_cycles")
    required = values.positive_int("required_cycles")
    loss = values.decimal("mass_loss_mg")

    return "abrasion_held" if cycles >= required else "abrasion_worn", {
        "cycle_margin": cycles - required,
        "loss_per_1000_cycles_mg": v.quantize(loss * 1000 / cycles, "0.01"),
    }


@C("tear_force_n required_force_n specimen_width_mm")
def tear_strength_margin(values: Values) -> CalcResult:
    """Tear force against requirement, normalised per specimen width."""
    force = values.positive("tear_force_n")
    required = values.positive("required_force_n")
    width = values.positive("specimen_width_mm")

    return "tear_held" if force >= required else "tear_weak", {
        "margin_n": v.quantize(force - required, "0.1"),
        "force_per_mm": v.quantize(force / width, "0.01"),
    }


@C("breakthrough_minutes:i required_minutes:i permeation_rate")
def chemical_breakthrough(values: Values) -> CalcResult:
    """Chemical breakthrough time against requirement at the permeation rate."""
    breakthrough = values.positive_int("breakthrough_minutes")
    required = values.positive_int("required_minutes")
    rate = values.decimal("permeation_rate")

    return "chemical_held" if breakthrough >= required else "chemical_breached", {
        "margin_minutes": breakthrough - required,
        "permeation_rate": v.quantize(rate, "0.001"),
    }


@C("cut_force_n level_threshold_n")
def cut_resistance_level(values: Values) -> CalcResult:
    """Cut force against the next protection-level threshold."""
    force = values.positive("cut_force_n")
    threshold = values.positive("level_threshold_n")

    return "cut_level_held" if force >= threshold else "cut_level_short", {
        "margin_n": v.quantize(force - threshold, "0.1"),
        "level_ratio": v.quantize(force / threshold, "0.001"),
    }


@C("resistivity_log10_ohm limit_log10_ohm")
def antistatic_resistivity(values: Values) -> CalcResult:
    """Surface resistivity against the electrostatic-dissipative limit."""
    resistivity = values.positive("resistivity_log10_ohm")
    limit = values.positive("limit_log10_ohm")

    return "antistatic_held" if resistivity <= limit else "antistatic_failed", {
        "decades_below_limit": v.quantize(limit - resistivity, "0.01")
    }


@C("cut_force_n required_force_n")
def glove_cut_resistance(values: Values) -> CalcResult:
    """Glove cut resistance force against the protection level."""
    force = values.positive("cut_force_n")
    required = values.positive("required_force_n")
    return "glove_cut_held" if force >= required else "glove_cut_short", {
        "margin_n": v.quantize(force - required, "0.1"),
        "level_ratio": v.quantize(force / required, "0.001"),
    }


@C("dexterity_pin_mm required_pin_mm")
def glove_dexterity(values: Values) -> CalcResult:
    """Smallest pin picked up against the dexterity requirement."""
    pin = values.positive("dexterity_pin_mm")
    required = values.positive("required_pin_mm")
    return "dexterity_held" if pin <= required else "dexterity_clumsy", {
        "margin_mm": v.quantize(required - pin, "0.01")
    }


@C("grip_force_n dry_force_n")
def glove_wet_grip(values: Values) -> CalcResult:
    """Wet grip force retained against dry grip."""
    wet = values.decimal("grip_force_n")
    dry = values.positive("dry_force_n")
    retained = pct(wet, dry)
    return "grip_retained" if retained >= 70 else "grip_slips_wet", {"retained_pct": retained}


@C("cuff_length_cm wrist_to_elbow_cm")
def glove_cuff_coverage(values: Values) -> CalcResult:
    """Gauntlet cuff coverage of the forearm."""
    cuff = values.positive("cuff_length_cm")
    forearm = values.positive("wrist_to_elbow_cm")
    return "cuff_gauntlet" if cuff >= forearm / 2 else "cuff_wrist", {
        "coverage_pct": pct(cuff, forearm)
    }


@C("toe_cap_force_kn required_kn")
def footwear_toe_cap(values: Values) -> CalcResult:
    """Safety toe cap impact resistance against the requirement."""
    force = values.positive("toe_cap_force_kn")
    required = values.positive("required_kn")
    return "toe_cap_held" if force >= required else "toe_cap_weak", {
        "margin_kn": v.quantize(force - required, "0.1")
    }


@C("sole_thickness_mm puncture_force_n required_force_n")
def footwear_puncture_resistance(values: Values) -> CalcResult:
    """Midsole puncture force at the stated sole thickness."""
    thickness = values.positive("sole_thickness_mm")
    force = values.positive("puncture_force_n")
    required = values.positive("required_force_n")
    return "puncture_held" if force >= required else "puncture_risk", {
        "margin_n": v.quantize(force - required, "0.1"),
        "force_per_mm": v.quantize(force / thickness, "0.1"),
    }


@C("slip_coefficient required_coefficient")
def footwear_slip_resistance(values: Values) -> CalcResult:
    """Sole slip coefficient against the flooring requirement."""
    slip = values.decimal("slip_coefficient")
    required = values.positive("required_coefficient")
    return "slip_held" if slip >= required else "slip_risk", {
        "margin": v.quantize(slip - required, "0.001")
    }


@C("boot_height_cm ankle_height_cm")
def footwear_ankle_support(values: Values) -> CalcResult:
    """Boot shaft height above the ankle bone."""
    boot = values.positive("boot_height_cm")
    ankle = values.positive("ankle_height_cm")
    return "ankle_supported" if boot > ankle else "ankle_exposed", {
        "margin_cm": v.quantize(boot - ankle, "0.1")
    }


@C("gi_weight_gsm:i required_gsm:i")
def martial_gi_weight(values: Values) -> CalcResult:
    """Gi fabric weight against the competition requirement."""
    gsm = values.positive_int("gi_weight_gsm")
    required = values.positive_int("required_gsm")
    return "gi_competition" if gsm >= required else "gi_training", {"margin_gsm": gsm - required}


@C("belt_length_cm waist_cm wraps:i")
def martial_belt_length(values: Values) -> CalcResult:
    """Belt tails after waist wraps."""
    belt = values.positive("belt_length_cm")
    waist = values.positive("waist_cm")
    wraps = values.positive_int("wraps")
    tail = (belt - waist * wraps) / 2
    return "belt_tails_long" if tail >= 25 else "belt_tails_short", {
        "tail_cm": v.quantize(tail, "0.1")
    }


@C("glove_weight_oz required_oz")
def martial_glove_weight(values: Values) -> CalcResult:
    """Sparring glove weight against the class requirement."""
    weight = values.positive("glove_weight_oz")
    required = values.positive("required_oz")
    return "glove_class_held" if weight >= required else "glove_light", {
        "margin_oz": v.quantize(weight - required, "0.1")
    }


@C("shin_guard_length_cm shin_cm")
def martial_shin_guard(values: Values) -> CalcResult:
    """Shin guard coverage of the shin bone."""
    guard = values.positive("shin_guard_length_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if guard >= shin else "shin_exposed", {"coverage_pct": pct(guard, shin)}


@C("mouthguard_thickness_mm required_mm")
def martial_mouthguard(values: Values) -> CalcResult:
    """Mouthguard thickness against impact requirement."""
    thickness = values.positive("mouthguard_thickness_mm")
    required = values.positive("required_mm")
    return "mouthguard_held" if thickness >= required else "mouthguard_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("headguard_coverage_bp:bp required_bp:bp")
def martial_headguard(values: Values) -> CalcResult:
    """Headguard coverage share against the requirement."""
    coverage = values.integer("headguard_coverage_bp")
    required = values.integer("required_bp")
    return "headguard_held" if coverage >= required else "headguard_gap", {
        "margin_bp": coverage - required
    }


@C("trouser_stretch_bp:bp required_bp:bp")
def martial_trouser_stretch(values: Values) -> CalcResult:
    """Martial trouser stretch against high-kick requirement."""
    stretch = values.integer("trouser_stretch_bp")
    required = values.integer("required_bp")
    return "kick_free" if stretch >= required else "kick_restricted", {
        "margin_bp": stretch - required
    }


@C("rashguard_compression_bp:bp required_bp:bp")
def martial_rashguard(values: Values) -> CalcResult:
    """Rashguard compression against grappling requirement."""
    compression = values.integer("rashguard_compression_bp")
    required = values.integer("required_bp")
    return "rashguard_held" if compression >= required else "rashguard_loose", {
        "margin_bp": compression - required
    }


@C("blaze_orange_bp:bp required_bp:bp")
def hunting_blaze_orange(values: Values) -> CalcResult:
    """Blaze orange coverage share against visibility requirement."""
    coverage = values.integer("blaze_orange_bp")
    required = values.integer("required_bp")
    return "visible_held" if coverage >= required else "visible_low", {
        "margin_bp": coverage - required
    }


@C("camo_pattern_scale_cm distance_m")
def hunting_camo_scale(values: Values) -> CalcResult:
    """Camouflage pattern scale against engagement distance."""
    scale = values.positive("camo_pattern_scale_cm")
    distance = values.positive("distance_m")
    return "camo_macro" if scale >= 10 else "camo_micro", {
        "scale_per_metre": v.quantize(scale / distance, "0.001")
    }


@C("boot_insulation_gsm:i temperature_c:s")
def hunting_boot_insulation(values: Values) -> CalcResult:
    """Hunting boot insulation against temperature class."""
    gsm = values.positive_int("boot_insulation_gsm")
    temp = values.decimal("temperature_c")
    return "boots_warm" if gsm >= 400 or temp >= 0 else "boots_cold", {"gsm": gsm}


@C("jacket_pocket_count:i shells:i")
def hunting_shell_pockets(values: Values) -> CalcResult:
    """Shell pocket provision against shells carried."""
    pockets = values.positive_int("jacket_pocket_count")
    shells = values.positive_int("shells")
    return "shells_carried" if pockets * 10 >= shells else "shells_short", {
        "shells_per_pocket": v.quantize(Decimal(shells) / pockets, "0.01")
    }


@C("scent_control_bp:bp required_bp:bp")
def hunting_scent_control(values: Values) -> CalcResult:
    """Scent control treatment share against requirement."""
    control = values.integer("scent_control_bp")
    required = values.integer("required_bp")
    return "scent_held" if control >= required else "scent_detectable", {
        "margin_bp": control - required
    }


@C("glove_trigger_finger_mm required_mm")
def hunting_trigger_glove(values: Values) -> CalcResult:
    """Trigger finger glove thickness against feel requirement."""
    thickness = values.positive("glove_trigger_finger_mm")
    required = values.positive("required_mm")
    return "trigger_feel_held" if thickness <= required else "trigger_numb", {
        "margin_mm": v.quantize(required - thickness, "0.01")
    }


@C("pack_volume_litres load_kg")
def hunting_pack_load(values: Values) -> CalcResult:
    """Hunting pack load density against carry comfort."""
    volume = values.positive("pack_volume_litres")
    load = values.positive("load_kg")
    return "pack_heavy" if load > 15 else "pack_standard", {
        "kg_per_litre": v.quantize(load / volume, "0.001")
    }


@C("quiet_fabric_db limit_db")
def hunting_quiet_fabric(values: Values) -> CalcResult:
    """Fabric noise level against quiet requirement."""
    noise = values.decimal("quiet_fabric_db")
    limit = values.positive("limit_db")
    return "fabric_quiet" if noise <= limit else "fabric_noisy", {
        "margin_db": v.quantize(limit - noise, "0.1")
    }


@C("glove_weight_oz required_oz")
def boxing_glove_weight(values: Values) -> CalcResult:
    """Boxing glove weight against the bout requirement."""
    weight = values.positive("glove_weight_oz")
    required = values.positive("required_oz")
    return "glove_class_held" if weight >= required else "glove_light", {
        "margin_oz": v.quantize(weight - required, "0.1")
    }


@C("hand_wrap_length_m hand_circumference_cm")
def boxing_hand_wrap(values: Values) -> CalcResult:
    """Hand wrap length in wraps around the hand."""
    wrap = values.positive("hand_wrap_length_m")
    hand = values.positive("hand_circumference_cm")
    wraps = wrap * 100 / hand
    return "wrap_ample" if wraps >= 20 else "wrap_short", {"wraps": v.quantize(wraps, "0.1")}


@C("headguard_coverage_bp:bp required_bp:bp")
def boxing_headguard(values: Values) -> CalcResult:
    """Headguard coverage share against sparring requirement."""
    coverage = values.integer("headguard_coverage_bp")
    required = values.integer("required_bp")
    return "headguard_held" if coverage >= required else "headguard_gap", {
        "margin_bp": coverage - required
    }


@C("mouthguard_thickness_mm required_mm")
def boxing_mouthguard(values: Values) -> CalcResult:
    """Mouthguard thickness against impact requirement."""
    thickness = values.positive("mouthguard_thickness_mm")
    required = values.positive("required_mm")
    return "mouthguard_held" if thickness >= required else "mouthguard_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("shorts_length_cm thigh_cm")
def boxing_shorts_length(values: Values) -> CalcResult:
    """Boxing shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("boot_height_cm ankle_cm")
def boxing_boot_height(values: Values) -> CalcResult:
    """Boxing boot height above the ankle."""
    boot = values.positive("boot_height_cm")
    ankle = values.positive("ankle_cm")
    return "ankle_supported" if boot > ankle else "ankle_exposed", {
        "margin_cm": v.quantize(boot - ankle, "0.1")
    }


@C("robe_length_cm torso_cm")
def boxing_robe_length(values: Values) -> CalcResult:
    """Ring robe length share of torso."""
    robe = values.positive("robe_length_cm")
    torso = values.positive("torso_cm")
    return "robe_long" if robe >= torso * Decimal("1.5") else "robe_short", {
        "robe_share_pct": pct(robe, torso)
    }


@C("groin_guard_coverage_bp:bp required_bp:bp")
def boxing_groin_guard(values: Values) -> CalcResult:
    """Groin guard coverage share against requirement."""
    coverage = values.integer("groin_guard_coverage_bp")
    required = values.integer("required_bp")
    return "guard_held" if coverage >= required else "guard_gap", {"margin_bp": coverage - required}


@C("helmet_grille_gap_mm ball_diameter_mm")
def cricket_helmet_grille(values: Values) -> CalcResult:
    """Helmet grille gap against ball diameter exclusion."""
    gap = values.positive("helmet_grille_gap_mm")
    ball = values.positive("ball_diameter_mm")
    return "ball_excluded" if gap < ball else "ball_enters", {"gap_share_pct": pct(gap, ball)}


@C("pad_length_cm shin_cm")
def cricket_pad_length(values: Values) -> CalcResult:
    """Batting pad length coverage of the shin."""
    pad = values.positive("pad_length_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if pad >= shin else "shin_exposed", {"coverage_pct": pct(pad, shin)}


@C("glove_padding_mm required_mm")
def cricket_glove_padding(values: Values) -> CalcResult:
    """Batting glove padding against impact requirement."""
    padding = values.positive("glove_padding_mm")
    required = values.positive("required_mm")
    return "padding_held" if padding >= required else "padding_thin", {
        "margin_mm": v.quantize(padding - required, "0.01")
    }


@C("box_coverage_bp:bp required_bp:bp")
def cricket_abdominal_guard(values: Values) -> CalcResult:
    """Abdominal guard coverage share against requirement."""
    coverage = values.integer("box_coverage_bp")
    required = values.integer("required_bp")
    return "guard_held" if coverage >= required else "guard_gap", {"margin_bp": coverage - required}


@C("thigh_pad_coverage_bp:bp required_bp:bp")
def cricket_thigh_pad(values: Values) -> CalcResult:
    """Thigh pad coverage share against requirement."""
    coverage = values.integer("thigh_pad_coverage_bp")
    required = values.integer("required_bp")
    return "thigh_covered" if coverage >= required else "thigh_exposed", {
        "margin_bp": coverage - required
    }


@C("spike_count:i sole_area_cm2")
def cricket_spike_density(values: Values) -> CalcResult:
    """Cricket shoe spike density over the sole."""
    spikes = values.positive_int("spike_count")
    sole = values.positive("sole_area_cm2")
    density = spikes * 100 / sole
    return "traction_held" if density >= 6 else "traction_sparse", {
        "spikes_per_100cm2": v.quantize(density, "0.01")
    }


@C("sweater_weight_g body_weight_kg")
def cricket_sweater_weight(values: Values) -> CalcResult:
    """Cricket sweater weight in grams per kilogram of body weight."""
    sweater = values.positive("sweater_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = sweater / body
    return "sweater_light" if per_kg <= 9 else "sweater_heavy", {
        "g_per_kg": v.quantize(per_kg, "0.01")
    }


@C("trouser_length_cm leg_cm")
def cricket_trouser_length(values: Values) -> CalcResult:
    """Cricket trouser length coverage of the leg."""
    trouser = values.positive("trouser_length_cm")
    leg = values.positive("leg_cm")
    return "trouser_full" if trouser >= leg else "trouser_short", {
        "coverage_pct": pct(trouser, leg)
    }


@C("shin_guard_length_cm shin_cm")
def hockey_shin_guard(values: Values) -> CalcResult:
    """Shin guard length coverage of the shin."""
    guard = values.positive("shin_guard_length_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if guard >= shin else "shin_exposed", {"coverage_pct": pct(guard, shin)}


@C("glove_padding_mm required_mm")
def hockey_glove_padding(values: Values) -> CalcResult:
    """Hockey glove padding against stick impact requirement."""
    padding = values.positive("glove_padding_mm")
    required = values.positive("required_mm")
    return "padding_held" if padding >= required else "padding_thin", {
        "margin_mm": v.quantize(padding - required, "0.01")
    }


@C("mouthguard_thickness_mm required_mm")
def hockey_mouthguard(values: Values) -> CalcResult:
    """Hockey mouthguard thickness against requirement."""
    thickness = values.positive("mouthguard_thickness_mm")
    required = values.positive("required_mm")
    return "mouthguard_held" if thickness >= required else "mouthguard_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("skirt_length_cm thigh_cm")
def hockey_skirt_length(values: Values) -> CalcResult:
    """Hockey skirt length proportion of thigh."""
    skirt = values.positive("skirt_length_cm")
    thigh = values.positive("thigh_cm")
    return "skirt_classic" if skirt >= thigh * Decimal("0.8") else "skirt_short", {
        "skirt_share_pct": pct(skirt, thigh)
    }


@C("shoe_stud_count:i sole_area_cm2")
def hockey_stud_density(values: Values) -> CalcResult:
    """Hockey shoe stud density over the sole."""
    studs = values.positive_int("shoe_stud_count")
    sole = values.positive("sole_area_cm2")
    density = studs * 100 / sole
    return "traction_held" if density >= 8 else "traction_sparse", {
        "studs_per_100cm2": v.quantize(density, "0.01")
    }


@C("sock_height_cm shin_cm")
def hockey_sock_height(values: Values) -> CalcResult:
    """Hockey sock height coverage of the shin."""
    sock = values.positive("sock_height_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if sock >= shin else "shin_exposed", {"coverage_pct": pct(sock, shin)}


@C("face_mask_gap_mm ball_diameter_mm")
def hockey_face_mask(values: Values) -> CalcResult:
    """Face mask gap against ball diameter exclusion."""
    gap = values.positive("face_mask_gap_mm")
    ball = values.positive("ball_diameter_mm")
    return "ball_excluded" if gap < ball else "ball_enters", {"gap_share_pct": pct(gap, ball)}


@C("kit_weight_g body_weight_kg")
def hockey_kit_weight(values: Values) -> CalcResult:
    """Hockey kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 12 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


SAFETY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
