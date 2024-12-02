"""Exact outcomes for compliance-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_needle_control_missing_fragment_fails() -> None:
    needle_case = {
        "issued": "120",
        "intact_returned": "112",
        "broken_complete": "7",
        "broken_missing_fragment": "1",
    }
    needle_outcome = run_calc("needle-control-reconciliation", needle_case)
    assert needle_outcome["accounted"] == 120
    assert needle_outcome["unaccounted"] == 0
    assert needle_outcome["missing_fragments"] == 1
    assert str(needle_outcome["reconciled_pct"]) == "100.00"
    assert needle_outcome["verdict"] == "needle_control_failed"
    clean_case = {**needle_case, "intact_returned": "113", "broken_missing_fragment": "0"}
    clean_outcome = run_calc("needle-control-reconciliation", clean_case)
    assert clean_outcome["verdict"] == "needle_control_passed"
    over_case = {**needle_case, "intact_returned": "120"}
    assert_calc_refusal("needle-control-reconciliation", over_case, "out_of_range")


def test_metal_detector_weakest_channel_named() -> None:
    detector_case = {
        "ferrous_mm": "1.2",
        "ferrous_limit_mm": "1.5",
        "nonferrous_mm": "1.8",
        "nonferrous_limit_mm": "2.0",
        "stainless_mm": "2.6",
        "stainless_limit_mm": "2.5",
    }
    detector_outcome = run_calc("metal-detector-sensitivity", detector_case)
    assert str(detector_outcome["ferrous_margin_mm"]) == "0.30"
    assert str(detector_outcome["nonferrous_margin_mm"]) == "0.20"
    assert str(detector_outcome["stainless_margin_mm"]) == "-0.10"
    assert detector_outcome["weakest_channel"] == "stainless"
    assert detector_outcome["verdict"] == "detector_failed"
    passing_case = {**detector_case, "stainless_mm": "2.4"}
    passing_outcome = run_calc("metal-detector-sensitivity", passing_case)
    assert passing_outcome["verdict"] == "detector_passed"
    assert passing_outcome["weakest_channel"] == "stainless"


def test_wastewater_discharge_load_and_breach() -> None:
    effluent_case = {
        "flow_m3_per_day": "800",
        "cod_mg_per_litre": "250",
        "bod_mg_per_litre": "80",
        "tss_mg_per_litre": "60",
        "cod_limit_mg_per_litre": "200",
        "bod_limit_mg_per_litre": "100",
        "tss_limit_mg_per_litre": "100",
    }
    effluent_outcome = run_calc("wastewater-discharge-load", effluent_case)
    assert str(effluent_outcome["cod_kg_per_day"]) == "200.0000"
    assert str(effluent_outcome["bod_kg_per_day"]) == "64.0000"
    assert str(effluent_outcome["tss_kg_per_day"]) == "48.0000"
    assert str(effluent_outcome["total_load_kg_per_day"]) == "312.0000"
    assert effluent_outcome["exceedances"] == "cod"
    assert effluent_outcome["verdict"] == "discharge_breach"
    compliant_case = {**effluent_case, "cod_mg_per_litre": "180"}
    compliant_outcome = run_calc("wastewater-discharge-load", compliant_case)
    assert compliant_outcome["verdict"] == "discharge_compliant"
    assert compliant_outcome["exceedances"] == ""


def test_noise_exposure_dose_exchange_rate() -> None:
    noise_case = {"levels_dba": "95,85", "hours": "4,4"}
    noise_outcome = run_calc("noise-exposure-dose", noise_case)
    # 95 dBA allows 4 hours (100% dose); 85 dBA allows 16 (25%).
    assert str(noise_outcome["total_hours"]) == "8.00"
    assert str(noise_outcome["dose_pct"]) == "125.00"
    assert str(noise_outcome["twa_dba"]) == "91.61"
    assert str(noise_outcome["loudest_dba"]) == "95.00"
    assert noise_outcome["verdict"] == "noise_over_limit"
    quiet_outcome = run_calc("noise-exposure-dose", {"levels_dba": "85", "hours": "8"})
    assert str(quiet_outcome["dose_pct"]) == "50.00"
    assert quiet_outcome["verdict"] == "noise_within_limit"
    assert_calc_refusal(
        "noise-exposure-dose", {"levels_dba": "90,90", "hours": "20,20"}, "out_of_range"
    )
