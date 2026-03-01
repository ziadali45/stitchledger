"""Laboratory assurance and compliance arithmetic for garment testing.

Proficiency scores, detection limits, recovery checks and restricted
substance sums decide whether a test report can be trusted before a
buyer claim rests on it. These calculators state the governing
statistic and its margin in exact Decimal, so a borderline report is
a number with a verdict, never a rounded impression.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

LAB_ASSURANCE_CALCS = model_rows("quality",
    "interlab-z-score|result:s assigned_value sd|result:decimal:result,"
    "assigned:positive:assigned_value,sd:positive:sd|z=(result - assigned) / sd;"
    "verdict='satisfactory' if abs(z) <= 2 else 'questionable' if abs(z) <= 3 "
    "else 'action_required'|=verdict|z_score=v.quantize(z, '0.0001');"
    "deviation=v.quantize(result - assigned, '0.0001');"
    "deviation_pct=v.quantize((result - assigned) * 100 / assigned)|"
    "Proficiency z-score of a laboratory result against the assigned value.~"
    "Interlaboratory schemes grade the signed distance from the assigned value in "
    "standard deviations, two is satisfactory and three demands action, so the "
    "score states competence on the round rather than closeness by eye.",
    "repeatability-limit|within_sd mean_value replicates:i|sd:positive:within_sd,"
    "mean:positive:mean_value,n:positive_int:replicates|limit=Decimal('2.8') * sd;"
    "cv=sd * 100 / mean|repeatable repeatability_wide cv <= 5|"
    "repeatability_limit=v.quantize(limit, '0.0001');cv_pct=v.quantize(cv);"
    "standard_error=v.quantize(sd / Decimal(n).sqrt(), '0.0001');replicates=n|"
    "Repeatability limit and coefficient of variation from within-run spread.~"
    "Two results in one laboratory should agree inside 2.8 standard deviations, "
    "and the coefficient of variation beside it states whether that spread is "
    "small against the level being measured or swamps the verdict.",
    "reproducibility-limit|within_sd between_sd mean_value|within:positive:within_sd,"
    "between:positive:between_sd,mean:positive:mean_value|"
    "total_sd=(within ** 2 + between ** 2).sqrt();limit=Decimal('2.8') * total_sd;"
    "between_share=between ** 2 * 100 / (within ** 2 + between ** 2)|"
    "reproducible reproducibility_wide total_sd * 100 / mean <= 10|"
    "reproducibility_limit=v.quantize(limit, '0.0001');"
    "total_sd=v.quantize(total_sd, '0.0001');"
    "between_variance_share_pct=v.quantize(between_share)|"
    "Reproducibility limit combining within and between laboratory variance.~"
    "Results travelling between laboratories carry both variance components, "
    "the between share states whether harmonising methods or tightening one "
    "bench is the work that will actually narrow the disagreement.",
    "detection-limit-blank|blank_sd slope limit_of_interest|sd:positive:blank_sd,"
    "slope:positive:slope,interest:positive:limit_of_interest|"
    "lod=Decimal('3.3') * sd / slope;loq=10 * sd / slope|"
    "detectable detection_too_coarse loq <= interest|lod=v.quantize(lod, '0.0001');"
    "loq=v.quantize(loq, '0.0001');"
    "loq_share_of_interest_pct=v.quantize(loq * 100 / interest)|"
    "Detection and quantitation limits from blank spread and calibration slope.~"
    "A method whose quantitation limit sits above the level a buyer restricts "
    "cannot clear a garment at that level, however clean the reported result "
    "looks, so both limits are stated against the level of interest.",
    "spike-recovery|spiked_result unspiked_result added_amount|"
    "spiked:decimal:spiked_result,unspiked:decimal:unspiked_result,"
    "added:positive:added_amount|!2:out_of_range:spiked_result must not fall below "
    "unspiked_result:spiked_result:spiked < unspiked;"
    "recovery=(spiked - unspiked) * 100 / added|"
    "recovery_acceptable recovery_biased Decimal(80) <= recovery <= 120|"
    "recovery_pct=v.quantize(recovery);"
    "recovered_amount=v.quantize(spiked - unspiked, '0.0001');"
    "bias_pct=v.quantize(recovery - 100)|"
    "Spiked-sample recovery of a known added amount over the native result.~"
    "Recovery outside eighty to one hundred twenty percent means the matrix is "
    "hiding or inventing analyte, and every unspiked result from that matrix "
    "inherits the bias until extraction or cleanup is fixed.",
    "reference-material-en|measured certified measured_uncertainty "
    "certified_uncertainty|measured:decimal:measured,certified:positive:certified,"
    "mu:positive:measured_uncertainty,cu:positive:certified_uncertainty|"
    "combined=(mu ** 2 + cu ** 2).sqrt();en=abs(measured - certified) / combined|"
    "en_acceptable en_excess en <= 1|en_number=v.quantize(en, '0.0001');"
    "recovery_pct=v.quantize(measured * 100 / certified);"
    "combined_uncertainty=v.quantize(combined, '0.0001')|"
    "En number of a measured value against a certified reference material.~"
    "The difference is judged against both uncertainties combined, so a "
    "laboratory cannot pass by claiming a wide uncertainty of its own, and "
    "recovery beside it states the direction of any remaining bias.",
    "calibration-residual|observed predicted full_scale|observed:decimal:observed,"
    "predicted:positive:predicted,full:positive:full_scale|"
    "residual=observed - predicted;share=abs(residual) * 100 / full|"
    "calibration_linear calibration_curved share <= 2|"
    "residual=v.quantize(residual, '0.0001');"
    "residual_pct_full_scale=v.quantize(share);"
    "relative_residual_pct=v.quantize(residual * 100 / predicted)|"
    "Calibration point residual as a share of full scale and of predicted.~"
    "A curve can correlate perfectly and still bend at the level that matters, "
    "the residual at each point against full scale is what exposes curvature "
    "before sample results are read off the bent part of the line.",
    "duplicate-rpd|first_result second_result max_rpd_bp:bp=1000|"
    "first:positive:first_result,second:positive:second_result,"
    "max_rpd:bp_frac:max_rpd_bp|mean=(first + second) / 2;"
    "rpd=abs(first - second) * 100 / mean|"
    "duplicates_agree duplicates_diverge rpd <= max_rpd * 100|"
    "mean_result=v.quantize(mean, '0.0001');rpd_pct=v.quantize(rpd);"
    "difference=v.quantize(abs(first - second), '0.0001')|"
    "Relative percent difference between duplicate determinations.~"
    "Duplicates are judged against their own mean rather than either single "
    "value, so neither determination is privileged, and a diverging pair "
    "stops the batch instead of being averaged into a plausible result.",
    "specimen-conditioning-equilibrium|mass_now_g mass_previous_g interval_hours "
    "tolerance_bp:bp=10|now:positive:mass_now_g,prev:positive:mass_previous_g,"
    "hours:positive:interval_hours,tol:bp_frac:tolerance_bp|"
    "change=(now - prev) * 100 / prev|"
    "conditioned still_conditioning abs(change) <= tol * 100|"
    "mass_change_pct=v.quantize(change, '0.0001');"
    "change_per_hour_pct=v.quantize(change / hours, '0.0001');"
    "mass_change_g=v.quantize(now - prev, '0.0001')|"
    "Specimen mass stability between conditioning weighings against tolerance.~"
    "Textiles trade moisture with the room until equilibrium, testing before "
    "the mass settles measures the weather in the corridor, so stability over "
    "the interval gates every strength and dimensional result that follows.",
)
