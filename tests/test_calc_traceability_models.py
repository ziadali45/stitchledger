"""Traceability calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

TRACEABILITY_CASES = calc_rows(
    "label-print-capacity|labels,print_rate_per_minute,printers",
    "10000;50;2|elapsed_minutes=100.00;labels_per_hour=6000",
    "rfid-tag-cost-per-garment|tags,tag_cost,garments",
    "1000;0.08;1000|cents_per_garment=8;run_cost_cents=8000",
    "scan-accuracy-rate|scans,missed",
    "10000;50|accuracy_pct=99.50;verdict=scans_held",
    "passport-data-completeness|fields_present,fields_required",
    "18;20|completeness_pct=90.00;missing_fields=2",
    "chain-of-custody-coverage|lots_traced,lots_total",
    "95;100|coverage_pct=95.00;untraced_lots=5",
    "data-correction-workload|records,error_rate_bp,correction_minutes",
    "10000;200;5|expected_errors=200;correction_hours=16.67",
    "carton-scan-throughput|cartons,scan_seconds,cartons_per_hour_target",
    "480;15;200|cartons_per_hour=240.00;elapsed_hours=2.00",
    "supplier-audit-coverage|suppliers,audits_per_year,audit_days",
    "40;2;1.5|audit_days_per_year=120.00;audits_per_year=80",
    "claim-substantiation-rate|claims,substantiated",
    "50;40|substantiation_pct=80.00;verdict=claims_exposed",
    "document-review-workload|documents,pages_per_document,review_minutes_per_page",
    "100;10;3|review_hours=50.00;total_pages=1000",
    "style-data-entry-load|styles,data_points_per_style,minutes_per_point",
    "200;30;1|entry_hours=100.00;total_data_points=6000",
    "recall-exposure-cost|recalls,garments_affected,cost_per_garment",
    "2;5000;2.00|total_cost_cents=1000000;cost_per_recall_cents=500000",
)

TRACEABILITY_REFUSALS = refusal_rows(
    "scan-accuracy-rate|scans=100;missed=150",
    "passport-data-completeness|fields_present=25;fields_required=20",
)


@calc_cases(TRACEABILITY_CASES, "planning")
def test_traceability_cases() -> None:
    pass


@calc_refusals(TRACEABILITY_REFUSALS)
def test_traceability_refusals() -> None:
    pass
