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


CHEMICAL_SCREEN_CASES = calc_rows(
    "total-fluorine-screen|measured_mg_kg,limit_mg_kg,sample_g,extract_ml",
    "40;50;1;10|fluorine_share_of_limit_pct=80.00;analyte_ug=40.0000;"
    "extract_ug_per_litre=4000.00;verdict=within_screen_limit",
    "60;50;1;10|fluorine_share_of_limit_pct=120.00;verdict=over_screen_limit",
    "apeo-sum-concentration|np_mg_kg,op_mg_kg,limit_mg_kg",
    "60;30;100|apeo_total_mg_kg=90.0000;apeo_share_of_limit_pct=90.00;"
    "dominant_share_pct=66.67;verdict=apeo_within_limit",
    "80;30;100|apeo_total_mg_kg=110.0000;verdict=apeo_over_limit",
    "chlorophenol-isomer-sum|pcp_mg_kg,tcp_mg_kg,tecp_mg_kg,limit_mg_kg",
    "0.2;0.3;0.5;1.5|chlorophenol_total_mg_kg=1.0000;chlorophenol_share_of_limit_pct=66.67;"
    "pcp_share_pct=20.00;verdict=chlorophenol_within_limit",
    "0.8;0.5;0.5;1.5|chlorophenol_total_mg_kg=1.8000;verdict=chlorophenol_over_limit",
    "organotin-species-sum|dbt_mg_kg,tbt_mg_kg,dot_mg_kg,limit_mg_kg",
    "0.4;0.1;0.5;2|organotin_total_mg_kg=1.0000;organotin_share_of_limit_pct=50.00;"
    "tbt_share_pct=10.00;verdict=organotin_within_limit",
    "1.4;0.2;0.9;2|organotin_total_mg_kg=2.5000;verdict=organotin_over_limit",
    "pah-marker-worst-share|bap_mg_kg,total_pah_mg_kg,bap_limit_mg_kg,total_limit_mg_kg",
    "0.5;8;1;10|worst_share_pct=80.00;bap_share_pct=50.00;total_share_pct=80.00;"
    "verdict=pah_within_limits",
    "1.2;8;1;10|worst_share_pct=120.00;verdict=pah_over_limit",
    "dmfu-sachet-load|concentration_mg_kg,garment_kg,sachets,limit_mg_kg",
    "0.05;0.5;2;0.1|total_mg=0.0250;mg_per_sachet=0.0125;"
    "dmfu_share_of_limit_pct=50.00;verdict=dmfu_within_limit",
    "0.2;0.5;2;0.1|total_mg=0.1000;mg_per_sachet=0.0500;verdict=dmfu_over_limit",
    "cadmium-release-rate|released_ug,area_cm2,exposure_hours,limit_ug_cm2_week",
    "3.5;10;168;0.5|weekly_rate_ug_cm2=0.3500;cadmium_share_of_limit_pct=70.00;"
    "released_per_cm2_ug=0.3500;verdict=release_within_limit",
    "14;10;168;0.5|weekly_rate_ug_cm2=1.4000;cadmium_share_of_limit_pct=280.00;"
    "verdict=release_over_limit",
    "pesticide-weighted-residue|residue_a_mg_kg,residue_b_mg_kg,factor_b,limit_mg_kg",
    "0.3;0.2;2;1|weighted_mg_kg=0.7000;pesticide_share_of_limit_pct=70.00;"
    "residue_a_share_pct=42.86;verdict=weighted_within_limit",
    "0.6;0.3;2;1|weighted_mg_kg=1.2000;verdict=weighted_over_limit",
    "solvent-residue-decay|initial_mg_kg,hourly_loss_bp,hours,limit_mg_kg",
    "100;1000;10;40|remaining_mg_kg=34.8678;cleared_pct=65.13;"
    "verdict=residue_cleared",
    "100;1000;10;20|remaining_mg_kg=34.8678;verdict=residue_persists",
)

CHEMICAL_SCREEN_REFUSALS = refusal_rows(
    "apeo-sum-concentration|np_mg_kg=0;op_mg_kg=0;limit_mg_kg=100",
    "pah-marker-worst-share|bap_mg_kg=9;total_pah_mg_kg=8;bap_limit_mg_kg=1;"
    "total_limit_mg_kg=10",
    "solvent-residue-decay|initial_mg_kg=100;hourly_loss_bp=10000;hours=10;"
    "limit_mg_kg=40",
    "cadmium-release-rate|released_ug=3.5;area_cm2=0;exposure_hours=168;"
    "limit_ug_cm2_week=0.5",
)


@calc_cases(CHEMICAL_SCREEN_CASES, group="quality")
def test_chemical_screen_exact_outcomes() -> None:
    """Chemical screen case table above carries the exact assertions."""


@calc_refusals(CHEMICAL_SCREEN_REFUSALS)
def test_chemical_screen_refusals() -> None:
    """Chemical screen refusal table above carries the typed codes."""


PHYSICAL_LAB_CASES = calc_rows(
    "kubelka-munk-colour-strength|reflectance,standard_reflectance",
    "0.25;0.25|k_over_s=1.1250;standard_k_over_s=1.1250;strength_pct=100.00;"
    "verdict=strength_on_target",
    "0.2;0.25|k_over_s=1.6000;strength_pct=142.22;verdict=strength_off_target",
    "opacity-contrast-ratio|reflectance_black,reflectance_white",
    "92;96|opacity_pct=95.83;contrast_gap=4.0000;minimum_pct=95.00;verdict=opaque",
    "80;96|opacity_pct=83.33;verdict=translucent",
    "yellowness-index|tristimulus_x,tristimulus_y,tristimulus_z,max_yi",
    "90;92;80;35|yellowness_index=33.04;margin_to_max=1.96;x_minus_z=10.0000;"
    "verdict=white_enough",
    "90;92;60;35|yellowness_index=56.09;verdict=yellowed",
    "uv-protection-factor|uv_transmittance_bp,required_upf",
    "250;40|upf=40.0;blocked_pct=97.50;transmittance_pct=2.50;verdict=upf_held",
    "500;40|upf=20.0;verdict=upf_short",
    "thermal-resistance-clo|resistance_m2k_w,required_clo,delta_t_c",
    "0.31;2;10|clo=2.00;heat_flux_w_m2=32.26;verdict=insulation_held",
    "0.155;2;10|clo=1.00;heat_flux_w_m2=64.52;verdict=insulation_short",
    "evaporative-resistance-ret|ret_m2pa_w,required_ret,vapour_gradient_pa",
    "6;13;1000|moisture_flux_g_m2h=166.6667;margin_ret=7.0000;"
    "ret_share_of_required_pct=46.15;verdict=breathable",
    "20;13;1000|moisture_flux_g_m2h=50.0000;verdict=clammy",
    "drape-coefficient|draped_area_cm2,original_area_cm2,ring_area_cm2",
    "150;314;78|drape_coefficient_pct=30.51;draped_share_of_original_pct=47.77;"
    "annulus_cm2=236.0000;verdict=drape_fluid",
    "200;314;78|drape_coefficient_pct=51.69;verdict=drape_stiff",
    "fabric-compressibility|thickness_low_mm,thickness_high_mm,recovered_mm",
    "2;1.2;1.9|compression_pct=40.00;recovery_pct=95.00;thickness_loss_mm=0.1000;"
    "verdict=compressible_resilient",
    "2;1.9;1.6|compression_pct=5.00;recovery_pct=80.00;verdict=compression_flat",
    "absorbency-drop|drop_seconds,max_seconds,uptake_g,fabric_g",
    "3;5;0.8;2|uptake_g_per_g=0.4000;time_margin_seconds=2.0000;"
    "uptake_pct_of_fabric=40.00;verdict=absorbent",
    "9;5;0.8;2|time_margin_seconds=-4.0000;verdict=absorbency_slow",
)

PHYSICAL_LAB_REFUSALS = refusal_rows(
    "kubelka-munk-colour-strength|reflectance=1;standard_reflectance=0.25",
    "opacity-contrast-ratio|reflectance_black=96;reflectance_white=92",
    "uv-protection-factor|uv_transmittance_bp=0;required_upf=40",
    "drape-coefficient|draped_area_cm2=70;original_area_cm2=314;ring_area_cm2=78",
)


@calc_cases(PHYSICAL_LAB_CASES, group="quality")
def test_physical_lab_exact_outcomes() -> None:
    """Physical lab case table above carries the exact assertions."""


@calc_refusals(PHYSICAL_LAB_REFUSALS)
def test_physical_lab_refusals() -> None:
    """Physical lab refusal table above carries the typed codes."""


GARMENT_PERFORMANCE_CASES = calc_rows(
    "antimicrobial-log-reduction|control_cfu,treated_cfu,required_log",
    "1000000;1000;3|log_reduction=3.0000;reduction_pct=99.90;survivors=1000;"
    "verdict=antimicrobial_held",
    "1000000;10000;3|log_reduction=2.0000;verdict=antimicrobial_weak",
    "down-fill-power|volume_in3,mass_oz,required_fill_power",
    "2700;3;800|fill_power=900;margin=100;verdict=fill_held",
    "2100;3;800|fill_power=700;margin=-100;verdict=fill_flat",
    "feather-down-content|down_g,feather_g,other_g,claim_down_bp",
    "80;15;5;8000|down_pct=80.00;feather_pct=15.00;other_pct=5.00;"
    "verdict=content_held",
    "70;25;5;8000|down_pct=70.00;verdict=content_short",
    "chain-custody-claimable|certified_kg,total_kg,process_loss_bp,claim_bp",
    "900;1000;500;8000|claimable_kg=855.0000;claimable_share_pct=85.50;"
    "process_loss_kg=45.0000;verdict=claim_supported",
    "700;1000;500;8000|claimable_share_pct=66.50;verdict=claim_unsupported",
    "organic-content-shortfall|organic_kg,total_kg,claim_bp",
    "95;100;9500|organic_share_pct=95.00;shortfall_kg=0.0000;"
    "conventional_kg=5.0000;verdict=organic_claim_held",
    "80;100;9500|organic_share_pct=80.00;shortfall_kg=15.0000;"
    "verdict=organic_claim_short",
    "needle-damage-rate|holes,specimens,stitches_per_specimen,max_per_1000",
    "12;10;600;5|holes_per_1000_stitches=2.0000;holes_per_specimen=1.2000;"
    "total_stitches=6000;verdict=needle_damage_held",
    "60;10;600;5|holes_per_1000_stitches=10.0000;verdict=needle_damage_high",
    "seam-grin-opening|opening_mm,load_n,limit_mm",
    "1.5;50;2|margin_mm=0.5000;opening_per_newton_mm=0.0300;"
    "verdict=seam_closed",
    "3;50;2|margin_mm=-1.0000;verdict=seam_grins",
    "buttonhole-tear-margin|tear_force_n,button_diameter_mm,required_n",
    "120;15;100|margin_n=20.0000;force_per_mm_diameter=8.0000;margin_pct=20.00;"
    "verdict=buttonhole_holds",
    "80;15;100|margin_n=-20.0000;verdict=buttonhole_tears",
    "interlining-bond-retention|peel_force_n,washed_peel_force_n,width_cm,required_n_cm",
    "30;27;2;10|bond_n_cm=15.0000;washed_bond_n_cm=13.5000;retention_pct=90.00;"
    "verdict=bond_held",
    "30;18;2;10|washed_bond_n_cm=9.0000;retention_pct=60.00;verdict=bond_failed",
)

GARMENT_PERFORMANCE_REFUSALS = refusal_rows(
    "antimicrobial-log-reduction|control_cfu=1000;treated_cfu=2000;required_log=3",
    "chain-custody-claimable|certified_kg=1100;total_kg=1000;process_loss_bp=500;"
    "claim_bp=8000",
    "organic-content-shortfall|organic_kg=110;total_kg=100;claim_bp=9500",
    "interlining-bond-retention|peel_force_n=30;washed_peel_force_n=33;"
    "width_cm=2;required_n_cm=10",
)


@calc_cases(GARMENT_PERFORMANCE_CASES, group="quality")
def test_garment_performance_exact_outcomes() -> None:
    """Garment performance case table above carries the exact assertions."""


@calc_refusals(GARMENT_PERFORMANCE_REFUSALS)
def test_garment_performance_refusals() -> None:
    """Garment performance refusal table above carries the typed codes."""


COMPLIANCE_OPERATION_CASES = calc_rows(
    "audit-evidence-coverage|clauses,evidenced,critical_clauses,critical_evidenced",
    "50;48;10;10|audit_coverage_pct=96.00;critical_coverage_pct=100.00;"
    "unevidenced_clauses=2;verdict=evidence_complete",
    "50;48;10;9|critical_coverage_pct=90.00;verdict=evidence_gaps",
    "certificate-renewal-slack|days_to_expiry,audit_lead_days,remediation_days",
    "120;45;30|slack_days=45;total_lead_days=75;start_within_days=45;"
    "verdict=renewal_on_track",
    "60;45;30|slack_days=-15;start_within_days=0;verdict=renewal_at_risk",
    "supplier-report-validity|report_age_days,validity_days,tests,failed",
    "90;365;20;0|remaining_days=275;failed_share_pct=0.00;verdict=report_current",
    "400;365;20;0|remaining_days=-35;verdict=report_stale_or_failed",
    "90;365;20;2|failed_share_pct=10.00;verdict=report_stale_or_failed",
    "declaration-coverage|substances,declared,expired",
    "120;120;0|current_coverage_pct=100.00;current_declarations=120;"
    "undeclared_substances=0;verdict=declarations_current",
    "120;110;5|current_coverage_pct=87.50;undeclared_substances=15;"
    "verdict=declarations_gaps",
    "traceability-lot-linkage|lots,linked,unlinked_kg,total_kg",
    "40;40;0;1000|linkage_pct=100.00;unlinked_share_pct=0.00;unlinked_lots=0;"
    "verdict=lots_linked",
    "40;36;50;1000|linkage_pct=90.00;unlinked_share_pct=5.00;verdict=lots_unlinked",
    "label-claim-gap|claimed_bp,measured_bp,tolerance_bp",
    "8000;7800;500|gap_bp=-200;measured_pct=78.00;claimed_pct=80.00;"
    "verdict=claim_substantiated",
    "8000;7000;500|gap_bp=-1000;verdict=claim_overstated",
    "care-label-coverage|required_symbols,present,incorrect",
    "5;5;0|care_label_coverage_pct=100.00;correct_share_pct=100.00;missing_symbols=0;"
    "verdict=care_label_complete",
    "5;4;1|care_label_coverage_pct=80.00;correct_share_pct=60.00;verdict=care_label_incomplete",
    "origin-value-added|exworks_price,imported_inputs,threshold_bp",
    "100.00;35.00;6000|local_value_cents=6500;local_share_pct=65.00;"
    "margin_bp=500;verdict=origin_qualifies",
    "100.00;50.00;6000|local_share_pct=50.00;margin_bp=-1000;"
    "verdict=origin_fails",
    "worker-interview-coverage|workers,interviewed,offsite,required_bp",
    "500;100;20;2000|interview_coverage_pct=20.00;offsite_share_pct=20.00;"
    "not_interviewed=400;verdict=interview_coverage_held",
    "500;50;5;2000|interview_coverage_pct=10.00;verdict=interview_coverage_short",
)

COMPLIANCE_OPERATION_REFUSALS = refusal_rows(
    "audit-evidence-coverage|clauses=50;evidenced=51;critical_clauses=10;"
    "critical_evidenced=10",
    "supplier-report-validity|report_age_days=90;validity_days=365;tests=20;"
    "failed=21",
    "origin-value-added|exworks_price=100.00;imported_inputs=110.00;"
    "threshold_bp=6000",
    "worker-interview-coverage|workers=500;interviewed=100;offsite=120;"
    "required_bp=2000",
)


@calc_cases(COMPLIANCE_OPERATION_CASES, group="quality")
def test_compliance_operation_exact_outcomes() -> None:
    """Compliance operation case table above carries the exact assertions."""


@calc_refusals(COMPLIANCE_OPERATION_REFUSALS)
def test_compliance_operation_refusals() -> None:
    """Compliance operation refusal table above carries the typed codes."""
