"""Workplace arithmetic: living wage, overtime and rest caps, grievance, training, PPE,
wage timeliness, maternity return."""

from __future__ import annotations

from stitchledger.engine import model_rows

WORKPLACE_MODEL_CALCS = model_rows(
    "quality",
    "living-wage-gap|monthly_wage_cents:i living_wage_cents:i workers:i|"
    "wage:positive_int,benchmark:positive_int,workers:positive_int|gap=benchmark - "
    "wage|living_wage_met below_living_wage gap <= 0|gap_per_worker_cents=max(gap, 0);"
    "headroom_per_worker_cents=max(-gap, 0);wage_vs_benchmark_pct=pct(Decimal(wage), "
    "Decimal(benchmark));monthly_cost_to_close_cents=max(gap, 0) * workers;"
    "annual_cost_to_close_cents=max(gap, 0) * workers * 12|Gap between paid wage and a "
    "living-wage benchmark.~The per-worker gap prices the monthly payroll cost of "
    "closing it across the stated workforce, so a wage commitment is a budget line "
    "rather than an aspiration. Pay at or above benchmark is named met, with the "
    "headroom stated.",
    "weekly-hours-average|total_hours workers:i weeks:i cap_hours_per_week=60|"
    "total:positive,workers:positive_int,weeks:positive_int,cap:positive|average=total "
    "/ (workers * weeks)|within_ceiling ceiling_exceeded average <= cap|"
    "average_weekly_hours~=average;cap_hours_per_week~=cap;"
    "utilisation_of_ceiling_pct=pct(average, cap);"
    "excess_hours_per_worker_week~=max(average - cap, Decimal(0));"
    "total_worker_weeks=workers * weeks|Average weekly hours per worker against a "
    "stated ceiling.~Codes cap total weekly hours including overtime. The average is "
    "computed from paid hours over the whole workforce and period, so a compliant "
    "average built on a few extreme rosters still shows its utilisation of the ceiling.",
    "rest-day-compliance|workers:i workers_without_rest_day:i period_days:i=28|"
    "workers:positive_int,without:nonnegative_int,period:positive_int|"
    "!2:out_of_range:workers_without_rest_day cannot exceed workers:without > workers;"
    "share=pct(Decimal(without), Decimal(workers))|rest_days_met rest_day_breach "
    "without == 0|workers_without_rest_day=without;share_without_rest_pct=share;"
    "compliant_workers=workers - without;"
    "expected_rest_days_per_worker~=Decimal(period) / 7;pattern='systemic' if share >= "
    "10 else 'exception' if without else 'none'|Share of workers who missed a weekly "
    "rest day in the period.~One rest day in seven is the common code floor. Any "
    "worker without one in the period is a finding, the share states whether it is an "
    "exception or a roster pattern.",
    "training-coverage-gap|workers:i trained_workers:i training_hours|"
    "workers:positive_int,trained:nonnegative_int,hours:decimal|"
    "!2:out_of_range:trained_workers cannot exceed workers:trained > workers;"
    "!2:out_of_range:training_hours must not be negative:hours < 0;"
    "coverage=pct(Decimal(trained), Decimal(workers))|full_coverage coverage_gap "
    "trained == workers|coverage_pct=coverage;untrained_workers=workers - trained;"
    "hours_per_trained_worker=v.quantize(hours / trained) if trained else None;"
    "hours_per_worker~=hours / workers|Mandatory training coverage and hours per "
    "trained worker.~Coverage is the auditable figure, hours per trained worker "
    "separates a toolbox talk from a programme. Untrained workers are counted, not "
    "averaged away.",
    "ppe-issue-compliance|workers:i issued_ppe:i replacement_due:i|"
    "workers:positive_int,issued:nonnegative_int,replacement:nonnegative_int|"
    "!2:out_of_range:issued_ppe within workers and replacement_due within "
    "issued:issued > workers or replacement > issued;effective=issued - replacement|"
    "ppe_compliant ppe_gap effective == workers|issued_pct=pct(Decimal(issued), "
    "Decimal(workers));effective_coverage_pct=pct(Decimal(effective), "
    "Decimal(workers));never_issued=workers - issued;replacement_due=replacement;"
    "workers_unprotected=workers - effective|PPE issued against headcount, with "
    "replacements overdue.~Issue without replacement decays: gloves and masks past "
    "their service life are counted separately from never-issued, because the fixes "
    "differ.",
    "wage-payment-timeliness|payrolls:i on_time_payrolls:i workers:i avg_delay_days|"
    "payrolls:positive_int,on_time:nonnegative_int,workers:positive_int,delay:decimal|"
    "!2:out_of_range:on_time_payrolls cannot exceed payrolls:on_time > payrolls;"
    "!2:out_of_range:avg_delay_days must not be negative:delay < 0;late=payrolls - "
    "on_time|paid_on_time late_payment late == 0|on_time_pct=pct(Decimal(on_time), "
    "Decimal(payrolls));late_payrolls=late;worker_days_of_delay~=Decimal(late * "
    "workers) * delay;avg_delay_days~=delay|Payroll timeliness: on-time share and "
    "worker-days of delay.~Late wages are a code finding and a retention risk. "
    "Worker-days of delay weights a late payroll by the headcount waiting on it, so a "
    "small factory late once does not read like a large one late every month.",
    "maternity-return-rate|maternity_leavers:i returned:i retained_6_months:i|"
    "leavers:positive_int,returned:nonnegative_int,retained:nonnegative_int|"
    "!2:out_of_range:returned within leavers and retained within returned:returned > "
    "leavers or retained > returned;return_rate=pct(Decimal(returned), "
    "Decimal(leavers));retention=pct(Decimal(retained), Decimal(returned)) if returned "
    "else Decimal(0)|return_healthy return_gap return_rate >= 80 and retention >= 80|"
    "return_rate_pct=return_rate;retention_6_month_pct=retention;"
    "still_employed_pct=pct(Decimal(retained), Decimal(leavers));not_returned=leavers "
    "- returned;left_within_6_months=returned - retained|Return from maternity leave "
    "and six-month retention after it.~Return rate alone can hide exits in the months "
    "after return. Retention among returners is stated beside it, and the combined "
    "share of leavers still employed at six months is the figure a code audit should "
    "ask for.",
    "overtime-cap-compliance|overtime_hours workers:i cap_hours_per_worker=12 "
    "period_weeks:i=4|overtime:decimal,workers:positive_int,cap:positive,"
    "weeks:positive_int|!2:out_of_range:overtime_hours must not be "
    "negative:overtime_hours:overtime < 0;per_worker=overtime / workers;allowed=cap * "
    "workers;excess=max(overtime - allowed, Decimal(0))|within_cap cap_exceeded "
    "per_worker <= cap|overtime_per_worker~=per_worker;cap_hours_per_worker~=cap;"
    "utilisation_of_cap_pct=pct(overtime, allowed);excess_hours~=excess;"
    "extra_workers_at_cap=ceil(excess / cap) if excess else 0;"
    "overtime_per_worker_week~=per_worker / weeks|Average overtime per worker against "
    "a stated cap.~Total overtime hides concentration: the average against cap is the "
    "auditable figure, and excess hours price the additional headcount at cap that "
    "would have absorbed them.",
    "grievance-resolution-rate|raised:i resolved:i resolved_within_target:i "
    "target_days:i=14 avg_resolution_days|raised:positive_int,resolved:nonnegative_int,"
    "within:nonnegative_int,target:positive_int,average_days:decimal|"
    "!2:out_of_range:resolved and within-target counts cannot exceed raised::resolved "
    "> raised or within > resolved;!2:out_of_range:avg_resolution_days must not be "
    "negative::average_days < 0;closure=pct(Decimal(resolved), Decimal(raised));"
    "timely=pct(Decimal(within), Decimal(resolved)) if resolved else Decimal(0)|"
    "='mechanism_healthy' if closure >= 90 and timely >= 80 else 'backlog_present' if "
    "closure < 70 else 'slow_resolution'|open_grievances=raised - resolved;"
    "closure_rate_pct=closure;within_target_pct=timely;late_resolutions=resolved - "
    "within;avg_resolution_days~=average_days;target_days=target|Grievance closure "
    "rate and timeliness against target.~A grievance mechanism workers trust resolves "
    "most cases and resolves them inside the stated target. Open backlog and late "
    "share are named separately: closing everything late is a different failure from "
    "closing nothing.",
)

HIVIS_MODELS_CALCS = model_rows(
    "quality",
    "hivis-background-area|garment_area_m2 fluorescent_area_m2|garment:positive,"
    "fluorescent:positive|share=fluorescent / garment * 100|hivis_class_area "
    "hivis_below_area fluorescent >= Decimal('0.8')|background_share_pct~=share;"
    "fluorescent_area_m2~0.001=fluorescent|Fluorescent background area share of the "
    "garment surface..",
    "hivis-tape-length|tape_bands:i torso_circumference_m sleeve_bands:i "
    "sleeve_circumference_m|bands:positive_int,torso:positive,sleeves:positive_int,"
    "sleeve:positive|total=bands * torso + sleeves * sleeve|tape_extensive "
    "tape_standard total > 6|tape_length_m~0.001=total;torso_tape_m~0.001=bands * "
    "torso|Reflective tape metres for torso and sleeve bands..",
    "hivis-tape-area|tape_length_m tape_width_mm|length:positive,width:positive|"
    "area=length * width / 1000|tape_area_class3 tape_area_below area >= "
    "Decimal('0.2')|tape_area_m2~0.001=area;tape_width_mm~0.1=width|Retroreflective "
    "tape area from length and band width..",
    "hivis-luminance-factor|measured_luminance reference_luminance|measured:positive,"
    "reference:positive|factor=measured / reference|luminance_bright luminance_dull "
    "factor >= Decimal('0.7')|luminance_factor~0.001=factor;luminance_pct~=factor * "
    "100|Luminance factor against the reference white standard..",
    "hivis-retro-coefficient|intensity_cd lux illuminance_area_m2|intensity:positive,"
    "lux:positive,area:positive|coefficient=intensity / (lux * area)|retro_bright "
    "retro_dim coefficient >= 330|retro_coefficient~0.1=coefficient;"
    "intensity_cd~0.1=intensity|Coefficient of retroreflection from intensity and "
    "illuminance..",
    "hivis-wash-durability|initial_coefficient washed_coefficient cycles:i|"
    "initial:positive,washed:positive,cycles:positive_int|retained=washed / initial * "
    "100;per_cycle=(100 - retained) / cycles|tape_durable tape_fading retained >= 80|"
    "retained_pct~=retained;loss_per_cycle_pct~0.001=per_cycle|Retroreflection "
    "retained after wash cycles against initial..",
    "hivis-band-spacing|torso_length_cm bands:i band_width_cm|torso:positive,"
    "bands:positive_int,width:positive|covered=bands * width;gap=(torso - covered) / "
    "(bands + 1)|bands_spread bands_crowded gap >= 5|band_gap_cm~0.1=gap;"
    "covered_length_cm~0.1=covered|Gap between reflective bands along the torso "
    "length..",
    "hivis-contrast-trim|trim_area_m2 garment_area_m2|trim:positive,garment:positive|"
    "share=trim / garment * 100|trim_prominent trim_minor share > 20|"
    "trim_share_pct~=share;trim_area_m2~0.001=trim|Contrast trim share beside "
    "fluorescent background material..",
    "hivis-uv-exposure|uv_hours fade_bp_per_100h|hours:positive,rate:positive|"
    "fade_bp=hours / 100 * rate|uv_faded uv_stable fade_bp > 1500|fade_pct~=fade_bp / "
    "100;retained_pct~=100 - fade_bp / 100|Fluorescent fade share after stated "
    "ultraviolet exposure..",
    "hivis-tape-seam-strength|seam_force_n tape_width_mm|force:positive,width:positive|"
    "per_mm=force / width|tape_seam_strong tape_seam_weak per_mm >= 3|"
    "strength_n_per_mm~0.001=per_mm;seam_force_n~0.1=force|Tape seam strength per "
    "millimetre of tape width..",
    "hivis-segmented-tape|segment_mm gap_mm tape_length_m|segment:positive,"
    "gap:positive,length:positive|coverage=segment / (segment + gap) * 100;"
    "reflective_m=length * coverage / 100|segment_open segment_dense coverage < 70|"
    "coverage_pct~=coverage;reflective_length_m~0.001=reflective_m|Segmented tape "
    "reflective coverage over its length..",
    "hivis-flame-tape|exposure_seconds char_length_mm limit_mm|seconds:positive,"
    "char:positive,limit:positive|margin=limit - char;rate=char / seconds|"
    "flame_tape_pass flame_tape_fail margin >= 0|char_margin_mm~0.1=margin;"
    "char_rate_mm_per_s~0.001=rate|Flame char length margin against the stated limit..",
    "hivis-rain-visibility|dry_coefficient wet_coefficient|dry:positive,wet:positive|"
    "retained=wet / dry * 100|rain_visible rain_dim retained >= 75|"
    "wet_retained_pct~=retained;wet_coefficient~0.1=wet|Wet retroreflection retained "
    "against dry performance..",
    "hivis-garment-class|background_m2 tape_m2|background:positive,tape:positive|"
    "combined=background + tape|class_three_area below_class_three background >= "
    "Decimal('0.8') and tape >= Decimal('0.2')|combined_visible_m2~0.001=combined;"
    "tape_share_pct=pct(tape, combined)|Combined visible area for garment class "
    "assessment..",
    "hivis-tape-cost|tape_length_m tape_cents_per_m garments:i|length:positive,"
    "rate:positive,garments:positive_int|each=length * rate;batch=each * garments|"
    "tape_cost_high tape_cost_standard each > 300|tape_cents_per_garment~1=each;"
    "batch_tape_cents~1=batch|Reflective tape cost per garment and per batch..",
    "hivis-inspection-interval|wear_hours_per_week inspection_hours_limit|"
    "wear:positive,limit:positive|weeks=limit / wear|inspection_frequent "
    "inspection_annual weeks < 26|weeks_between_inspections~0.1=weeks;"
    "inspections_per_year~=Decimal(52) / weeks|Weeks between hi-vis inspections at "
    "stated wear rate..",
)
