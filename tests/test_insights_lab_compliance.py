"""Laboratory and compliance insight reports: exact seeded outcomes."""

from __future__ import annotations

from tests.conftest import Cli, assert_reports, check, cut_plan, inspect_roll_ok, report

LAB_REPORT_NAMES = [
    "lab-failures-by-supplier-kind",
    "lab-open-tests-by-supplier",
    "lab-result-margin-by-kind",
    "rolls-without-lab-tests",
    "lab-retest-kinds-by-roll",
    "inspection-reject-share-by-kind-month",
    "defect-critical-by-buyer-category",
    "rework-repeat-defect-by-bundle",
]


def seed_lab(factory: Cli) -> None:
    factory.fabric_roll("R-LAB", supplier="Acme Mills", length_m="500", received_date="2026-02-01")
    factory.fabric_test(
        "FT-SHRINK-FAIL", roll_id="R-LAB", kind="shrinkage", result_value="-5", limit_value="4"
    )
    factory.ok("fabric-test verdict", key="FT-SHRINK-FAIL")
    factory.fabric_test(
        "FT-SHRINK-PASS", roll_id="R-LAB", kind="shrinkage", result_value="-2", limit_value="4"
    )
    factory.ok("fabric-test verdict", key="FT-SHRINK-PASS")
    factory.fabric_test(
        "FT-PH-OPEN", roll_id="R-LAB", kind="ph", result_value="7.5", limit_value="1"
    )
    factory.fabric_roll("R-UNTESTED", supplier="Beta Textiles", length_m="100")
    inspect_roll_ok(factory, code="R-UNTESTED", metres="100")


def test_lab_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, LAB_REPORT_NAMES)


def test_lab_failures_and_open_tests(factory: Cli) -> None:
    seed_lab(factory)
    check(
        factory,
        "lab-failures-by-supplier-kind",
        supplier="Acme Mills",
        kind="shrinkage",
        failures=1,
        avg_result="-5.00",
        highest_limit="4",
    )
    check(
        factory,
        "lab-open-tests-by-supplier",
        supplier="Acme Mills",
        open_tests=1,
        oldest_roll="2026-02-01",
        oldest_age_days=47,
    )

    check(
        factory,
        "lab-result-margin-by-kind",
        kind="shrinkage",
        tests=2,
        passed=1,
        failed=1,
        avg_result_minus_limit="-7.50",
    )
    check(
        factory,
        "rolls-without-lab-tests",
        fabric_code="FAB-1",
        supplier="Beta Textiles",
        untested_rolls=1,
        length_m="100",
    )
    check(
        factory,
        "lab-retest-kinds-by-roll",
        roll="R-LAB",
        kind="shrinkage",
        tests=2,
        verdicts=2,
        failures=1,
    )


def test_inspection_reject_and_critical_defects(factory: Cli) -> None:
    factory.inspection("INS-LAB")
    factory.defect_record(
        inspection_id="INS-LAB",
        defect_code="broken-needle",
        category="stitching",
        count=3,
        severity="critical",
    )
    factory.ok(
        "inspection result",
        key="INS-LAB",
        defects_found=20,
        inspector="Nadia",
        inspected_date="2026-03-15",
    )
    check(
        factory,
        "inspection-reject-share-by-kind-month",
        kind="final",
        inspected_month="2026-03",
        inspections=1,
        rejected=1,
        reject_bp="10000",
        defects=20,
    )
    check(
        factory,
        "defect-critical-by-buyer-category",
        buyer="B-01",
        category="stitching",
        critical_defects=3,
        inspections=1,
    )


def test_rework_repeat_defect_by_bundle(factory: Cli) -> None:
    cut_plan(factory, "CP-LAB", planned_qty=100)
    factory.bundle("BND-LAB", cut_plan_id="CP-LAB", quantity=50)
    factory.rework_order(
        "RW-LAB-1",
        bundle_id="BND-LAB",
        defect_code="open-seam",
        quantity=5,
        opened_date="2026-03-10",
    )
    factory.rework_order(
        "RW-LAB-2",
        bundle_id="BND-LAB",
        defect_code="open-seam",
        quantity=7,
        opened_date="2026-03-17",
    )
    check(
        factory,
        "rework-repeat-defect-by-bundle",
        bundle="BND-LAB",
        defect_code="open-seam",
        rework_orders=2,
        pieces=12,
        first_opened="2026-03-10",
    )


COMPLIANCE_REPORT_NAMES = [
    "capa-overdue-by-severity-owner",
    "findings-without-capa-by-buyer",
    "certificates-expiring-90d-by-issuer",
    "chemical-limits-by-applies-unit",
    "samples-critical-comments-by-style",
    "operator-certs-expiring-90d-by-skill",
    "findings-due-band-by-category",
    "capa-evidence-missing-by-owner",
]


def test_compliance_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, COMPLIANCE_REPORT_NAMES)


def test_capa_overdue_and_findings_without_capa(factory: Cli) -> None:
    factory.audit_finding(
        "FND-COMP",
        category="safety",
        severity="critical",
        description="Blocked exit",
        due_date="2026-03-01",
    )
    factory.capa_action(
        "CAPA-OVER",
        finding_id="FND-COMP",
        action="Clear exit",
        owner="Rahim",
        due_date="2026-03-10",
    )
    factory.audit_finding(
        "FND-NOCAPA",
        category="quality",
        severity="major",
        description="Needle log gaps",
        due_date="2026-04-01",
    )
    check(
        factory,
        "capa-overdue-by-severity-owner",
        severity="critical",
        owner="Rahim",
        overdue_actions=1,
        oldest_due="2026-03-10",
        max_days_overdue=10,
    )
    check(
        factory,
        "findings-without-capa-by-buyer",
        buyer="B-01",
        severity="major",
        findings=1,
        earliest_due="2026-04-01",
    )
    bands = {
        (row["category"], row["due_band"]): row
        for row in report(factory, "findings-due-band-by-category")["rows"]
    }
    assert bands[("safety", "overdue")]["critical"] == 1
    assert bands[("quality", "due_30d")]["findings"] == 1


def test_certificate_chemical_sample_and_operator_reports(factory: Cli) -> None:
    factory.certificate(
        "CERT-COMP",
        kind="organic",
        issuer="Example Audits",
        issued_date="2025-06-01",
        expiry_date="2026-05-01",
    )
    factory.create(
        "chemical-restriction",
        "CHEM-FORM",
        substance="formaldehyde",
        limit_value="75",
        unit="mg/kg",
        applies_to="babywear",
    )
    factory.create(
        "chemical-restriction",
        "CHEM-AZO",
        substance="azo_dyes",
        limit_value="30",
        unit="mg/kg",
        applies_to="babywear",
    )
    factory.sample("SMP-COMP", kind="fit", sent_date="2026-03-01", due_date="2026-03-12")
    factory.fit_comment(
        "FC-COMP",
        sample_id="SMP-COMP",
        area="sleeve",
        comment="Sleeve pitch twisted",
        severity="critical",
    )
    factory.operator_certification(
        "CERT-OP-COMP",
        operator_code="OP-9",
        skill="quality",
        level="advanced",
        issued_date="2025-04-01",
        expiry_date="2026-04-15",
    )
    check(
        factory,
        "certificates-expiring-90d-by-issuer",
        issuer="Example Audits",
        kind="organic",
        certificates=1,
        soonest_expiry="2026-05-01",
        days_to_soonest=42,
    )
    check(
        factory,
        "chemical-limits-by-applies-unit",
        applies_to="babywear",
        unit="mg/kg",
        restrictions=2,
        tightest_limit="30",
        loosest_limit="75",
        substances=2,
    )
    check(
        factory,
        "samples-critical-comments-by-style",
        style="ST-100",
        kind="fit",
        critical_comments=1,
        highest_round=1,
        earliest_due="2026-03-12",
    )
    check(
        factory,
        "operator-certs-expiring-90d-by-skill",
        skill="quality",
        level="advanced",
        certifications=1,
        soonest_expiry="2026-04-15",
        operators=1,
    )


def test_capa_evidence_missing_by_owner(factory: Cli) -> None:
    factory.audit_finding(
        "FND-EV", category="documentation", description="Missing records", due_date="2026-04-01"
    )
    factory.capa_action(
        "CAPA-EV", finding_id="FND-EV", action="File records", owner="Mina", due_date="2026-03-12"
    )
    factory.ok("capa-action transition", key="CAPA-EV", to="in_progress")
    factory.ok("capa-action transition", key="CAPA-EV", to="done")
    check(
        factory,
        "capa-evidence-missing-by-owner",
        owner="Mina",
        actions=1,
        earliest_due="2026-03-12",
        verified_without_evidence=0,
    )


QUALITY_OPERATION_REPORT_NAMES = [
    "finishing-rework-by-process-order",
    "production-dhu-by-line-week",
    "bundle-open-by-colour-size-stage",
    "cut-plan-efficiency-by-order-status",
    "roll-points-band-by-supplier",
    "reservation-held-by-shade-lot",
    "trim-stock-by-unit-status",
]


def test_quality_operation_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, QUALITY_OPERATION_REPORT_NAMES)


def test_finishing_rework_and_production_dhu(factory: Cli) -> None:
    factory.finishing_entry(
        "FIN-QOPS", process="press", quantity=200, defects=6, entry_date="2026-03-18"
    )
    factory.ok("finishing-entry transition", key="FIN-QOPS", to="rework")
    factory.production_entry(
        entry_date="2026-03-02", hour=9, produced=500, defects=10, operators_present=25
    )
    factory.production_entry(
        entry_date="2026-03-03", hour=9, produced=500, defects=5, operators_present=25
    )
    check(
        factory,
        "finishing-rework-by-process-order",
        process="press",
        po="PO-1",
        entries=1,
        pieces=200,
        defects=6,
        earliest_entry="2026-03-18",
    )
    check(
        factory,
        "production-dhu-by-line-week",
        line="L-1",
        entry_week="2026-09",
        produced=1000,
        defects=15,
        dhu_bp="150",
    )


def test_bundle_cutplan_and_roll_points(factory: Cli) -> None:
    cut_plan(factory, "CP-QOPS", planned_qty=100, efficiency_bp=8200)
    cut_plan(factory, "CP-QOPS-2", planned_qty=100, efficiency_bp=7800)
    factory.bundle("BND-QOPS", cut_plan_id="CP-QOPS", quantity=50)
    factory.fabric_roll("R-POINTS", supplier="Acme Mills", length_m="100")
    factory.ok(
        "fabric-roll inspect",
        key="R-POINTS",
        inspected_m="100",
        points="50",
        length_yards="110",
        width_inches="71",
    )
    bundle_rows = report(factory, "bundle-open-by-colour-size-stage")["rows"]
    assert bundle_rows[0]["colour"] == "navy"
    assert bundle_rows[0]["pieces"] == 50
    check(
        factory,
        "cut-plan-efficiency-by-order-status",
        po="PO-1",
        status="planned",
        plans=2,
        planned_pieces=200,
        avg_efficiency_bp="8000",
        worst_efficiency_bp=7800,
    )
    check(
        factory,
        "roll-points-band-by-supplier",
        supplier="Acme Mills",
        points_band="points_over_40",
        rolls=1,
        length_m="100",
        points=50,
    )


def test_reservation_shade_lot_and_trim_stock(factory: Cli) -> None:
    inspect_roll_ok(factory)
    factory.reservation("RSV-QOPS", metres="100")
    factory.create(
        "trim-stock",
        "TRM-QOPS",
        item_code="ZIP-1",
        description="Zips",
        quantity=100,
        unit="piece",
        unit_cost_cents="0.10",
    )
    factory.create(
        "trim-stock",
        "TRM-EMPTY",
        item_code="BTN-1",
        description="Buttons",
        quantity=0,
        unit="piece",
        unit_cost_cents="0.05",
    )
    check(
        factory,
        "reservation-held-by-shade-lot",
        shade_lot="S1",
        colour="navy",
        reservations=1,
        held_metres="100",
        earliest_ship="2026-04-01",
    )
    check(
        factory,
        "trim-stock-by-unit-status",
        unit="piece",
        status="available",
        items=2,
        quantity=100,
        value_cents=1000,
        empty_items=1,
    )


LABEL_SAMPLE_REPORT_NAMES = [
    "label-void-by-prefix-kind",
    "sample-rounds-by-style-kind-status",
    "grade-tolerance-by-measurement",
    "barcode-by-category-status",
    "wash-outcome-by-recipe-process",
    "maintenance-inspection-overdue-by-kind",
    "subcontract-rejected-by-vendor-process",
]


def test_label_sample_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, LABEL_SAMPLE_REPORT_NAMES)


def test_label_void_and_sample_rounds(factory: Cli) -> None:
    factory.label_batch("LB-VOID", kind="piece", prefix="PCE", label_count=100)
    factory.ok("label-batch void", key="LB-VOID", reason="misprint")
    factory.sample("SMP-LS", kind="fit", sent_date="2026-03-01", due_date="2026-03-10")
    check(
        factory,
        "label-void-by-prefix-kind",
        prefix="PCE",
        kind="piece",
        void_batches=1,
        void_labels=100,
        void_reasons=1,
    )
    check(
        factory,
        "sample-rounds-by-style-kind-status",
        style="ST-100",
        kind="fit",
        status="sent",
        samples=1,
        highest_round=1,
        earliest_sent="2026-03-01",
        overdue_sent=1,
    )


def test_grade_barcode_and_wash_reports(factory: Cli) -> None:
    factory.grade_rule(measurement="chest", base_value="100", grade_step="4", tolerance="1")
    factory.grade_rule(
        measurement="chest", size="L", base_value="104", grade_step="4", tolerance="1.5"
    )
    factory.barcode_assignment("BC-LS")
    factory.wash_recipe("WR-LS", name="Enzyme", target_shrinkage_bp=300)
    factory.wash_batch("WB-LS", recipe_id="WR-LS", quantity=100, garment_weight_kg="30")
    check(
        factory,
        "grade-tolerance-by-measurement",
        measurement="chest",
        rules=2,
        styles=1,
        tightest_tolerance="1",
        loosest_tolerance="1.5",
        avg_grade_step="4.00",
    )
    check(
        factory,
        "barcode-by-category-status",
        category="knit_top",
        status="active",
        barcodes=1,
        styles=1,
        colours=1,
    )
    check(
        factory,
        "wash-outcome-by-recipe-process",
        process="enzyme",
        status="planned",
        batches=1,
        pieces=100,
        avg_shrinkage_bp="0.00",
        avg_target_bp="300.00",
    )


def test_maintenance_and_subcontract_reports(factory: Cli) -> None:
    factory.machine("M-LS", name="Overlock 1", kind="overlock")
    factory.maintenance_job(
        "MJ-LS", machine_id="M-LS", kind="inspection", scheduled_date="2026-03-10"
    )
    factory.subcontract_order(
        "SUB-LS", vendor="Wash Co", process="washing", quantity=100, rate_cents_per_piece="0.30"
    )
    factory.ok("subcontract-order receive", key="SUB-LS", received=90, rejected=5)
    check(
        factory,
        "maintenance-inspection-overdue-by-kind",
        machine_kind="overlock",
        overdue_jobs=1,
        oldest_scheduled="2026-03-10",
        max_days_overdue=10,
    )
    check(
        factory,
        "subcontract-rejected-by-vendor-process",
        vendor="Wash Co",
        process="washing",
        orders=1,
        sent=100,
        received=90,
        rejected=5,
        rejected_bp="500",
    )
