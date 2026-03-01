"""Exact outcomes for laboratory assurance calculators.

Hand-derived: a result two standard deviations from the assigned
value scores z 2.0000; within-run spread 0.5 at mean 50 limits
duplicates to 1.4000; blank spread 0.03 at slope 0.1 quantifies
from 3.0000; spike recovery of 75 from 80 added is 93.75%.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

LAB_ASSURANCE_CASES = calc_rows(
    "interlab-z-score|result,assigned_value,sd",
    "102;100;1|z_score=2.0000;deviation=2.0000;deviation_pct=2.00;verdict=satisfactory",
    "102.5;100;1|z_score=2.5000;verdict=questionable",
    "96;100;1|z_score=-4.0000;deviation_pct=-4.00;verdict=action_required",
    "repeatability-limit|within_sd,mean_value,replicates",
    "0.5;50;4|repeatability_limit=1.4000;cv_pct=1.00;standard_error=0.2500;"
    "verdict=repeatable",
    "5;50;4|cv_pct=10.00;verdict=repeatability_wide",
    "reproducibility-limit|within_sd,between_sd,mean_value",
    "3;4;100|reproducibility_limit=14.0000;total_sd=5.0000;"
    "between_variance_share_pct=64.00;verdict=reproducible",
    "3;4;40|verdict=reproducibility_wide",
    "detection-limit-blank|blank_sd,slope,limit_of_interest",
    "0.03;0.1;5|lod=0.9900;loq=3.0000;loq_share_of_interest_pct=60.00;"
    "verdict=detectable",
    "0.03;0.1;2|loq_share_of_interest_pct=150.00;verdict=detection_too_coarse",
    "spike-recovery|spiked_result,unspiked_result,added_amount",
    "95;20;80|recovery_pct=93.75;recovered_amount=75.0000;bias_pct=-6.25;"
    "verdict=recovery_acceptable",
    "60;20;80|recovery_pct=50.00;verdict=recovery_biased",
    "reference-material-en|measured,certified,measured_uncertainty,certified_uncertainty",
    "102;100;3;4|en_number=0.4000;recovery_pct=102.00;combined_uncertainty=5.0000;"
    "verdict=en_acceptable",
    "110;100;3;4|en_number=2.0000;verdict=en_excess",
    "calibration-residual|observed,predicted,full_scale",
    "51;50;200|residual=1.0000;residual_pct_full_scale=0.50;"
    "relative_residual_pct=2.00;verdict=calibration_linear",
    "56;50;200|residual_pct_full_scale=3.00;verdict=calibration_curved",
    "duplicate-rpd|first_result,second_result",
    "98;102|mean_result=100.0000;rpd_pct=4.00;difference=4.0000;"
    "verdict=duplicates_agree",
    "90;110|rpd_pct=20.00;verdict=duplicates_diverge",
    "specimen-conditioning-equilibrium|mass_now_g,mass_previous_g,interval_hours",
    "100.05;100;2|mass_change_pct=0.0500;change_per_hour_pct=0.0250;"
    "mass_change_g=0.0500;verdict=conditioned",
    "100.3;100;2|mass_change_pct=0.3000;verdict=still_conditioning",
)

LAB_ASSURANCE_REFUSALS = refusal_rows(
    "interlab-z-score|result=102;assigned_value=100;sd=0",
    "spike-recovery|spiked_result=10;unspiked_result=20;added_amount=80",
    "duplicate-rpd|first_result=0;second_result=10",
    "detection-limit-blank|blank_sd=0.03;slope=0;limit_of_interest=5",
)


@calc_cases(LAB_ASSURANCE_CASES, group="quality")
def test_lab_assurance_exact_outcomes() -> None:
    """Lab assurance case table above carries the exact assertions."""


@calc_refusals(LAB_ASSURANCE_REFUSALS)
def test_lab_assurance_refusals() -> None:
    """Lab assurance refusal table above carries the typed codes."""
