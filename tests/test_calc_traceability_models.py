"""Traceability calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

TRACEABILITY_CASES = [
    (
        "label-print-capacity",
        {"labels": "10000", "print_rate_per_minute": "50", "printers": "2"},
        {"elapsed_minutes": "100.00", "labels_per_hour": 6000},
    ),
    (
        "rfid-tag-cost-per-garment",
        {"tags": "1000", "tag_cost": "0.08", "garments": "1000"},
        {"cents_per_garment": 8, "run_cost_cents": 8000},
    ),
    (
        "scan-accuracy-rate",
        {"scans": "10000", "missed": "50"},
        {"accuracy_pct": "99.50", "verdict": "scans_held"},
    ),
    (
        "passport-data-completeness",
        {"fields_present": "18", "fields_required": "20"},
        {"completeness_pct": "90.00", "missing_fields": 2},
    ),
    (
        "chain-of-custody-coverage",
        {"lots_traced": "95", "lots_total": "100"},
        {"coverage_pct": "95.00", "untraced_lots": 5},
    ),
    (
        "data-correction-workload",
        {"records": "10000", "error_rate_bp": "200", "correction_minutes": "5"},
        {"expected_errors": 200, "correction_hours": "16.67"},
    ),
    (
        "carton-scan-throughput",
        {"cartons": "480", "scan_seconds": "15", "cartons_per_hour_target": "200"},
        {"cartons_per_hour": "240.00", "elapsed_hours": "2.00"},
    ),
    (
        "supplier-audit-coverage",
        {"suppliers": "40", "audits_per_year": "2", "audit_days": "1.5"},
        {"audit_days_per_year": "120.00", "audits_per_year": 80},
    ),
    (
        "claim-substantiation-rate",
        {"claims": "50", "substantiated": "40"},
        {"substantiation_pct": "80.00", "verdict": "claims_exposed"},
    ),
    (
        "document-review-workload",
        {"documents": "100", "pages_per_document": "10", "review_minutes_per_page": "3"},
        {"review_hours": "50.00", "total_pages": 1000},
    ),
    (
        "style-data-entry-load",
        {"styles": "200", "data_points_per_style": "30", "minutes_per_point": "1"},
        {"entry_hours": "100.00", "total_data_points": 6000},
    ),
    (
        "recall-exposure-cost",
        {"recalls": "2", "garments_affected": "5000", "cost_per_garment": "2.00"},
        {"total_cost_cents": 1000000, "cost_per_recall_cents": 500000},
    ),
]

TRACEABILITY_REFUSALS = [
    ("scan-accuracy-rate", {"scans": "100", "missed": "150"}),
    ("passport-data-completeness", {"fields_present": "25", "fields_required": "20"}),
]


@calc_cases(TRACEABILITY_CASES, "planning")
def test_traceability_cases() -> None:
    pass


@calc_refusals(TRACEABILITY_REFUSALS)
def test_traceability_refusals() -> None:
    pass
