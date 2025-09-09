"""Pipeline data-quality assertions: pass, fail and exit contract."""

from __future__ import annotations

import sqlite3

from tests.conftest import Cli, accept_final, cut_plan, inspect_roll_ok


def legacy_row(factory: Cli, sql: str, params: tuple[object, ...] = ()) -> None:
    """Write a row the domain guards would refuse today.

    Assertions exist for data that arrived without those guards
    (legacy imports, hand-edited bundles), so the violating row is
    seeded directly and the assertion must still catch it.
    """
    with sqlite3.connect(factory.db_path) as conn:
        conn.execute(sql, params)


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
    factory.carton(code="CTN-1", quantity=1001, gross_weight_kg="210")
    run = factory.negative("pipeline run", kind="dq_cartons", as_of="2026-03-20")
    assert run["summary"]["orders_overpacked"] == 1


def test_dq_production_passes_clean(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="dq_production", as_of="2026-03-20")
    assert run["summary"]["assertion"] == "pass"


def test_watch_kinds_still_answer_zero(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="due_work", as_of="2026-03-20")
    assert "assertion" not in run["summary"]


def test_dq_ship_window_fails_when_ship_precedes_order(factory: Cli) -> None:
    factory.purchase_order(
        "PO-EARLY", quantity=100, order_date="2026-03-10", ship_date="2026-04-01"
    )
    legacy_row(
        factory,
        "UPDATE purchase_orders SET ship_date = ? WHERE code = ?",
        ("2026-03-01", "PO-EARLY"),
    )
    run = factory.negative("pipeline run", kind="dq_ship_window", as_of="2026-03-20")
    assert run["summary"]["orders_ship_before_order"] == 1


def test_dq_shipment_quantity_fails_when_overshipped(factory: Cli) -> None:
    accept_final(factory)
    factory.carton("CTN-SHIP", quantity=1000)
    factory.shipment("SH-1", quantity=700)
    legacy_row(factory, "UPDATE shipments SET quantity = 1100 WHERE code = ?", ("SH-1",))
    run = factory.negative("pipeline run", kind="dq_shipment_quantity", as_of="2026-03-20")
    assert run["summary"]["orders_overshipped"] == 1


def test_dq_carton_double_shipped_fails(factory: Cli) -> None:
    accept_final(factory)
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
    run = factory.negative("pipeline run", kind="dq_carton_double_shipped", as_of="2026-03-20")
    assert run["summary"]["cartons_in_two_shipments"] == 1


def test_dq_lc_share_fails_when_over_subscribed(factory: Cli) -> None:
    factory.lc_milestone("LC-A", pct_bp=7000, name="advance", due_date="2026-03-01")
    factory.lc_milestone("LC-B", pct_bp=3000, name="balance", due_date="2026-04-01")
    legacy_row(factory, "UPDATE lc_milestones SET pct_bp = 4000 WHERE code = ?", ("LC-B",))
    run = factory.negative("pipeline run", kind="dq_lc_share", as_of="2026-03-20")
    assert run["summary"]["orders_lc_over_subscribed"] == 1


def test_dq_booking_window_fails_when_eta_precedes_etd(factory: Cli) -> None:
    factory.shipment_booking("BK-DQ", etd="2026-03-30", eta="2026-04-25")
    legacy_row(
        factory, "UPDATE shipment_bookings SET eta = ? WHERE code = ?", ("2026-03-01", "BK-DQ")
    )
    run = factory.negative("pipeline run", kind="dq_booking_window", as_of="2026-03-20")
    assert run["summary"]["bookings_eta_or_cutoff_inverted"] == 1


def test_dq_penalty_week_fails_when_days_beyond_week(factory: Cli) -> None:
    factory.penalty_accrual("PEN-DQ", week_no=2, days_late=9, accrued_date="2026-04-10")
    legacy_row(factory, "UPDATE penalty_accruals SET week_no = 1 WHERE code = ?", ("PEN-DQ",))
    run = factory.negative("pipeline run", kind="dq_penalty_week", as_of="2026-04-12")
    assert run["summary"]["penalties_days_beyond_week"] == 1


def test_dq_roll_inspected_fails_beyond_length(factory: Cli) -> None:
    legacy_row(factory, "UPDATE fabric_rolls SET inspected_m = '1600' WHERE code = 'R-1'")
    run = factory.negative("pipeline run", kind="dq_roll_inspected", as_of="2026-03-20")
    assert run["summary"]["rolls_inspected_beyond_length"] == 1


def test_dq_reservation_roll_fails_beyond_length(factory: Cli) -> None:
    inspect_roll_ok(factory)
    factory.reservation("RSV-DQ", metres="100")
    legacy_row(factory, "UPDATE reservations SET metres = '1600' WHERE code = 'RSV-DQ'")
    run = factory.negative("pipeline run", kind="dq_reservation_roll", as_of="2026-03-20")
    assert run["summary"]["rolls_reserved_beyond_length"] == 1


def test_dq_remnant_roll_fails_beyond_length(factory: Cli) -> None:
    factory.remnant("REM-DQ", metres="10")
    legacy_row(factory, "UPDATE remnants SET metres = '1601' WHERE code = 'REM-DQ'")
    run = factory.negative("pipeline run", kind="dq_remnant_roll", as_of="2026-03-20")
    assert run["summary"]["remnants_beyond_roll_length"] == 1


def test_dq_bundle_cutplan_fails_beyond_plan(factory: Cli) -> None:
    cut_plan(factory, "CP-DQ", planned_qty=100)
    factory.bundle("BND-DQ", cut_plan_id="CP-DQ", quantity=60)
    legacy_row(factory, "UPDATE bundles SET quantity = 140 WHERE code = 'BND-DQ'")
    run = factory.negative("pipeline run", kind="dq_bundle_cutplan", as_of="2026-03-20")
    assert run["summary"]["cut_plans_bundled_beyond_plan"] == 1


def test_dq_cutplan_order_fails_beyond_order(factory: Cli) -> None:
    cut_plan(factory, "CP-OVER", planned_qty=900)
    legacy_row(factory, "UPDATE cut_plans SET planned_qty = 1100 WHERE code = 'CP-OVER'")
    run = factory.negative("pipeline run", kind="dq_cutplan_order", as_of="2026-03-20")
    assert run["summary"]["cut_plans_beyond_order_quantity"] == 1


def test_dq_finishing_defects_fails_beyond_quantity(factory: Cli) -> None:
    factory.finishing_entry(
        "FIN-DQ", process="press", quantity=100, defects=2, entry_date="2026-03-25"
    )
    legacy_row(factory, "UPDATE finishing_entries SET defects = 140 WHERE code = 'FIN-DQ'")
    run = factory.negative("pipeline run", kind="dq_finishing_defects", as_of="2026-03-20")
    assert run["summary"]["finishing_defects_beyond_quantity"] == 1


def test_dq_invoice_overpaid_fails(factory: Cli) -> None:
    factory.invoice("INV-DQ", amount_cents="100.00")
    legacy_row(factory, "UPDATE invoices SET paid_cents = amount_cents + 1 WHERE code = 'INV-DQ'")
    run = factory.negative("pipeline run", kind="dq_invoice_overpaid", as_of="2026-03-20")
    assert run["summary"]["invoices_paid_beyond_amount"] == 1


def test_dq_debit_overpaid_fails(factory: Cli) -> None:
    factory.penalty_accrual("PEN-DN", week_no=1, days_late=3, accrued_date="2026-04-05")
    factory.debit_note("DN-DQ")
    legacy_row(
        factory,
        "UPDATE debit_notes SET amount_cents = 5000, paid_cents = 5005 WHERE code = 'DN-DQ'",
    )
    run = factory.negative("pipeline run", kind="dq_debit_overpaid", as_of="2026-03-20")
    assert run["summary"]["debit_notes_paid_beyond_amount"] == 1


def test_dq_inspection_sample_fails_beyond_lot(factory: Cli) -> None:
    factory.inspection("INS-DQ", lot_size=100)
    legacy_row(factory, "UPDATE inspections SET sample_size = 140 WHERE code = 'INS-DQ'")
    run = factory.negative("pipeline run", kind="dq_inspection_sample", as_of="2026-03-20")
    assert run["summary"]["inspections_sample_beyond_lot"] == 1


def test_dq_defect_total_fails_on_mismatch(factory: Cli) -> None:
    factory.inspection("INS-DT", lot_size=1000)
    factory.defect_record(
        inspection_id="INS-DT", defect_code="OPEN-SEAM", category="stitching", count=3
    )
    legacy_row(factory, "UPDATE inspections SET defects_found = 7 WHERE code = 'INS-DT'")
    run = factory.negative("pipeline run", kind="dq_defect_total", as_of="2026-03-20")
    assert run["summary"]["inspections_defect_total_mismatch"] == 1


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
        "SUB-DQ",
        vendor="Wash Co",
        process="washing",
        quantity=100,
        rate_cents_per_piece="0.30",
        sent_date="2026-03-01",
        due_date="2026-03-15",
    )
    legacy_row(
        factory,
        "UPDATE subcontract_orders SET received_qty = 90, rejected_qty = 20 WHERE code = 'SUB-DQ'",
    )
    run = factory.negative("pipeline run", kind="dq_subcontract_received", as_of="2026-03-20")
    assert run["summary"]["subcontract_received_beyond_sent"] == 1


def test_dq_certificate_window_fails(factory: Cli) -> None:
    factory.certificate(
        "CERT-DQ",
        kind="organic",
        issuer="Example Audits",
        issued_date="2026-01-01",
        expiry_date="2027-01-01",
    )
    legacy_row(factory, "UPDATE certificates SET expiry_date = '2025-12-31' WHERE code = 'CERT-DQ'")
    run = factory.negative("pipeline run", kind="dq_certificate_window", as_of="2026-03-20")
    assert run["summary"]["certificates_expiry_not_after_issue"] == 1


def test_dq_capa_evidence_fails(factory: Cli) -> None:
    factory.audit_finding(
        "FND-DQ", category="quality", description="Needle policy", due_date="2026-04-01"
    )
    factory.capa_action("CAPA-DQ", finding_id="FND-DQ", action="Retrain", due_date="2026-03-25")
    legacy_row(factory, "UPDATE capa_actions SET status = 'verified' WHERE code = 'CAPA-DQ'")
    run = factory.negative("pipeline run", kind="dq_capa_evidence", as_of="2026-03-20")
    assert run["summary"]["capa_verified_without_evidence"] == 1


def test_dq_sample_window_fails(factory: Cli) -> None:
    factory.sample("SMP-DQ", sent_date="2026-02-01", due_date="2026-02-10")
    legacy_row(factory, "UPDATE samples SET due_date = '2026-01-20' WHERE code = 'SMP-DQ'")
    run = factory.negative("pipeline run", kind="dq_sample_window", as_of="2026-03-20")
    assert run["summary"]["samples_due_before_sent"] == 1


def test_dq_tna_done_fails_without_date(factory: Cli) -> None:
    factory.tna_task(name="fabric-booking", planned_date="2026-02-01")
    legacy_row(
        factory,
        "UPDATE tna_tasks SET status = 'done', done_date = '' WHERE name = 'fabric-booking'",
    )
    run = factory.negative("pipeline run", kind="dq_tna_done", as_of="2026-03-20")
    assert run["summary"]["tna_done_without_date"] == 1


def test_dq_operator_efficiency_fails_beyond_full(factory: Cli) -> None:
    factory.line_operator(operator_code="OP-DQ", name="Dana", efficiency_bp=9000)
    legacy_row(
        factory, "UPDATE line_operators SET efficiency_bp = 10400 WHERE operator_code = 'OP-DQ'"
    )
    run = factory.negative("pipeline run", kind="dq_operator_efficiency", as_of="2026-03-20")
    assert run["summary"]["operators_efficiency_beyond_full"] == 1


def test_dq_incentive_cap_fails(factory: Cli) -> None:
    factory.incentive_scheme("INC-DQ", cap_cents_per_operator="20.00")
    factory.line_operator(operator_code="OP-1", name="Omar", efficiency_bp=9000)
    factory.production_entry(
        entry_date="2026-03-10", hour=9, produced=500, defects=2, operators_present=25
    )
    factory.incentive_payout("PAY-DQ", scheme_id="INC-DQ", operator_code="OP-1", period="2026-03")
    legacy_row(factory, "UPDATE incentive_payouts SET amount_cents = 2500 WHERE code = 'PAY-DQ'")
    run = factory.negative("pipeline run", kind="dq_incentive_cap", as_of="2026-03-20")
    assert run["summary"]["incentive_payouts_beyond_cap"] == 1


def test_dq_bom_consumption_fails_on_zero(factory: Cli) -> None:
    legacy_row(factory, "UPDATE bom_lines SET consumption = '0'")
    run = factory.negative("pipeline run", kind="dq_bom_consumption", as_of="2026-03-20")
    assert run["summary"]["bom_lines_nonpositive_consumption"] >= 1


def test_dq_operation_smv_fails_on_zero(factory: Cli) -> None:
    legacy_row(factory, "UPDATE operations SET smv_minutes = '0'")
    run = factory.negative("pipeline run", kind="dq_operation_smv", as_of="2026-03-20")
    assert run["summary"]["operations_nonpositive_smv"] >= 1


def test_dq_roll_length_fails_when_inspected_beyond(factory: Cli) -> None:
    legacy_row(factory, "UPDATE fabric_rolls SET inspected_m = '99999' WHERE code = 'R-1'")
    run = factory.negative("pipeline run", kind="dq_roll_length", as_of="2026-03-20")
    assert run["summary"]["rolls_inspected_beyond_length"] == 1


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
    legacy_row(factory, "UPDATE trim_stock SET quantity = -5 WHERE code = 'TRM-NEG'")
    run = factory.negative("pipeline run", kind="dq_trim_negative", as_of="2026-03-20")
    assert run["summary"]["trim_stock_negative_quantity"] == 1


def test_dq_carton_weight_fails_without_weight(factory: Cli) -> None:
    factory.carton(code="CTN-W", quantity=50, gross_weight_kg="10")
    legacy_row(factory, "UPDATE cartons SET gross_weight_kg = '0' WHERE code = 'CTN-W'")
    run = factory.negative("pipeline run", kind="dq_carton_weight", as_of="2026-03-20")
    assert run["summary"]["packed_cartons_without_weight"] == 1


def test_dq_invoice_dates_fails(factory: Cli) -> None:
    factory.invoice("INV-DQ", amount_cents="10.00", issued_date="2026-03-01", due_date="2026-04-01")
    legacy_row(factory, "UPDATE invoices SET due_date = '2026-02-01' WHERE code = 'INV-DQ'")
    run = factory.negative("pipeline run", kind="dq_invoice_dates", as_of="2026-03-20")
    assert run["summary"]["invoices_due_before_issued"] == 1


def test_dq_sample_decision_fails(factory: Cli) -> None:
    factory.sample("SMP-DQ", kind="fit", sent_date="2026-03-01", due_date="2026-03-15")
    legacy_row(factory, "UPDATE samples SET decision_date = '2026-02-01' WHERE code = 'SMP-DQ'")
    run = factory.negative("pipeline run", kind="dq_sample_decision", as_of="2026-03-20")
    assert run["summary"]["samples_decided_before_sent"] == 1


def test_dq_maintenance_window_fails(factory: Cli) -> None:
    factory.machine("M-DQ2", name="Lockstitch", kind="sewing", installed_date="2026-01-01")
    factory.maintenance_job(
        "MJ-DQ", machine_id="M-DQ2", kind="preventive", scheduled_date="2026-03-10"
    )
    legacy_row(
        factory, "UPDATE maintenance_jobs SET completed_date = '2026-03-01' WHERE code = 'MJ-DQ'"
    )
    run = factory.negative("pipeline run", kind="dq_maintenance_window", as_of="2026-03-20")
    assert run["summary"]["maintenance_completed_before_scheduled"] == 1


def test_dq_meter_cost_fails(factory: Cli) -> None:
    factory.utility_meter(
        "EL-1", name="Electric", kind="electricity", unit="kwh", rate_cents_per_unit="0.20"
    )
    factory.meter_reading("MR-DQ", meter_id="EL-1", reading_date="2026-03-01", value="1000")
    legacy_row(factory, "UPDATE meter_readings SET cost_cents = -1 WHERE code = 'MR-DQ'")
    run = factory.negative("pipeline run", kind="dq_meter_cost", as_of="2026-03-20")
    assert run["summary"]["meter_readings_negative_cost"] == 1


def test_dq_label_serial_fails(factory: Cli) -> None:
    factory.label_batch("LB-DQ", kind="carton", prefix="CTN", start_serial=1, label_count=100)
    legacy_row(factory, "UPDATE label_batches SET label_count = 0 WHERE code = 'LB-DQ'")
    run = factory.negative("pipeline run", kind="dq_label_serial", as_of="2026-03-20")
    assert run["summary"]["label_batches_nonpositive_count"] == 1


def test_dq_wash_result_fails(factory: Cli) -> None:
    factory.wash_recipe("WR-DQ", name="Enzyme", process="enzyme")
    factory.wash_batch("WB-DQ", recipe_id="WR-DQ", quantity=100, garment_weight_kg="30")
    legacy_row(factory, "UPDATE wash_batches SET status = 'done', result = '' WHERE code = 'WB-DQ'")
    run = factory.negative("pipeline run", kind="dq_wash_result", as_of="2026-03-20")
    assert run["summary"]["wash_batches_done_without_result"] == 1


def test_dq_amendment_change_fails(factory: Cli) -> None:
    factory.order_amendment("AMD-DQ", kind="quantity", new_quantity=1100)
    legacy_row(
        factory,
        "UPDATE order_amendments SET status = 'applied', new_quantity = NULL, "
        "new_price_cents = NULL, new_ship_date = NULL WHERE code = 'AMD-DQ'",
    )
    run = factory.negative("pipeline run", kind="dq_amendment_change", as_of="2026-03-20")
    assert run["summary"]["amendments_applied_without_change"] == 1
