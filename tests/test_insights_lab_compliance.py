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
