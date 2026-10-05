"""Pipeline data-quality assertions: pass, fail and exit contract."""

from __future__ import annotations

import sqlite3

from tests.conftest import Cli, cut_plan, operator, produce


def legacy_row(factory: Cli, sql: str, params: tuple[object, ...] = ()) -> None:
    """Write a row the domain guards would refuse today.

    Assertions exist for data that arrived without those guards
    (legacy imports, hand-edited bundles), so the violating row is
    seeded directly and the assertion must still catch it.
    """
    with sqlite3.connect(factory.db_path) as conn:
        conn.execute(sql, params)


def dq_fails(factory: Cli, kind: str, key: str, as_of: str = "2026-03-20") -> None:
    """Run one assertion and pin its fail verdict and violation count."""
    run = factory.negative("pipeline run", kind=kind, as_of=as_of)
    assert run["summary"]["assertion"] == "fail"
    assert run["summary"][key] == 1


def legacy_dq_fails(
    factory: Cli, sql: str, kind: str, key: str, params: tuple[object, ...] = ()
) -> None:
    """Seed one legacy violating row, then pin the assertion failure."""
    legacy_row(factory, sql, params)
    dq_fails(factory, kind, key)


def test_dq_matrix_passes_without_lines(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    assert run["summary"]["assertion"] == "pass"
    assert run["summary"]["orders_matrix_mismatch"] == 0


def test_dq_matrix_fails_on_mismatched_lines(factory: Cli) -> None:
    factory.po_line(colour="black", size="XL", quantity=400)
    run = factory.negative("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    assert run["summary"]["assertion"] == "fail"
    assert run["summary"]["orders_matrix_mismatch"] == 1


def test_dq_cartons_fails_when_overpacked(factory: Cli) -> None:
    factory.carton(quantity=1001, gross_weight_kg="210")
    run = factory.negative("pipeline run", kind="dq_cartons", as_of="2026-03-20")
    assert run["summary"]["orders_overpacked"] == 1


def test_dq_production_passes_clean(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="dq_production", as_of="2026-03-20")
    assert run["summary"]["assertion"] == "pass"


def test_watch_kinds_still_answer_zero(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="due_work", as_of="2026-03-20")
    assert "assertion" not in run["summary"]


def test_dq_ship_window_fails_when_ship_precedes_order(factory: Cli) -> None:
    factory.purchase_order("PO-EARLY", quantity=100, order_date="2026-03-10")
    legacy_dq_fails(
        factory,
        "UPDATE purchase_orders SET ship_date = ? WHERE code = ?",
        "dq_ship_window",
        "orders_ship_before_order",
        ("2026-03-01", "PO-EARLY"),
    )


def test_dq_shipment_quantity_fails_when_overshipped(factory: Cli, final_accepted: Cli) -> None:
    factory.carton("CTN-SHIP", quantity=1000)
    factory.shipment("SH-1", quantity=700)
    legacy_dq_fails(
        factory,
        "UPDATE shipments SET quantity = 1100 WHERE code = ?",
        "dq_shipment_quantity",
        "orders_overshipped",
        ("SH-1",),
    )


def test_dq_carton_double_shipped_fails(factory: Cli, final_accepted: Cli) -> None:
    factory.carton("CTN-DQ", quantity=10)
    factory.shipment("SH-A", quantity=10)
    factory.ok("shipment link-cartons", key="SH-A", carton_codes="CTN-DQ")
    legacy_row(
        factory,
        "INSERT INTO shipments (code, po_id, ship_date, quantity, created_at)"
        " SELECT 'SH-B', po_id, ship_date, 10, created_at FROM shipments WHERE code = 'SH-A'",
    )
    legacy_row(
        factory,
        "INSERT INTO shipment_cartons (shipment_id, carton_id)"
        " SELECT s.id, c.id FROM shipments s, cartons c"
        " WHERE s.code = 'SH-B' AND c.code = 'CTN-DQ'",
    )
    dq_fails(factory, "dq_carton_double_shipped", "cartons_in_two_shipments")


def test_dq_lc_share_fails_when_over_subscribed(factory: Cli) -> None:
    factory.lc_milestone("LC-A", pct_bp=7000, name="advance", due_date="2026-03-01")
    factory.lc_milestone("LC-B", pct_bp=3000, name="balance", due_date="2026-04-01")
    legacy_dq_fails(
        factory,
        "UPDATE lc_milestones SET pct_bp = 4000 WHERE code = ?",
        "dq_lc_share",
        "orders_lc_over_subscribed",
        ("LC-B",),
    )


def test_dq_booking_window_fails_when_eta_precedes_etd(factory: Cli) -> None:
    factory.shipment_booking("BK-DQ")
    legacy_dq_fails(
        factory,
        "UPDATE shipment_bookings SET eta = ? WHERE code = ?",
        "dq_booking_window",
        "bookings_eta_or_cutoff_inverted",
        ("2026-03-01", "BK-DQ"),
    )


def test_dq_penalty_week_fails_when_days_beyond_week(factory: Cli) -> None:
    factory.penalty_accrual("PEN-DQ", week_no=2, days_late=9, accrued_date="2026-04-10")
    legacy_row(factory, "UPDATE penalty_accruals SET week_no = 1 WHERE code = ?", ("PEN-DQ",))
    run = factory.negative("pipeline run", kind="dq_penalty_week", as_of="2026-04-12")
    assert run["summary"]["penalties_days_beyond_week"] == 1


def test_dq_roll_inspected_fails_beyond_length(factory: Cli) -> None:
    legacy_dq_fails(
        factory,
        "UPDATE fabric_rolls SET inspected_m = '1600' WHERE code = 'R-1'",
        "dq_roll_inspected",
        "rolls_inspected_beyond_length",
    )


def test_dq_reservation_roll_fails_beyond_length(factory: Cli, roll_inspected: Cli) -> None:
    factory.reservation("RSV-DQ", metres="100")
    legacy_dq_fails(
        factory,
        "UPDATE reservations SET metres = '1600' WHERE code = 'RSV-DQ'",
        "dq_reservation_roll",
        "rolls_reserved_beyond_length",
    )


def test_dq_remnant_roll_fails_beyond_length(factory: Cli) -> None:
    factory.remnant("REM-DQ", metres="10")
    legacy_dq_fails(
        factory,
        "UPDATE remnants SET metres = '1601' WHERE code = 'REM-DQ'",
        "dq_remnant_roll",
        "remnants_beyond_roll_length",
    )


def test_dq_bundle_cutplan_fails_beyond_plan(factory: Cli) -> None:
    cut_plan(factory, "CP-DQ", planned_qty=100)
    factory.bundle("BND-DQ", cut_plan_id="CP-DQ", quantity=60)
    legacy_dq_fails(
        factory,
        "UPDATE bundles SET quantity = 140 WHERE code = 'BND-DQ'",
        "dq_bundle_cutplan",
        "cut_plans_bundled_beyond_plan",
    )


def test_dq_cutplan_order_fails_beyond_order(factory: Cli) -> None:
    cut_plan(factory, "CP-OVER", planned_qty=900)
    legacy_dq_fails(
        factory,
        "UPDATE cut_plans SET planned_qty = 1100 WHERE code = 'CP-OVER'",
        "dq_cutplan_order",
        "cut_plans_beyond_order_quantity",
    )


def test_dq_finishing_defects_fails_beyond_quantity(factory: Cli) -> None:
    factory.finishing_entry(
        "FIN-DQ", process="press", quantity=100, defects=2, entry_date="2026-03-25"
    )
    legacy_dq_fails(
        factory,
        "UPDATE finishing_entries SET defects = 140 WHERE code = 'FIN-DQ'",
        "dq_finishing_defects",
        "finishing_defects_beyond_quantity",
    )


def test_dq_invoice_overpaid_fails(factory: Cli) -> None:
    factory.invoice("INV-DQ", amount_cents="100.00")
    legacy_dq_fails(
        factory,
        "UPDATE invoices SET paid_cents = amount_cents + 1 WHERE code = 'INV-DQ'",
        "dq_invoice_overpaid",
        "invoices_paid_beyond_amount",
    )


def test_dq_debit_overpaid_fails(factory: Cli) -> None:
    factory.penalty_accrual("PEN-DN", week_no=1, days_late=3, accrued_date="2026-04-05")
    factory.debit_note("DN-DQ")
    legacy_dq_fails(
        factory,
        "UPDATE debit_notes SET amount_cents = 5000, paid_cents = 5005 WHERE code = 'DN-DQ'",
        "dq_debit_overpaid",
        "debit_notes_paid_beyond_amount",
    )


def test_dq_inspection_sample_fails_beyond_lot(factory: Cli) -> None:
    factory.inspection("INS-DQ", lot_size=100)
    legacy_dq_fails(
        factory,
        "UPDATE inspections SET sample_size = 140 WHERE code = 'INS-DQ'",
        "dq_inspection_sample",
        "inspections_sample_beyond_lot",
    )


def test_dq_defect_total_fails_on_mismatch(factory: Cli) -> None:
    factory.inspection("INS-DT")
    factory.defect_record(inspection_id="INS-DT", defect_code="OPEN-SEAM", count=3)
    legacy_dq_fails(
        factory,
        "UPDATE inspections SET defects_found = 7 WHERE code = 'INS-DT'",
        "dq_defect_total",
        "inspections_defect_total_mismatch",
    )


def test_dq_rework_bundle_fails_beyond_quantity(factory: Cli) -> None:
    cut_plan(factory, "CP-RW", planned_qty=100)
    factory.bundle("BND-RW", cut_plan_id="CP-RW", quantity=40)
    factory.rework_order(
        "RW-DQ", bundle_id="BND-RW", defect_code="OPEN-SEAM", quantity=10, opened_date="2026-03-22"
    )
    legacy_row(factory, "UPDATE rework_orders SET quantity = 55 WHERE code = 'RW-DQ'")
    run = factory.negative("pipeline run", kind="dq_rework_bundle", as_of="2026-03-25")
    assert run["summary"]["rework_beyond_bundle_quantity"] == 1


def test_dq_subcontract_received_fails_beyond_sent(factory: Cli) -> None:
    factory.subcontract_order(
        "SUB-DQ", vendor="Wash Co", process="washing", quantity=100, rate_cents_per_piece="0.30"
    )
    legacy_dq_fails(
        factory,
        "UPDATE subcontract_orders SET received_qty = 90, rejected_qty = 20 WHERE code = 'SUB-DQ'",
        "dq_subcontract_received",
        "subcontract_received_beyond_sent",
    )


def test_dq_certificate_window_fails(factory: Cli) -> None:
    factory.certificate(
        "CERT-DQ",
        kind="organic",
        issuer="Example Audits",
        issued_date="2026-01-01",
        expiry_date="2027-01-01",
    )
    legacy_dq_fails(
        factory,
        "UPDATE certificates SET expiry_date = '2025-12-31' WHERE code = 'CERT-DQ'",
        "dq_certificate_window",
        "certificates_expiry_not_after_issue",
    )


def test_dq_capa_evidence_fails(factory: Cli) -> None:
    factory.audit_finding("FND-DQ", description="Needle policy", due_date="2026-04-01")
    factory.capa_action("CAPA-DQ", finding_id="FND-DQ", action="Retrain", due_date="2026-03-25")
    legacy_dq_fails(
        factory,
        "UPDATE capa_actions SET status = 'verified' WHERE code = 'CAPA-DQ'",
        "dq_capa_evidence",
        "capa_verified_without_evidence",
    )


def test_dq_sample_window_fails(factory: Cli) -> None:
    factory.sample("SMP-DQ", sent_date="2026-02-01", due_date="2026-02-10")
    legacy_dq_fails(
        factory,
        "UPDATE samples SET due_date = '2026-01-20' WHERE code = 'SMP-DQ'",
        "dq_sample_window",
        "samples_due_before_sent",
    )


def test_dq_tna_done_fails_without_date(factory: Cli) -> None:
    factory.tna_task(name="fabric-booking", planned_date="2026-02-01")
    legacy_dq_fails(
        factory,
        "UPDATE tna_tasks SET status = 'done', done_date = '' WHERE name = 'fabric-booking'",
        "dq_tna_done",
        "tna_done_without_date",
    )


def test_dq_operator_efficiency_fails_beyond_full(factory: Cli) -> None:
    factory.line_operator(operator_code="OP-DQ", name="Dana")
    legacy_dq_fails(
        factory,
        "UPDATE line_operators SET efficiency_bp = 10400 WHERE operator_code = 'OP-DQ'",
        "dq_operator_efficiency",
        "operators_efficiency_beyond_full",
    )


def test_dq_incentive_cap_fails(factory: Cli) -> None:
    factory.incentive_scheme("INC-DQ", cap_cents_per_operator="20.00")
    factory.line_operator(name="Omar")
    factory.production_entry(entry_date="2026-03-10", produced=500, defects=2, operators_present=25)
    factory.incentive_payout("PAY-DQ", scheme_id="INC-DQ", period="2026-03")
    legacy_dq_fails(
        factory,
        "UPDATE incentive_payouts SET amount_cents = 2500 WHERE code = 'PAY-DQ'",
        "dq_incentive_cap",
        "incentive_payouts_beyond_cap",
    )


def test_dq_bom_consumption_fails_on_zero(factory: Cli) -> None:
    legacy_row(factory, "UPDATE bom_lines SET consumption = '0'")
    run = factory.negative("pipeline run", kind="dq_bom_consumption", as_of="2026-03-20")
    assert run["summary"]["bom_lines_nonpositive_consumption"] >= 1


def test_dq_operation_smv_fails_on_zero(factory: Cli) -> None:
    legacy_row(factory, "UPDATE operations SET smv_minutes = '0'")
    run = factory.negative("pipeline run", kind="dq_operation_smv", as_of="2026-03-20")
    assert run["summary"]["operations_nonpositive_smv"] >= 1


def test_dq_roll_length_fails_when_nonpositive(factory: Cli) -> None:
    legacy_dq_fails(
        factory,
        "UPDATE fabric_rolls SET length_m = '0' WHERE code = 'R-1'",
        "dq_roll_length",
        "rolls_nonpositive_length",
    )


def test_dq_trim_negative_fails(factory: Cli) -> None:
    factory.create(
        "trim-stock",
        "TRM-NEG",
        item_code="BTN-1",
        description="Buttons",
        quantity=10,
        unit="piece",
        unit_cost_cents="0.05",
    )
    legacy_dq_fails(
        factory,
        "UPDATE trim_stock SET quantity = -5 WHERE code = 'TRM-NEG'",
        "dq_trim_negative",
        "trim_stock_negative_quantity",
    )


def test_dq_carton_weight_fails_without_weight(factory: Cli) -> None:
    factory.carton("CTN-W", quantity=50, gross_weight_kg="10")
    legacy_dq_fails(
        factory,
        "UPDATE cartons SET gross_weight_kg = '0' WHERE code = 'CTN-W'",
        "dq_carton_weight",
        "packed_cartons_without_weight",
    )


def test_dq_invoice_dates_fails(factory: Cli) -> None:
    factory.invoice("INV-DQ", amount_cents="10.00", issued_date="2026-03-01", due_date="2026-04-01")
    legacy_dq_fails(
        factory,
        "UPDATE invoices SET due_date = '2026-02-01' WHERE code = 'INV-DQ'",
        "dq_invoice_dates",
        "invoices_due_before_issued",
    )


def test_dq_sample_decision_fails(factory: Cli) -> None:
    factory.sample("SMP-DQ", sent_date="2026-03-01", due_date="2026-03-15")
    legacy_dq_fails(
        factory,
        "UPDATE samples SET decision_date = '2026-02-01' WHERE code = 'SMP-DQ'",
        "dq_sample_decision",
        "samples_decided_before_sent",
    )


def test_dq_maintenance_window_fails(factory: Cli) -> None:
    factory.machine("M-DQ2", name="Lockstitch")
    factory.maintenance_job("MJ-DQ", machine_id="M-DQ2", scheduled_date="2026-03-10")
    legacy_dq_fails(
        factory,
        "UPDATE maintenance_jobs SET completed_date = '2026-03-01' WHERE code = 'MJ-DQ'",
        "dq_maintenance_window",
        "maintenance_completed_before_scheduled",
    )


def test_dq_meter_cost_fails(factory: Cli) -> None:
    factory.utility_meter("EL-1", name="Electric", unit="kwh", rate_cents_per_unit="0.20")
    factory.meter_reading("MR-DQ", meter_id="EL-1", reading_date="2026-03-01", value="1000")
    legacy_dq_fails(
        factory,
        "UPDATE meter_readings SET cost_cents = -1 WHERE code = 'MR-DQ'",
        "dq_meter_cost",
        "meter_readings_negative_cost",
    )


def test_dq_label_serial_fails(factory: Cli) -> None:
    factory.label_batch("LB-DQ", label_count=100)
    legacy_dq_fails(
        factory,
        "UPDATE label_batches SET label_count = 0 WHERE code = 'LB-DQ'",
        "dq_label_serial",
        "label_batches_nonpositive_count",
    )


def test_dq_wash_result_fails(factory: Cli) -> None:
    factory.wash_recipe("WR-DQ", name="Enzyme")
    factory.wash_batch("WB-DQ", recipe_id="WR-DQ", quantity=100, garment_weight_kg="30")
    legacy_dq_fails(
        factory,
        "UPDATE wash_batches SET status = 'done', result = '' WHERE code = 'WB-DQ'",
        "dq_wash_result",
        "wash_batches_done_without_result",
    )


def test_dq_amendment_change_fails(factory: Cli) -> None:
    factory.order_amendment("AMD-DQ", new_quantity=1100)
    legacy_dq_fails(
        factory,
        "UPDATE order_amendments SET status = 'applied', new_quantity = NULL, "
        "new_price_cents = NULL, new_ship_date = NULL WHERE code = 'AMD-DQ'",
        "dq_amendment_change",
        "amendments_applied_without_change",
    )


def test_dq_aql_numbers_fails_when_reject_not_above_accept(factory: Cli) -> None:
    factory.inspection("INS-AQL")
    legacy_row(factory, "UPDATE inspections SET reject_no = accept_no WHERE code = 'INS-AQL'")
    dq_fails(factory, "dq_aql_numbers", "inspections_reject_not_above_accept")


def test_dq_cutplan_efficiency_fails_beyond_full(factory: Cli) -> None:
    cut_plan(factory, "CP-EFF", planned_qty=100)
    legacy_row(factory, "UPDATE cut_plans SET efficiency_bp = 10400 WHERE code = 'CP-EFF'")
    dq_fails(factory, "dq_cutplan_efficiency", "cut_plans_efficiency_beyond_full")


def test_dq_line_capacity_fails_on_zero_operators(factory: Cli) -> None:
    legacy_row(factory, "UPDATE sewing_lines SET operators = 0 WHERE code = 'L-1'")
    dq_fails(factory, "dq_line_capacity", "sewing_lines_nonpositive_capacity")


def test_dq_production_operators_fails_without_crew(factory: Cli) -> None:
    factory.production_entry(produced=120, defects=1, operators_present=20)
    legacy_row(factory, "UPDATE production_entries SET operators_present = 0")
    dq_fails(factory, "dq_production_operators", "production_entries_without_operators")


def test_dq_rework_window_fails_when_closed_before_opened(factory: Cli) -> None:
    cut_plan(factory, "CP-RWW", planned_qty=100)
    factory.bundle("BND-RWW", cut_plan_id="CP-RWW", quantity=40)
    factory.rework_order("RW-WIN", bundle_id="BND-RWW", quantity=5, opened_date="2026-03-22")
    legacy_row(factory, "UPDATE rework_orders SET closed_date = '2026-03-01' WHERE code = 'RW-WIN'")
    dq_fails(factory, "dq_rework_window", "rework_closed_before_opened")


def test_dq_subcontract_window_fails_when_due_before_sent(factory: Cli) -> None:
    factory.subcontract_order(
        "SUB-WIN", vendor="Wash Co", process="washing", quantity=50, rate_cents_per_piece="0.30"
    )
    legacy_dq_fails(
        factory,
        "UPDATE subcontract_orders SET due_date = '2026-02-01' WHERE code = 'SUB-WIN'",
        "dq_subcontract_window",
        "subcontract_due_before_sent",
    )


def test_dq_operator_cert_window_fails(factory: Cli) -> None:
    factory.operator_certification("CERT-OP")
    legacy_dq_fails(
        factory,
        "UPDATE operator_certifications SET expiry_date = '2025-12-31' WHERE code = 'CERT-OP'",
        "dq_operator_cert_window",
        "operator_certs_expiry_not_after_issue",
    )


def test_dq_freight_terms_fails_on_zero_rate(factory: Cli) -> None:
    factory.freight_quote(
        "FQ-DQ", rate_cents_per_cbm="40.00", transit_days=21, valid_until="2026-06-01"
    )
    legacy_row(factory, "UPDATE freight_quotes SET rate_cents_per_cbm = 0 WHERE code = 'FQ-DQ'")
    dq_fails(factory, "dq_freight_terms", "freight_quotes_nonpositive_terms")


def test_dq_wash_recipe_dose_fails_on_zero(factory: Cli) -> None:
    factory.wash_recipe("WR-DQ2")
    legacy_row(factory, "UPDATE wash_recipes SET dose_g_per_litre = '0' WHERE code = 'WR-DQ2'")
    dq_fails(factory, "dq_wash_recipe_dose", "wash_recipes_nonpositive_dose")


def test_dq_grade_tolerance_fails_when_negative(factory: Cli) -> None:
    factory.grade_rule(measurement="chest", base_value="100", grade_step="4", tolerance="1")
    legacy_row(factory, "UPDATE grade_rules SET tolerance = '-0.5'")
    dq_fails(factory, "dq_grade_tolerance", "grade_rules_negative_tolerance")


def test_dq_bundle_quantity_fails_when_nonpositive(factory: Cli) -> None:
    cut_plan(factory, "CP-BQ", planned_qty=100)
    factory.bundle("BND-BQ", cut_plan_id="CP-BQ", quantity=40)
    legacy_row(factory, "UPDATE bundles SET quantity = 0 WHERE code = 'BND-BQ'")
    dq_fails(factory, "dq_bundle_quantity", "bundles_nonpositive_quantity")


def test_dq_cost_actual_negative_fails(factory: Cli) -> None:
    factory.cost_actual(amount_cents="10.00")
    legacy_row(factory, "UPDATE cost_actuals SET amount_cents = -5")
    dq_fails(factory, "dq_cost_actual_negative", "cost_actuals_negative_amount")


def test_dq_penalty_waiver_fails_without_reason(factory: Cli) -> None:
    factory.penalty_accrual("PEN-WV", week_no=1, days_late=3, accrued_date="2026-04-05")
    legacy_row(factory, "UPDATE penalty_accruals SET status = 'waived' WHERE code = 'PEN-WV'")
    dq_fails(factory, "dq_penalty_waiver", "penalties_waived_without_reason")


def test_dq_fabric_test_closed_pending_fails(factory: Cli) -> None:
    factory.fabric_test("FT-DQ", kind="shrinkage", result_value="-2", limit_value="4")
    legacy_dq_fails(
        factory,
        "UPDATE fabric_tests SET status = 'closed' WHERE code = 'FT-DQ'",
        "dq_fabric_test_closed_pending",
        "fabric_tests_closed_without_verdict",
    )


def test_dq_inspection_closed_pending_fails(factory: Cli) -> None:
    factory.inspection("INS-PEND")
    legacy_dq_fails(
        factory,
        "UPDATE inspections SET status = 'closed' WHERE code = 'INS-PEND'",
        "dq_inspection_closed_pending",
        "inspections_closed_without_result",
    )


def test_dq_defect_record_count_fails(factory: Cli) -> None:
    factory.inspection("INS-DRC")
    factory.defect_record(inspection_id="INS-DRC", defect_code="open-seam", count=3)
    legacy_dq_fails(
        factory,
        "UPDATE defect_records SET count = 0",
        "dq_defect_record_count",
        "defect_records_nonpositive_count",
    )


def test_dq_rework_terminal_date_fails(factory: Cli) -> None:
    cut_plan(factory, "CP-RTD", planned_qty=100)
    factory.bundle("BND-RTD", cut_plan_id="CP-RTD", quantity=40)
    factory.rework_order("RW-RTD", bundle_id="BND-RTD", quantity=5, opened_date="2026-03-10")
    legacy_dq_fails(
        factory,
        "UPDATE rework_orders SET status = 'done' WHERE code = 'RW-RTD'",
        "dq_rework_terminal_date",
        "rework_terminal_without_closed_date",
    )


def test_dq_capa_unowned_open_fails(factory: Cli) -> None:
    factory.audit_finding("FND-UO", description="Exit signage", due_date="2026-04-01")
    factory.capa_action(
        "CAPA-UO", finding_id="FND-UO", action="Replace signs", owner="Rahim", due_date="2026-03-25"
    )
    legacy_dq_fails(
        factory,
        "UPDATE capa_actions SET owner = '' WHERE code = 'CAPA-UO'",
        "dq_capa_unowned_open",
        "capa_open_without_owner",
    )


def test_dq_finding_closed_open_capa_fails(factory: Cli) -> None:
    factory.audit_finding("FND-FC", description="Needle policy", due_date="2026-04-01")
    factory.capa_action(
        "CAPA-FC", finding_id="FND-FC", action="Retrain", owner="Mina", due_date="2026-03-25"
    )
    legacy_dq_fails(
        factory,
        "UPDATE audit_findings SET status = 'closed' WHERE code = 'FND-FC'",
        "dq_finding_closed_open_capa",
        "findings_closed_with_open_capa",
    )


def test_dq_certificate_valid_expired_fails(factory: Cli) -> None:
    factory.certificate(
        "CERT-VE",
        kind="organic",
        issuer="Example Audits",
        issued_date="2025-01-01",
        expiry_date="2027-01-01",
    )
    legacy_dq_fails(
        factory,
        "UPDATE certificates SET expiry_date = '2026-01-01' WHERE code = 'CERT-VE'",
        "dq_certificate_valid_expired",
        "certificates_valid_past_expiry",
    )


def test_dq_operator_cert_active_expired_fails(factory: Cli) -> None:
    factory.operator_certification("CERT-OE", operator_code="OP-7", skill="quality")
    legacy_dq_fails(
        factory,
        "UPDATE operator_certifications SET expiry_date = '2026-01-01' WHERE code = 'CERT-OE'",
        "dq_operator_cert_active_expired",
        "operator_certs_active_past_expiry",
    )


def test_dq_sample_approved_critical_fails(factory: Cli) -> None:
    factory.sample("SMP-AC", sent_date="2026-03-01", due_date="2026-03-12")
    factory.fit_comment(
        "FC-AC", sample_id="SMP-AC", area="sleeve", comment="Pitch twisted", severity="critical"
    )
    legacy_dq_fails(
        factory,
        "UPDATE samples SET status = 'approved' WHERE code = 'SMP-AC'",
        "dq_sample_approved_critical",
        "samples_approved_with_critical_comments",
    )


def test_dq_chemical_limit_fails(factory: Cli) -> None:
    factory.create(
        "chemical-restriction",
        "CHEM-DQ",
        substance="formaldehyde",
        limit_value="75",
        unit="mg/kg",
        applies_to="babywear",
    )
    legacy_dq_fails(
        factory,
        "UPDATE chemical_restrictions SET limit_value = '0' WHERE code = 'CHEM-DQ'",
        "dq_chemical_limit",
        "chemical_restrictions_nonpositive_limit",
    )


def test_dq_grade_step_zero_fails(factory: Cli) -> None:
    factory.grade_rule(measurement="chest", base_value="100", grade_step="4", tolerance="1")
    legacy_dq_fails(
        factory,
        "UPDATE grade_rules SET grade_step = '0'",
        "dq_grade_step_zero",
        "grade_rules_zero_step",
    )


def test_dq_roll_dimensions_fails(factory: Cli) -> None:
    legacy_dq_fails(
        factory,
        "UPDATE fabric_rolls SET gsm = 0 WHERE code = 'R-1'",
        "dq_roll_dimensions",
        "rolls_nonpositive_dimensions",
    )


def test_dq_inspection_unattributed_fails(factory: Cli) -> None:
    factory.inspection("INS-UA")
    legacy_dq_fails(
        factory,
        "UPDATE inspections SET status = 'closed', result = 'accept' WHERE code = 'INS-UA'",
        "dq_inspection_unattributed",
        "inspections_closed_without_inspector_or_date",
    )


def test_dq_label_void_reason_fails(factory: Cli) -> None:
    factory.label_batch("LB-VR", label_count=100)
    legacy_dq_fails(
        factory,
        "UPDATE label_batches SET status = 'void' WHERE code = 'LB-VR'",
        "dq_label_void_reason",
        "label_batches_void_without_reason",
    )


def test_dq_cutplan_dimensions_fails(factory: Cli) -> None:
    cut_plan(factory, "CP-DIM", planned_qty=100)
    legacy_dq_fails(
        factory,
        "UPDATE cut_plans SET plies = 0 WHERE code = 'CP-DIM'",
        "dq_cutplan_dimensions",
        "cut_plans_marker_or_plies_nonpositive",
    )


def test_dq_bundle_stage_status_fails(factory: Cli) -> None:
    cut_plan(factory, "CP-STAGE", planned_qty=100)
    factory.bundle("BND-STAGE", cut_plan_id="CP-STAGE", quantity=40)
    legacy_dq_fails(
        factory,
        "UPDATE bundles SET stage = 'shipped' WHERE code = 'BND-STAGE'",
        "dq_bundle_stage_status",
        "bundles_stage_status_mismatch",
    )


def test_dq_bundle_cancelled_plan_fails(factory: Cli) -> None:
    cut_plan(factory, "CP-CXL", planned_qty=100)
    factory.bundle("BND-CXL", cut_plan_id="CP-CXL", quantity=40)
    legacy_dq_fails(
        factory,
        "UPDATE cut_plans SET status = 'cancelled' WHERE code = 'CP-CXL'",
        "dq_bundle_cancelled_plan",
        "open_bundles_on_cancelled_cut_plans",
    )


def test_dq_operator_maintenance_line_fails(factory: Cli) -> None:
    # The transition guard refuses this state through the CLI now;
    # seed it as legacy data the assertion exists to catch.
    operator(factory, "L-1", "OP-MAINT", "B", 8000)
    legacy_dq_fails(
        factory,
        "UPDATE sewing_lines SET status = 'maintenance' WHERE code = 'L-1'",
        "dq_operator_maintenance_line",
        "active_operators_on_maintenance_lines",
    )


def test_dq_production_hour_fails(factory: Cli) -> None:
    produce(factory, 100, entry_date="2026-03-18")
    legacy_dq_fails(
        factory,
        "UPDATE production_entries SET hour = 24",
        "dq_production_hour",
        "production_entries_hour_out_of_range",
    )


def test_dq_production_cancelled_order_fails(factory: Cli) -> None:
    produce(factory, 100, entry_date="2026-03-18")
    legacy_dq_fails(
        factory,
        "UPDATE purchase_orders SET status = 'cancelled' WHERE code = 'PO-1'",
        "dq_production_cancelled_order",
        "production_entries_on_cancelled_orders",
    )


def test_dq_finishing_closed_order_fails(factory: Cli) -> None:
    factory.finishing_entry("FIN-CLOSED", process="press", quantity=100, entry_date="2026-03-18")
    legacy_dq_fails(
        factory,
        "UPDATE purchase_orders SET status = 'shipped' WHERE code = 'PO-1'",
        "dq_finishing_closed_order",
        "open_finishing_on_closed_orders",
    )


def test_dq_carton_colour_matrix_fails(factory: Cli) -> None:
    factory.carton("CTN-COLOUR", quantity=50, gross_weight_kg="5")
    legacy_dq_fails(
        factory,
        "UPDATE cartons SET colour = 'black' WHERE code = 'CTN-COLOUR'",
        "dq_carton_colour_matrix",
        "cartons_colour_outside_order_matrix",
    )


def test_dq_line_roster_overcount_fails(factory: Cli) -> None:
    factory.sewing_line("L-SMALL", name="Small line", operators=2)
    operator(factory, "L-SMALL", "OP-OVER-1", "B", 8000)
    operator(factory, "L-SMALL", "OP-OVER-2", "B", 8000)
    legacy_row(factory, "UPDATE sewing_lines SET operators = 1 WHERE code = 'L-SMALL'")
    dq_fails(factory, "dq_line_roster_overcount", "lines_roster_beyond_declared_operators")


def test_dq_carton_shipped_unlinked_fails(factory: Cli) -> None:
    factory.carton("CTN-UNLINKED", quantity=50, gross_weight_kg="5")
    legacy_dq_fails(
        factory,
        "UPDATE cartons SET status = 'shipped' WHERE code = 'CTN-UNLINKED'",
        "dq_carton_shipped_unlinked",
        "shipped_cartons_without_shipment_link",
    )


def test_dq_bundle_terminal_rework_fails(factory: Cli) -> None:
    cut_plan(factory, "CP-TERM", planned_qty=100)
    factory.bundle("BND-TERM", cut_plan_id="CP-TERM", quantity=40)
    factory.rework_order(
        "RW-TERM",
        bundle_id="BND-TERM",
        defect_code="open-seam",
        quantity=5,
        opened_date="2026-03-18",
    )
    legacy_dq_fails(
        factory,
        "UPDATE bundles SET status = 'complete' WHERE code = 'BND-TERM'",
        "dq_bundle_terminal_rework",
        "terminal_bundles_with_open_rework",
    )


def test_dq_label_serial_overlap_fails(factory: Cli) -> None:
    factory.label_batch("LB-OVL-1", start_serial=1, label_count=50)
    factory.label_batch("LB-OVL-2", start_serial=100, label_count=50)
    legacy_dq_fails(
        factory,
        "UPDATE label_batches SET start_serial = 40 WHERE code = 'LB-OVL-2'",
        "dq_label_serial_overlap",
        "label_batches_serial_overlap",
    )
