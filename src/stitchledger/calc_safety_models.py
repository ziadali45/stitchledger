"""Safety arithmetic: injury frequency and severity, near-miss reporting, evacuation
margin, audit-finding closure."""

from __future__ import annotations

from stitchledger.engine import Comparison, comparison_rows

SAFETY_MODEL_CALCS = comparison_rows("quality",
    Comparison(name="footwear-toe-cap", params="toe_cap_force_kn required_kn", held="toe_cap_held",
        low="toe_cap_weak", test="a>=b", field="margin_kn=v.quantize(a - b, '0.1')",
        summary="Safety toe cap impact resistance against the requirement."),
    Comparison(name="martial-glove-weight",
        params="glove_weight_oz required_oz", held="glove_class_held", low="glove_light",
        test="a>=b", field="margin_oz=v.quantize(a - b, '0.1')",
        summary="Sparring glove weight against the class requirement."),
    Comparison(name="martial-mouthguard", params="mouthguard_thickness_mm required_mm",
        held="mouthguard_held",
        low="mouthguard_thin", test="a>=b", field="margin_mm=v.quantize(a - b, '0.01')",
        summary="Mouthguard thickness against impact requirement."),
    Comparison(name="martial-shin-guard",
        params="shin_guard_length_cm shin_cm", held="shin_covered",
        low="shin_exposed", test="a>=b*1", field="coverage_pct=pct(a, b)",
        summary="Shin guard coverage of the shin bone."),
    Comparison(name="martial-headguard", params="headguard_coverage_bp:bp required_bp:bp",
        held="headguard_held", low="headguard_gap", test="a>=b",
        field="margin_bp=a - b", summary="Headguard coverage share against the requirement."),
    Comparison(name="martial-trouser-stretch", params="trouser_stretch_bp:bp required_bp:bp",
        held="kick_free", low="kick_restricted", test="a>=b",
        field="margin_bp=a - b", summary="Martial trouser stretch against high-kick requirement."),
    Comparison(name="martial-rashguard", params="rashguard_compression_bp:bp required_bp:bp",
        held="rashguard_held", low="rashguard_loose", test="a>=b", field="margin_bp=a - b",
        summary="Rashguard compression against grappling requirement."),
    Comparison(name="glove-cuff-coverage", params="cuff_length_cm wrist_to_elbow_cm",
        held="cuff_gauntlet", low="cuff_wrist", test="a>=b/2",
        field="coverage_pct=pct(a, b)", summary="Gauntlet cuff coverage of the forearm."),
    Comparison(name="footwear-slip-resistance",
        params="slip_coefficient required_coefficient", reads="decimal positive",
        held="slip_held", low="slip_risk", test="a>=b", field="margin=v.quantize(a - b, '0.001')",
        summary="Sole slip coefficient against the flooring requirement."),
    Comparison(name="footwear-ankle-support",
        params="boot_height_cm ankle_height_cm", held="ankle_supported", low="ankle_exposed",
        test="a>b", field="margin_cm=v.quantize(a - b, '0.1')",
        summary="Boot shaft height above the ankle bone."),
    Comparison(name="martial-gi-weight", params="gi_weight_gsm:i required_gsm:i",
        held="gi_competition", low="gi_training", test="a>=b",
        field="margin_gsm=a - b", summary="Gi fabric weight against the competition requirement."),
    "injury-frequency-rate|lost_time_injuries:i hours_worked:i benchmark_rate=5|"
    "injuries:nonnegative_int:lost_time_injuries,hours:positive_int:hours_worked,"
    "benchmark:positive:benchmark_rate|rate=Decimal(injuries) * 1000000 / hours|"
    "within_benchmark above_benchmark rate <= benchmark|"
    "ltifr_per_million_hours=v.quantize(rate);benchmark_rate=v.quantize(benchmark);"
    "injuries_at_benchmark=v.quantize(benchmark * hours / 1000000);"
    "excess_injuries=v.quantize(max(Decimal(injuries) - benchmark * hours / 1000000, "
    "Decimal(0)));hours_per_injury=v.quantize(Decimal(hours) / injuries) if injuries else None|"
    "Lost-time injury frequency rate per million hours worked.~LTIFR normalises injuries by "
    "exposure hours so factories of different sizes compare honestly. The stated benchmark is "
    "a parameter because buyer codes and insurers set different bars.",
    "fire-drill-evacuation-margin|occupants:i evacuation_minutes target_minutes=3 exit_width_m|"
    "occupants:positive_int:occupants,minutes:positive:evacuation_minutes,"
    "target:positive:target_minutes,width:positive:exit_width_m|margin=target - minutes|"
    "within_target evacuation_overrun minutes <= target|evacuation_minutes=v.quantize(minutes);"
    "target_minutes=v.quantize(target);margin_minutes=v.quantize(margin);"
    "occupants_per_exit_metre=v.quantize(Decimal(occupants) / width);"
    "flow_occupants_per_minute=v.quantize(Decimal(occupants) / minutes);"
    "required_flow_per_minute=v.quantize(Decimal(occupants) / target)|Evacuation time against "
    "target, with flow per metre of exit.~Drill time is the outcome, occupants per metre of "
    "exit width states whether a slow drill is a behaviour problem or a building problem. "
    "Margin is signed so an overrun is never rounded away.",
    "hivis-reflective-coverage|reflective_area_m2 background_area_m2 required_reflective_m2|"
    "reflective:positive:reflective_area_m2,background:positive:background_area_m2,"
    "required:positive:required_reflective_m2|-|hivis_covered hivis_short reflective >= "
    "required|reflective_margin_m2=v.quantize(reflective - required, '0.01');"
    "reflective_share_pct=pct(reflective, reflective + background)|Reflective and background "
    "material areas against the class requirement..",
    "arc-flash-margin|arc_rating_cal_cm2 incident_energy_cal_cm2|"
    "rating:positive:arc_rating_cal_cm2,incident:positive:incident_energy_cal_cm2|-|"
    "arc_protected arc_underrated rating >= incident|margin_cal_cm2=v.quantize(rating - "
    "incident, '0.1');headroom_pct=pct(rating - incident, incident)|Garment arc rating against "
    "calculated incident energy at working distance..",
    "flame-char-assessment|char_length_mm limit_mm afterflame_seconds:i|"
    "char:decimal:char_length_mm,limit:positive:limit_mm,"
    "afterflame:nonnegative_int:afterflame_seconds|-|flame_held flame_failed char <= limit and "
    "afterflame <= 2|char_margin_mm=v.quantize(limit - char, '0.1');"
    "afterflame_seconds=afterflame|Char length and afterflame against the flame-spread limit..",
    "abrasion-endurance|abrasion_cycles:i required_cycles:i mass_loss_mg|"
    "cycles:positive_int:abrasion_cycles,required:positive_int:required_cycles,"
    "loss:decimal:mass_loss_mg|-|abrasion_held abrasion_worn cycles >= required|"
    "cycle_margin=cycles - required;loss_per_1000_cycles_mg=v.quantize(loss * 1000 / cycles, "
    "'0.01')|Abrasion cycles survived against requirement, with mass loss rate..",
    "tear-strength-margin|tear_force_n required_force_n specimen_width_mm|"
    "force:positive:tear_force_n,required:positive:required_force_n,"
    "width:positive:specimen_width_mm|-|tear_held tear_weak force >= required|"
    "margin_n=v.quantize(force - required, '0.1');force_per_mm=v.quantize(force / width, "
    "'0.01')|Tear force against requirement, normalised per specimen width..",
    "chemical-breakthrough|breakthrough_minutes:i required_minutes:i permeation_rate|"
    "breakthrough:positive_int:breakthrough_minutes,required:positive_int:required_minutes,"
    "rate:decimal:permeation_rate|-|chemical_held chemical_breached breakthrough >= required|"
    "margin_minutes=breakthrough - required;permeation_rate=v.quantize(rate, '0.001')|Chemical "
    "breakthrough time against requirement at the permeation rate..",
    "cut-resistance-level|cut_force_n level_threshold_n|force:positive:cut_force_n,"
    "threshold:positive:level_threshold_n|-|cut_level_held cut_level_short force >= threshold|"
    "margin_n=v.quantize(force - threshold, '0.1');level_ratio=v.quantize(force / threshold, "
    "'0.001')|Cut force against the next protection-level threshold..",
    "antistatic-resistivity|resistivity_log10_ohm limit_log10_ohm|"
    "resistivity:positive:resistivity_log10_ohm,limit:positive:limit_log10_ohm|-|"
    "antistatic_held antistatic_failed resistivity <= limit|"
    "decades_below_limit=v.quantize(limit - resistivity, '0.01')|Surface resistivity against "
    "the electrostatic-dissipative limit..",
    "glove-cut-resistance|cut_force_n required_force_n|force:positive:cut_force_n,"
    "required:positive:required_force_n|-|glove_cut_held glove_cut_short force >= required|"
    "margin_n=v.quantize(force - required, '0.1');level_ratio=v.quantize(force / required, "
    "'0.001')|Glove cut resistance force against the protection level..",
    "glove-dexterity|dexterity_pin_mm required_pin_mm|pin:positive:dexterity_pin_mm,"
    "required:positive:required_pin_mm|-|dexterity_held dexterity_clumsy pin <= required|"
    "margin_mm=v.quantize(required - pin, '0.01')|Smallest pin picked up against the dexterity "
    "requirement..",
    "glove-wet-grip|grip_force_n dry_force_n|wet:decimal:grip_force_n,dry:positive:dry_force_n|"
    "retained=pct(wet, dry)|grip_retained grip_slips_wet retained >= 70|retained_pct=retained|"
    "Wet grip force retained against dry grip..",
    "footwear-puncture-resistance|sole_thickness_mm puncture_force_n required_force_n|"
    "thickness:positive:sole_thickness_mm,force:positive:puncture_force_n,"
    "required:positive:required_force_n|-|puncture_held puncture_risk force >= required|"
    "margin_n=v.quantize(force - required, '0.1');force_per_mm=v.quantize(force / thickness, "
    "'0.1')|Midsole puncture force at the stated sole thickness..",
    "martial-belt-length|belt_length_cm waist_cm wraps:i|belt:positive:belt_length_cm,"
    "waist:positive:waist_cm,wraps:positive_int:wraps|tail=(belt - waist * wraps) / 2|"
    "belt_tails_long belt_tails_short tail >= 25|tail_cm=v.quantize(tail, '0.1')|Belt tails "
    "after waist wraps..",
    "injury-severity-rate|days_lost:i hours_worked:i lost_time_injuries:i|"
    "days:nonnegative_int:days_lost,hours:positive_int:hours_worked,"
    "injuries:nonnegative_int:lost_time_injuries|!2:out_of_range:days_lost without lost-time "
    "injuries is inconsistent::injuries == 0 and days > 0;rate=Decimal(days) * 1000000 / hours;"
    "average=Decimal(days) / injuries if injuries else Decimal(0)|='severe' if average >= 30 "
    "else 'moderate' if average >= 7 else 'minor'|"
    "severity_rate_per_million_hours=v.quantize(rate);avg_days_per_injury=v.quantize(average);"
    "days_lost=days;lost_time_injuries=injuries|Days lost per million hours and average days "
    "per injury.~Frequency counts events, severity counts consequence. A low frequency with "
    "long absences is a different safety problem from frequent minor injuries, and the average "
    "days per injury states which.",
    "near-miss-reporting-ratio|near_misses:i lost_time_injuries:i target_ratio=10|"
    "near:nonnegative_int:near_misses,injuries:nonnegative_int:lost_time_injuries,"
    "target:positive:target_ratio|ratio=Decimal(near) / injuries if injuries else None|"
    "='no_injuries_reported' if injuries == 0 else 'reporting_healthy' if ratio is not None "
    "and ratio >= target else 'under_reporting'|near_misses_per_injury=v.quantize(ratio) if "
    "ratio is not None else None;target_ratio=v.quantize(target);"
    "near_misses_needed_for_target=max(ceil(target * injuries) - near, 0) if injuries else 0|"
    "Near-miss reports per lost-time injury against a target ratio.~A healthy reporting "
    "culture surfaces many near misses for each injury. A ratio near zero usually means "
    "silence, not safety, so under-reporting is named as its own verdict.",
    "audit-finding-closure-rate|findings:i closed:i closed_on_time:i overdue_critical:i|"
    "findings:positive_int:findings,closed:nonnegative_int:closed,"
    "on_time:nonnegative_int:closed_on_time,overdue_critical:nonnegative_int:overdue_critical|"
    "!2:out_of_range:closure counts must nest inside findings::closed > findings or on_time > "
    "closed or overdue_critical > findings - closed;closure=pct(Decimal(closed), "
    "Decimal(findings))|='critical_overdue' if overdue_critical else 'closure_healthy' if "
    "closure >= 90 else 'closure_lagging'|open_findings=findings - closed;"
    "closure_rate_pct=closure;on_time_pct=pct(Decimal(on_time), Decimal(closed)) if closed "
    "else Decimal(0);late_closures=closed - on_time;overdue_critical=overdue_critical|Audit "
    "finding closure, on-time share and critical overdues.~Closure rate alone rewards closing "
    "easy findings. On-time share and overdue criticals are reported beside it, and any "
    "overdue critical fails the verdict however high closure runs.",
)
