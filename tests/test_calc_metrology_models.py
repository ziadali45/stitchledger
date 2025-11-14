"""Metrology calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

METROLOGY_CASES = calc_rows(
    "gauge-repeatability-share|repeatability_sd,process_sd",
    "0.3;0.4|gauge_share_pct=36.00;total_sd=0.5000;verdict=gauge_noisy",
    "measurement-uncertainty-budget|uncertainty,tolerance_width",
    "0.2;1.0|uncertainty_share_pct=20.00;usable_tolerance=0.6000",
    "calibration-workload|instruments,interval_days,calibration_minutes",
    "50;90;30|labour_hours_per_year=101.39;verdict=calibration_heavy",
    "tolerance-consumption|measured,tolerance_low,tolerance_high",
    "10.5;10;11|position_pct=50.00;verdict=centred",
    "mean-measurement-error|sample_sd,sample_size",
    "2;16|standard_error=0.5000;margin_95=1.0000",
    "instrument-resolution-adequacy|resolution,tolerance_width",
    "0.1;2|discrimination_ratio=20.00;verdict=resolution_adequate",
    "measurement-bias-share|bias,tolerance_width",
    "0.15;1.0|bias_share_pct=15.00;verdict=bias_large",
    "gauge-study-workload|operators,parts,trials,minutes_per_measurement",
    "3;10;3;2|measurements=90;labour_hours=3.00",
    "instrument-drift-projection|drift_per_month,tolerance_width,months",
    "0.02;1.0;6|total_drift=0.1200;drift_share_pct=12.00;verdict=drift_held",
    "process-capability-index|spec_low,spec_high,process_mean,process_sd",
    "9;11;10;0.25|cpk=1.3333;verdict=capable",
    "defects-per-million-opportunities|defects,units,opportunities_per_unit",
    "50;1000;20|dpmo=2500.00;verdict=dpmo_held",
    "first-pass-yield-rate|first_pass,total",
    "920;1000|first_pass_yield_pct=92.00;rework_units=80",
)

METROLOGY_REFUSALS = refusal_rows(
    "tolerance-consumption|measured=10;tolerance_low=11;tolerance_high=10",
    "gauge-repeatability-share|repeatability_sd=0;process_sd=0.4",
    "first-pass-yield-rate|first_pass=1100;total=1000",
)


@calc_cases(METROLOGY_CASES, "quality")
def test_metrology_cases() -> None:
    pass


@calc_refusals(METROLOGY_REFUSALS)
def test_metrology_refusals() -> None:
    pass
