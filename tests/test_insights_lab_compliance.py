"""Laboratory and compliance insight reports: exact seeded outcomes."""

from __future__ import annotations

from tests.conftest import Cli, assert_reports, cut_plan, inspect_roll_ok, only_row, report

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
    factory.fabric_roll(
        "R-LAB", supplier="Acme Mills", length_m="500", received_date="2026-02-01"
    )
    factory.fabric_test(
        "FT-SHRINK-FAIL", roll_id="R-LAB", kind="shrinkage",
        result_value="-5", limit_value="4",
    )
    factory.ok("fabric-test verdict", key="FT-SHRINK-FAIL")
    factory.fabric_test(
        "FT-SHRINK-PASS", roll_id="R-LAB", kind="shrinkage",
        result_value="-2", limit_value="4",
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
    only_row(
        report(factory, "lab-failures-by-supplier-kind"),
        supplier="Acme Mills", kind="shrinkage", failures=1,
        avg_result="-5.00", highest_limit="4",
    )
    only_row(
        report(factory, "lab-open-tests-by-supplier"),
        supplier="Acme Mills", open_tests=1, oldest_roll="2026-02-01",
        oldest_age_days=47,
    )


def test_lab_margin_untested_and_retest(factory: Cli) -> None:
    seed_lab(factory)
    only_row(
        report(factory, "lab-result-margin-by-kind"),
        kind="shrinkage", tests=2, passed=1, failed=1,
        avg_result_minus_limit="-7.50",
    )
    only_row(
        report(factory, "rolls-without-lab-tests"),
        fabric_code="FAB-1", supplier="Beta Textiles", untested_rolls=1,
        length_m="100",
    )
    only_row(
        report(factory, "lab-retest-kinds-by-roll"),
        roll="R-LAB", kind="shrinkage", tests=2, verdicts=2, failures=1,
    )


def test_inspection_reject_and_critical_defects(factory: Cli) -> None:
    factory.inspection("INS-LAB")
    factory.defect_record(
        inspection_id="INS-LAB", defect_code="broken-needle", category="stitching",
        count=3, severity="critical",
    )
    factory.ok(
        "inspection result", key="INS-LAB", defects_found=20, inspector="Nadia",
        inspected_date="2026-03-15",
    )
    only_row(
        report(factory, "inspection-reject-share-by-kind-month"),
        kind="final", inspected_month="2026-03", inspections=1, rejected=1,
        reject_bp=10000, defects=20,
    )
    only_row(
        report(factory, "defect-critical-by-buyer-category"),
        buyer="B-01", category="stitching", critical_defects=3, inspections=1,
    )


def test_rework_repeat_defect_by_bundle(factory: Cli) -> None:
    cut_plan(factory, "CP-LAB", planned_qty=100)
    factory.bundle("BND-LAB", cut_plan_id="CP-LAB", quantity=50)
    factory.rework_order(
        "RW-LAB-1", bundle_id="BND-LAB", defect_code="open-seam", quantity=5,
        opened_date="2026-03-10",
    )
    factory.rework_order(
        "RW-LAB-2", bundle_id="BND-LAB", defect_code="open-seam", quantity=7,
        opened_date="2026-03-17",
    )
    only_row(
        report(factory, "rework-repeat-defect-by-bundle"),
        bundle="BND-LAB", defect_code="open-seam", rework_orders=2, pieces=12,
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
        "FND-COMP", category="safety", severity="critical",
        description="Blocked exit", due_date="2026-03-01",
    )
    factory.capa_action(
        "CAPA-OVER", finding_id="FND-COMP", action="Clear exit", owner="Rahim",
        due_date="2026-03-10",
    )
    factory.audit_finding(
        "FND-NOCAPA", category="quality", severity="major",
        description="Needle log gaps", due_date="2026-04-01",
    )
    only_row(
        report(factory, "capa-overdue-by-severity-owner"),
        severity="critical", owner="Rahim", overdue_actions=1,
        oldest_due="2026-03-10", max_days_overdue=10,
    )
    only_row(
        report(factory, "findings-without-capa-by-buyer"),
        buyer="B-01", severity="major", findings=1, earliest_due="2026-04-01",
    )
    bands = {
        (row["category"], row["due_band"]): row
        for row in report(factory, "findings-due-band-by-category")["rows"]
    }
    assert bands[("safety", "overdue")]["critical"] == 1
    assert bands[("quality", "due_30d")]["findings"] == 1


def test_certificate_chemical_sample_and_operator_reports(factory: Cli) -> None:
    factory.certificate(
        "CERT-COMP", kind="organic", issuer="Example Audits",
        issued_date="2025-06-01", expiry_date="2026-05-01",
    )
    factory.create(
        "chemical-restriction", "CHEM-FORM", substance="formaldehyde",
        limit_value="75", unit="mg/kg", applies_to="babywear",
    )
    factory.create(
        "chemical-restriction", "CHEM-AZO", substance="azo_dyes",
        limit_value="30", unit="mg/kg", applies_to="babywear",
    )
    factory.sample(
        "SMP-COMP", kind="fit", sent_date="2026-03-01", due_date="2026-03-12"
    )
    factory.fit_comment(
        "FC-COMP", sample_id="SMP-COMP", area="sleeve",
        comment="Sleeve pitch twisted", severity="critical",
    )
    factory.operator_certification(
        "CERT-OP-COMP", operator_code="OP-9", skill="quality", level="advanced",
        issued_date="2025-04-01", expiry_date="2026-04-15",
    )
    only_row(
        report(factory, "certificates-expiring-90d-by-issuer"),
        issuer="Example Audits", kind="organic", certificates=1,
        soonest_expiry="2026-05-01", days_to_soonest=42,
    )
    only_row(
        report(factory, "chemical-limits-by-applies-unit"),
        applies_to="babywear", unit="mg/kg", restrictions=2,
        tightest_limit="30", loosest_limit="75", substances=2,
    )
    only_row(
        report(factory, "samples-critical-comments-by-style"),
        style="ST-100", kind="fit", critical_comments=1, highest_round=1,
        earliest_due="2026-03-12",
    )
    only_row(
        report(factory, "operator-certs-expiring-90d-by-skill"),
        skill="quality", level="advanced", certifications=1,
        soonest_expiry="2026-04-15", operators=1,
    )


def test_capa_evidence_missing_by_owner(factory: Cli) -> None:
    factory.audit_finding(
        "FND-EV", category="documentation", description="Missing records",
        due_date="2026-04-01",
    )
    factory.capa_action(
        "CAPA-EV", finding_id="FND-EV", action="File records", owner="Mina",
        due_date="2026-03-12",
    )
    factory.ok("capa-action transition", key="CAPA-EV", to="in_progress")
    factory.ok("capa-action transition", key="CAPA-EV", to="done")
    only_row(
        report(factory, "capa-evidence-missing-by-owner"),
        owner="Mina", actions=1, earliest_due="2026-03-12",
        verified_without_evidence=0,
    )
