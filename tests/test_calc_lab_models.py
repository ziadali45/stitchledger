"""Exact outcomes for laboratory calculators.

Pins derive from the stated bases: regain as water over oven-dry
mass, evenness CV as deviation over mean, seam efficiency against
fabric strength, weakest-button and zipper margins against stated
limits, rub grades judged dry and wet separately, and delta-E as
the root of squared CIELAB component differences with direction.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

LAB_CASES = calc_rows(
    "moisture-regain|conditioned_mass_g,oven_dry_mass_g",
    "1085;1000|regain_pct=8.50;moisture_content_pct=7.83;corrected_mass_g=1085.00;"
    "mass_difference_g=0.00;verdict=regain_at_target",
    "1120;1000|regain_pct=12.00;moisture_content_pct=10.71;mass_difference_g=35.00;"
    "verdict=regain_off_target",
    "yarn-evenness-cv|mean_tex,std_dev_tex",
    "20;2.4|cv_pct=12.00;margin_pct_points=2.00;verdict=evenness_within_limit",
    "20;3.2|cv_pct=16.00;margin_pct_points=-2.00;verdict=evenness_over_limit",
    "seam-efficiency|seam_strength_n,fabric_strength_n",
    "340;400|efficiency_pct=85.00;margin_n=20.0;fabric_margin_n=60.0;verdict=seam_efficient",
    "280;400|efficiency_pct=70.00;margin_n=-40.0;verdict=seam_weak",
    "button-pull-strength|min_pull_force_n,samples,failures",
    "105;20;0|margin_n=15.0;failure_rate_pct=0.00;verdict=attachment_strong",
    "120;20;1|margin_n=30.0;failure_rate_pct=5.00;verdict=attachment_failed",
    "zipper-strength-margin|"
    "crosswise_strength_n,required_crosswise_n,slider_pull_n,max_slider_pull_n",
    "650;500;8;10|crosswise_margin_n=150.0;crosswise_margin_pct=30.00;slider_margin_n=2.0;"
    "slider_share_of_max_pct=80.00;verdict=zipper_pass",
    "650;500;12;10|slider_margin_n=-2.0;slider_share_of_max_pct=120.00;verdict=zipper_stiff",
    "colour-rub-fastness-grade|dry_grade,wet_grade",
    "4.5;3.5|dry_margin_grades=0.5;wet_margin_grades=0.5;worst_grade=3.5;"
    "verdict=rub_fastness_pass",
    "4;2.5|wet_margin_grades=-0.5;worst_grade=2.5;verdict=wet_rub_failed",
    "lab-dip-delta-e|l_standard,l_batch,a_standard,a_batch,b_standard,b_batch",
    "50;50.6;10;9.7;-5;-4.6|delta_e=0.781;delta_l=0.60;delta_a=-0.30;delta_b=0.40;"
    "lightness_direction=lighter;red_green_direction=greener;yellow_blue_direction=yellower;"
    "verdict=shade_within_tolerance",
    "50;48.5;10;11.2;-5;-6.1|delta_e=2.214;delta_l=-1.50;lightness_direction=darker;"
    "red_green_direction=redder;yellow_blue_direction=bluer;verdict=shade_outside_tolerance",
)


@calc_cases(LAB_CASES, group="quality")
def test_lab_calculator_exact_outcomes() -> None:
    """Lab calculator exact outcomes case table carries the assertions."""


LAB_REFUSALS = refusal_rows(
    "moisture-regain|conditioned_mass_g=900;oven_dry_mass_g=1000",
    "colour-rub-fastness-grade|dry_grade=4.3;wet_grade=3.5",
    "button-pull-strength|min_pull_force_n=105;samples=20;failures=21",
)


@calc_refusals(LAB_REFUSALS)
def test_lab_calculator_refusals() -> None:
    """Lab calculator refusals refusal table carries the assertions."""
