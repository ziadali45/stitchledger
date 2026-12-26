"""Fastness and durability arithmetic for the testing laboratory.

Colour fastness, zipper cycles, elastic recovery and dimensional
stability are graded against buyer minima. These calculators state
the margin over the minimum and the cycles or washes a specimen
survives, so a borderline result is a number before it is a claim.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

FASTNESS_MODEL_CALCS = model_rows(
    "quality",
    "dimensional-stability-cycles|before_cm after_cm washes:i tolerance_bp:bp=300|"
    "before:positive,after:positive,wash_count:positive_int,tolerance:bp_frac|"
    "change_share=(after - before) / before;verdict='shrunk' if change_share < "
    "-tolerance else 'grown' if change_share > tolerance else 'stable'|=verdict|"
    "change_pct~=change_share * 100;change_cm~=after - before;"
    "change_per_wash_pct~0.0001=change_share * 100 / wash_count|Dimensional change "
    "after washing against the tolerance.",
    "rain-hood-coverage|hood_brim_cm face_width_cm|a:positive,b:positive|-|hood_sheds "
    "hood_short a>=b/2|coverage_ratio~0.001=a / b|Hood brim projection against face "
    "width for rain shedding.",
    "perspiration-fastness-margin|acid_grade alkaline_grade min_grade|"
    "acid_grade:positive,alkaline_grade:positive,min_grade:positive|"
    "worst_grade=min(acid_grade, alkaline_grade)|perspiration_fail perspiration_pass "
    "worst_grade < min_grade|worst_grade~;grade_spread~=abs(acid_grade - "
    "alkaline_grade);margin_over_minimum~=worst_grade - min_grade|Worst of acid and "
    "alkaline perspiration grades against minimum.~Perspiration fastness is tested in "
    "acid and alkaline solutions and the worse result governs, averaging the two would "
    "pass cloth that fails on the skin chemistry it actually meets.",
    "light-fastness-exposure|exposure_hours grade_loss_per_100h min_grade "
    "start_grade=5|exposure_hours:positive,loss_rate:positive,min_grade:positive,"
    "start_grade:positive|remaining=start_grade - loss_rate * exposure_hours / 100;"
    "hours_to_minimum=(start_grade - min_grade) * 100 / loss_rate|faded_below_minimum "
    "colour_holds remaining < min_grade|remaining_grade~=remaining;hours_to_minimum~1;"
    "grade_lost~=start_grade - remaining|Grade remaining after stated light exposure "
    "at a fading rate.~Display and window exposure fade cloth by the hour, projecting "
    "the grade at the stated exposure against the minimum states how long a garment "
    "can hang before the colour claim expires.",
    "zipper-cycle-life|cycles_tested required_cycles:i failures:i|"
    "cycles_tested:positive,required_cycles:positive_int,failure_count:integer|"
    "cycle_margin=cycles_tested - required_cycles|zipper_short_lived zipper_durable "
    "cycle_margin < 0 or failure_count|cycle_margin~1;"
    "life_multiple~0.0001=cycles_tested / required_cycles;"
    "failures_in_sample=failure_count|Zipper cycle life margin and failure share in "
    "the sample.~A zip is cycled open and closed to the buyer requirement, the margin "
    "over required cycles and the failures in sample together state whether the slider "
    "or the teeth end the garment's life.",
    "skew-bow-percent|skew_cm width_cm bow_cm tolerance_bp:bp=300|skew:decimal,"
    "cloth_width:positive,bow:decimal,tolerance:bp_frac|skew_share=abs(skew) / "
    "cloth_width;bow_share=abs(bow) / cloth_width;worst_share=max(skew_share, "
    "bow_share)|skew_bow_fail grain_straight worst_share > tolerance|"
    "skew_pct~=skew_share * 100;bow_pct~=bow_share * 100;worst_pct~=worst_share * 100|"
    "Skew and bow as shares of cloth width against tolerance.~Skewed weft twists "
    "garments after washing and bowed weft bends stripes, both are measured as "
    "displacement over width and the worse of the two governs the fabric acceptance.",
    "bursting-strength-ball|burst_pressure_kpa required_kpa specimen_area_cm2|"
    "burst_pressure:positive,required_pressure:positive,specimen_area:positive|"
    "pressure_margin=burst_pressure - required_pressure|burst_weak burst_holds "
    "pressure_margin < 0|pressure_margin_kpa~=pressure_margin;"
    "margin_pct~=pressure_margin * 100 / required_pressure;"
    "burst_force_n~=burst_pressure * specimen_area / 10|Ball-burst pressure margin "
    "over the buyer requirement.~Knitted cloth fails by bursting, not tearing, "
    "pressure margin and the force over the specimen area state whether the fabric "
    "weight or the yarn strength is the limiting choice.",
    "abrasion-endpoint-margin|cycles_to_endpoint required_cycles:i mass_loss_bp:bp|"
    "endpoint_cycles:positive,required_cycles:positive_int,mass_loss:bp_frac|"
    "cycle_margin=endpoint_cycles - required_cycles|abrades_early abrasion_durable "
    "cycle_margin < 0|cycle_margin~1;life_multiple~0.0001=endpoint_cycles / "
    "required_cycles;mass_loss_pct~=mass_loss * 100|Abrasion cycles to endpoint "
    "against the required cycles.~Martindale abrasion runs to a stated endpoint of "
    "broken threads, cycles beyond requirement with the mass lost on the way state "
    "whether the cloth surface or its weight carries the result.",
    "snagging-resistance|snags_per_100cm2 max_snags_per_100cm2|snag_density:decimal,"
    "max_snags:positive|snag_margin=max_snags - snag_density|snags snag_resistant "
    "snag_margin < 0|snag_margin_per_100cm2~=snag_margin;"
    "density_share_of_max_pct~=snag_density * 100 / max_snags;"
    "snags_per_m2~1=snag_density * 100|Snag density against the buyer maximum per "
    "stated area.~Snagged loops show on filament fabrics after wear, density over the "
    "inspected area against the maximum states whether the yarn choice or the weave "
    "density needs to change.",
    "button-impact-margin|impact_energy_j required_energy_j buttons:i|"
    "impact_energy:positive,required_energy:positive,button_count:positive_int|"
    "energy_margin=impact_energy - required_energy|button_cracks button_survives "
    "energy_margin < 0|energy_margin_j~0.0001=energy_margin;margin_pct~=energy_margin "
    "* 100 / required_energy;garment_buttons=button_count|Button impact energy margin "
    "against the breakage requirement.~Buttons crack under impact in laundering and "
    "pressing, energy margin over the requirement across the garment's buttons states "
    "whether the button material survives the wash plant.",
    "rain-spray-rating|spray_rating:i required_rating:i washes:i|rating:positive_int,"
    "required:positive_int,washes:nonnegative_int|-|spray_held spray_wet_out rating >= "
    "required|rating_margin=rating - required;washes=washes|Spray-test rating after "
    "washing against the rainwear requirement..",
    "rain-head-retention|head_before_mm:i head_after_mm:i|before:positive_int,"
    "after:nonnegative_int|retained=pct(Decimal(after), Decimal(before))|head_retained "
    "head_degraded retained >= 80|retained_pct=retained;loss_mm=before - after|"
    "Hydrostatic head retained after washing and abrasion..",
    "rain-seam-leak|seam_leak_minutes:i required_minutes:i pressure_mm:i|"
    "minutes:nonnegative_int,required:positive_int,pressure:positive_int|-|seam_sealed "
    "seam_leaks minutes >= required|margin_minutes=minutes - required;"
    "pressure_mm=pressure|Minutes to first seam leak under the stated water pressure..",
    "dwr-repellency-decay|dwr_grade:i initial_grade:i|grade:nonnegative_int,"
    "initial:positive_int|-|dwr_held dwr_decayed grade >= initial - 1|"
    "grade_loss=initial - grade|Durable water repellency grade decay from the initial "
    "finish..",
    "rain-membrane-breathability|membrane_mvtr:i required_mvtr:i|mvtr:positive_int,"
    "required:positive_int|-|membrane_breathes membrane_clammy mvtr >= required|"
    "surplus=mvtr - required;ratio~0.001=Decimal(mvtr) / required|Membrane vapour "
    "transmission against the activity requirement..",
    "rain-cuff-seal|cuff_circumference_cm wrist_circumference_cm|cuff:positive,"
    "wrist:positive|ease=cuff - wrist|cuff_sealed cuff_open Decimal(0) <= ease <= 3|"
    "ease_cm~0.1=ease|Cuff circumference against wrist for a rain seal without "
    "binding..",
    "rain-weight-gain|garment_weight_g rain_uptake_g|weight:positive,uptake:decimal|"
    "gain=pct(uptake, weight)|shell_sheds shell_soaks gain <= 10|gain_pct=gain;"
    "wet_weight_g~0.1=weight + uptake|Wet weight gain of the shell after rain "
    "exposure..",
    "wash-fastness-margin|grade min_grade washes:i|grade:positive,min_grade:positive,"
    "wash_count:positive_int|!2:out_of_range:fastness grades run to 5 at "
    "most:grade:grade > 5 or min_grade > 5;grade_margin=grade - min_grade|"
    "fastness_fail fastness_pass grade_margin < 0|grade_margin~;"
    "half_steps_over_minimum=ceil(grade_margin * 2);washes_tested=wash_count|"
    "Colour-change grade margin over the buyer minimum after washing.~Fastness grades "
    "run one to five in half steps, the margin in grade points over the minimum, held "
    "over the stated wash count, is what a retest dispute is settled with.",
    "elastic-recovery-cycles|stretched_cm recovered_cm original_cm cycles:i|"
    "stretched:positive,recovered:positive,original:positive,cycle_count:positive_int|"
    "!2:out_of_range:stretched_cm must exceed original_cm:stretched_cm:stretched <= "
    "original;recovery_share=(stretched - recovered) / (stretched - original)|"
    "elastic_tired elastic_recovers recovery_share < Decimal('0.9')|"
    "recovery_pct~=recovery_share * 100;permanent_growth_cm~=recovered - original;"
    "cycles_tested=cycle_count|Elastic recovery share after the stated stretch "
    "cycles.~Elastic that does not recover leaves waistbands loose, recovery is the "
    "regained length over the stretch applied, measured after cycling rather than on "
    "the first pull.",
    "pilling-box-cycles|pilling_grade min_grade box_cycles:i|pilling_grade:positive,"
    "min_grade:positive,box_cycles:positive_int|!2:out_of_range:pilling grades run to "
    "5 at most:pilling_grade:pilling_grade > 5|pills surface_clean pilling_grade < "
    "min_grade|grade_margin~=pilling_grade - min_grade;box_cycles=box_cycles;"
    "grade_per_1000_cycles~=pilling_grade * 1000 / box_cycles|Pilling grade after the "
    "stated box cycles against minimum.~Pilling is graded after tumbling in the "
    "pilling box, grade margin at the stated cycles is the appearance the garment "
    "keeps after the wear the box simulates.",
)

METROLOGY_MODEL_CALCS = model_rows(
    "quality",
    "tolerance-consumption|measured tolerance_low tolerance_high|measured:decimal,"
    "low:decimal,high:decimal|!2:out_of_range:tolerance_high must exceed "
    "tolerance_low:tolerance_high:high <= low;position=(measured - low) / (high - low);"
    "verdict='outside_tolerance' if position < 0 or position > 1 else 'near_edge' if "
    "position < Decimal('0.1') or position > Decimal('0.9') else 'centred'|=verdict|"
    "position_pct~=position * 100;margin_to_low~0.0001=measured - low;"
    "margin_to_high~0.0001=high - measured|Where a measurement sits inside its "
    "tolerance band.",
    "measurement-uncertainty-budget|uncertainty tolerance_width|uncertainty:positive,"
    "tolerance:positive|share=uncertainty / tolerance|uncertainty_wide "
    "uncertainty_held share > Decimal('0.25')|uncertainty_share_pct~=share * 100;"
    "guard_band~0.0001=uncertainty;usable_tolerance~0.0001=tolerance - 2 * uncertainty|"
    "Measurement uncertainty as share of tolerance width.~Uncertainty over tolerance "
    "width is the guard band a verdict needs, above a quarter, borderline garments are "
    "decided by the instrument, not the specification.",
    "calibration-workload|instruments:i interval_days:i calibration_minutes|"
    "instrument_count:positive_int,interval_days:positive_int,minutes_each:positive|"
    "per_year=Decimal(365) / interval_days;total_minutes=Decimal(instrument_count) * "
    "per_year * minutes_each|calibration_heavy calibration_held total_minutes > 6000|"
    "calibrations_per_year~=per_year * instrument_count;"
    "labour_hours_per_year~=total_minutes / 60;instruments=instrument_count|"
    "Calibration workload hours per year for an instrument fleet.~Instruments times "
    "calibrations per year times minutes is metrology labour, stated annually it "
    "budgets the lab instead of discovering overdue gauges at audit.",
    "instrument-resolution-adequacy|resolution tolerance_width|resolution:positive,"
    "tolerance:positive|ratio=tolerance / resolution|resolution_coarse "
    "resolution_adequate ratio < 10|discrimination_ratio~=ratio;resolution~0.0001;"
    "tolerance_width~0.0001=tolerance|Instrument resolution against tolerance width, "
    "ten-to-one rule.~Tolerance over resolution states discrimination ratio, below ten,"
    " the instrument rounds garments across the limit, and no inspection plan repairs "
    "that.",
    "measurement-bias-share|bias tolerance_width|bias:decimal,tolerance:positive|"
    "share=abs(bias) / tolerance|bias_large bias_small share > Decimal('0.1')|"
    "bias_share_pct~=share * 100;bias~0.0001;tolerance_width~0.0001=tolerance|"
    "Systematic measurement bias as share of tolerance width.~Bias shifts every "
    "verdict one way, as share of tolerance it states how much of the specification "
    "the instrument consumes before any garment is measured.",
    "gauge-study-workload|operators:i parts:i trials:i minutes_per_measurement|"
    "operator_count:positive_int,part_count:positive_int,trial_count:positive_int,"
    "minutes_each:positive|measurements=operator_count * part_count * trial_count|"
    "study_large study_standard measurements > 200|measurements=measurements;"
    "labour_hours~=Decimal(measurements) * minutes_each / 60;"
    "measurements_per_operator=part_count * trial_count|Gauge R&R study workload from "
    "operators, parts and trials.~Operators times parts times trials is measurements "
    "the study consumes, labour hours stated plainly stop studies being designed "
    "larger than the lab can run.",
    "instrument-drift-projection|drift_per_month tolerance_width months:i|"
    "drift:positive,tolerance:positive,month_count:positive_int|total_drift=drift * "
    "month_count;share=total_drift / tolerance|drift_over drift_held share > "
    "Decimal('0.25')|total_drift~0.0001;drift_share_pct~=share * 100;"
    "months_to_quarter_tolerance=ceil(tolerance / 4 / drift)|Projected instrument "
    "drift over months against tolerance.~Drift accumulated to next calibration as "
    "share of tolerance states whether the interval is safe or the gauge spends its "
    "last month lying.",
    "defects-per-million-opportunities|defects:i units:i opportunities_per_unit:i|"
    "defect_count:positive_int,unit_count:positive_int,opportunities:positive_int|"
    "dpmo=Decimal(defect_count) * 1000000 / (unit_count * opportunities)|dpmo_high "
    "dpmo_held dpmo > 10000|dpmo~;defects_per_unit~0.0001=Decimal(defect_count) / "
    "unit_count;opportunities=unit_count * opportunities|Defects per million "
    "opportunities from counts and chances.~Defects over units times opportunities, "
    "scaled to a million, is DPMO, stated beside defects per unit it keeps complex "
    "garments comparable with simple ones.",
    "gauge-repeatability-share|repeatability_sd process_sd|repeat_sd:positive,"
    "process_sd:positive|total_var=repeat_sd ** 2 + process_sd ** 2;share=repeat_sd ** "
    "2 / total_var|gauge_noisy gauge_quiet share > Decimal('0.1')|"
    "gauge_share_pct~=share * 100;total_sd~0.0001=total_var.sqrt();"
    "repeatability_sd~0.0001=repeat_sd|Gauge repeatability as share of total process "
    "variation.~Repeatability variance over total variance states how much observed "
    "spread is the gauge, not the garment, above a tenth, measurement improvement "
    "beats process work.",
    "mean-measurement-error|sample_sd sample_size:i|sample_sd:positive,"
    "sample_size:positive_int|standard_error=sample_sd / Decimal(sample_size).sqrt()|"
    "error_wide error_held standard_error > sample_sd / 2|standard_error~0.0001;"
    "margin_95~0.0001=standard_error * 2;sample_size=sample_size|Standard error of a "
    "measurement mean at stated sample size.~Sample standard deviation over root "
    "sample size states how far the reported mean may sit from truth, it prices larger "
    "samples against tighter decisions in one figure.",
    "process-capability-index|spec_low spec_high process_mean process_sd|low:decimal,"
    "high:decimal,mean:decimal,sd:positive|!2:out_of_range:spec_high must exceed "
    "spec_low:spec_high:high <= low;cpk=min((high - mean) / (3 * sd), (mean - low) / "
    "(3 * sd));cp=(high - low) / (6 * sd)|capable not_capable cpk >= Decimal('1.33')|"
    "cpk~0.0001;cp~0.0001;centring_offset~0.0001=mean - (low + high) / 2|Process "
    "capability Cpk from specification and process spread.~Distance from mean to "
    "nearest limit over three standard deviations is Cpk, below 1.33 the process makes "
    "defects by design, however hard inspection works.",
    "first-pass-yield-rate|first_pass:i total:i|first_pass:positive_int,"
    "total:positive_int|!2:out_of_range:first_pass cannot exceed "
    "total:first_pass:first_pass > total;share=Decimal(first_pass) / total|yield_low "
    "yield_held share < Decimal('0.9')|first_pass_yield_pct~=share * 100;"
    "rework_units=total - first_pass;total_units=total|First-pass yield share and "
    "rework load implied by it.~Units passing without rework over total states hidden "
    "factory size, rework units beside it price the yield gap in pieces, not "
    "percentages alone.",
)
