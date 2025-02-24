"""Round-6 insight reports run on the seeded factory and answer exactly."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, assert_reports

ROUND6_REPORTS = [
    "buyer-payment-terms-exposure",
    "style-development-pipeline",
    "order-lead-time-by-buyer",
    "po-matrix-size-spread",
    "bom-wastage-by-style",
    "operation-smv-by-machine",
    "fabric-width-gsm-stock",
    "trim-stock-by-unit",
    "reservation-held-by-ship-week",
    "cut-plan-marker-yield",
    "bundle-stage-colour-mix",
    "line-operator-efficiency-bands",
    "production-operator-productivity",
    "inspection-sample-coverage",
    "defect-critical-share-by-category",
    "rework-open-by-defect-age",
    "carton-weight-by-colour-status",
    "shipment-method-month-quantity",
    "invoice-unpaid-by-due-month",
    "certificate-scope-expiry",
    "tna-slip-by-owner",
    "capa-evidence-gaps",
    "grade-tolerance-spread",
    "fabric-test-verdict-by-kind",
    "remnant-usable-by-shade",
    "finishing-defect-rate-by-process",
    "shipment-carton-link-coverage",
    "lc-milestone-value-by-month",
    "chemical-restriction-by-applies",
    "booking-transit-by-carrier",
    "freight-transit-by-carrier",
    "label-void-rate-by-kind",
    "barcode-size-coverage-by-style",
    "wash-shrinkage-vs-target",
    "machine-line-coverage",
    "maintenance-downtime-cost-by-machine",
]


def report(factory: Cli, name: str, as_of: str = "2026-03-20") -> dict:
    return factory.ok("report run", name=name, as_of=as_of)


def test_every_round6_report_runs_on_seeded_factory(factory: Cli) -> None:
    assert_reports(factory, ROUND6_REPORTS)


def test_matrix_spread_counts_seeded_sizes(factory: Cli) -> None:
    payload = report(factory, "po-matrix-size-spread")
    row = next(item for item in payload["rows"] if item["po"] == "PO-1")
    assert row["sizes"] == 3
    assert row["colours"] == 1
    assert row["matrix_pieces"] == 1000
    assert row["largest_cell"] == 500


def test_buyer_exposure_values_seeded_order(factory: Cli) -> None:
    payload = report(factory, "buyer-payment-terms-exposure")
    row = next(item for item in payload["rows"] if item["buyer"] == "B-01")
    assert row["orders"] == 1
    # 1000 pieces at 6.25 = 625000 cents, exact integer money.
    assert row["value_cents"] == 625000


def test_capa_evidence_gap_names_done_without_evidence(factory: Cli) -> None:
    factory.audit_finding(
        "FND-9",
        category="quality",
        severity="major",
        description="evidence gap finding",
        due_date="2026-04-15",
    )
    factory.capa_action(
        "CAPA-9", finding_id="FND-9", action="Correct the gap", owner="amina", due_date="2026-04-01"
    )
    factory.ok("capa-action transition", key="CAPA-9", to="in_progress")
    factory.ok("capa-action transition", key="CAPA-9", to="done")
    payload = report(factory, "capa-evidence-gaps")
    assert [row["capa"] for row in payload["rows"]] == ["CAPA-9"]
    assert payload["rows"][0]["severity"] == "major"


def test_shipment_link_coverage_counts_linked_pieces(factory: Cli) -> None:
    factory.carton("CTN-1", quantity=400, gross_weight_kg="16")
    factory.carton("CTN-2", quantity=600, gross_weight_kg="24")
    accept_final(factory)
    factory.shipment("SHP-1", quantity=1000)
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    payload = report(factory, "shipment-carton-link-coverage")
    row = next(item for item in payload["rows"] if item["shipment"] == "SHP-1")
    assert row["declared_pieces"] == 1000
    assert row["linked_cartons"] == 1
    assert row["linked_pieces"] == 400


def test_wash_shrinkage_over_target_counts_batches(factory: Cli) -> None:
    factory.wash_recipe("WR-9", target_shrinkage_bp=300)
    factory.wash_batch("WB-9", recipe_id="WR-9", quantity=100)
    factory.ok("wash-batch transition", key="WB-9", to="running")
    factory.ok("wash-batch complete", key="WB-9", shrinkage_bp=450, completed_date="2026-03-10")
    payload = report(factory, "wash-shrinkage-vs-target")
    row = next(item for item in payload["rows"] if item["process"] == "enzyme")
    assert row["batches"] >= 1
    assert row["over_target"] >= 1
