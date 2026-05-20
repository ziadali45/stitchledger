"""Declared pipeline watches and data-quality assertions.

Each watch is a count query over recorded data; a ``dq_`` kind is an
assertion whose non-zero count fails the run with exit 1 and is
recorded with actor, outcome and violations for lineage reports.
The declarations live apart from the system commands that run them
so the assertion catalogue reads as one table.
"""

from __future__ import annotations

# Declared pipeline watches: kind -> (summary key, count SQL with :as_of).
PIPELINE_WATCHES: dict[str, tuple[str, str]] = {
    "due_work": (
        "overdue_tna_tasks",
        "SELECT COUNT(*) AS n FROM tna_tasks"
        " WHERE status IN ('pending','blocked') AND planned_date < :as_of",
    ),
    "certificate_watch": (
        "certificates_expiring",
        "SELECT COUNT(*) AS n FROM certificates WHERE status IN ('valid','expiring')"
        " AND julianday(expiry_date) - julianday(:as_of) <= :warn_days",
    ),
    "fabric_position": (
        "rolls_awaiting_inspection",
        "SELECT COUNT(*) AS n FROM fabric_rolls WHERE status = 'received'",
    ),
    "capa_watch": (
        "capa_actions_overdue",
        "SELECT COUNT(*) AS n FROM capa_actions"
        " WHERE status NOT IN ('done','verified') AND due_date < :as_of",
    ),
    "lc_watch": (
        "lc_milestones_overdue",
        "SELECT COUNT(*) AS n FROM lc_milestones"
        " WHERE status IN ('pending','due','overdue') AND due_date < :as_of",
    ),
    "fabric_test_watch": (
        "fabric_tests_open",
        "SELECT COUNT(*) AS n FROM fabric_tests WHERE status = 'open'",
    ),
    "finishing_watch": (
        "finishing_entries_open",
        "SELECT COUNT(*) AS n FROM finishing_entries WHERE status IN ('open','rework')",
    ),
    # Data-quality assertions: a non-zero count is a failed assertion,
    # recorded in the run summary and answered with exit 1.
    "dq_matrix": (
        "orders_matrix_mismatch",
        "SELECT COUNT(*) AS n FROM purchase_orders po"
        " WHERE EXISTS (SELECT 1 FROM po_lines pl WHERE pl.po_id = po.id)"
        " AND (SELECT SUM(pl.quantity) FROM po_lines pl WHERE pl.po_id = po.id)"
        "     != po.quantity",
    ),
    "dq_cartons": (
        "orders_overpacked",
        "SELECT COUNT(*) AS n FROM purchase_orders po"
        " WHERE (SELECT COALESCE(SUM(c.quantity), 0) FROM cartons c"
        "        WHERE c.po_id = po.id) > po.quantity",
    ),
    "dq_production": (
        "entries_defects_over_produced",
        "SELECT COUNT(*) AS n FROM production_entries WHERE defects > produced",
    ),
    "dq_ship_window": (
        "orders_ship_before_order",
        "SELECT COUNT(*) AS n FROM purchase_orders WHERE ship_date < order_date",
    ),
    "dq_shipment_quantity": (
        "orders_overshipped",
        "SELECT COUNT(*) AS n FROM purchase_orders po"
        " WHERE (SELECT COALESCE(SUM(s.quantity), 0) FROM shipments s"
        "        WHERE s.po_id = po.id AND s.status != 'cancelled') > po.quantity",
    ),
    "dq_carton_double_shipped": (
        "cartons_in_two_shipments",
        "SELECT COUNT(*) AS n FROM (SELECT carton_id FROM shipment_cartons"
        " GROUP BY carton_id HAVING COUNT(DISTINCT shipment_id) > 1)",
    ),
    "dq_lc_share": (
        "orders_lc_over_subscribed",
        "SELECT COUNT(*) AS n FROM (SELECT po_id FROM lc_milestones"
        " WHERE status != 'cancelled' GROUP BY po_id HAVING SUM(pct_bp) > 10000)",
    ),
    "dq_booking_window": (
        "bookings_eta_or_cutoff_inverted",
        "SELECT COUNT(*) AS n FROM shipment_bookings WHERE eta < etd OR cutoff_date > etd",
    ),
    "dq_penalty_week": (
        "penalties_days_beyond_week",
        "SELECT COUNT(*) AS n FROM penalty_accruals WHERE days_late > week_no * 7",
    ),
    "dq_roll_inspected": (
        "rolls_inspected_beyond_length",
        "SELECT COUNT(*) AS n FROM fabric_rolls WHERE inspected_m COLLATE DEC > length_m",
    ),
    "dq_reservation_roll": (
        "rolls_reserved_beyond_length",
        "SELECT COUNT(*) AS n FROM fabric_rolls fr WHERE"
        " (SELECT dec_sum(r.metres) FROM reservations r WHERE r.roll_id = fr.id"
        "  AND r.status IN ('held', 'issued')) COLLATE DEC > fr.length_m",
    ),
    "dq_remnant_roll": (
        "remnants_beyond_roll_length",
        "SELECT COUNT(*) AS n FROM remnants rm JOIN fabric_rolls fr ON fr.id = rm.roll_id"
        " WHERE rm.metres COLLATE DEC > fr.length_m",
    ),
    "dq_bundle_cutplan": (
        "cut_plans_bundled_beyond_plan",
        "SELECT COUNT(*) AS n FROM cut_plans cp WHERE"
        " (SELECT COALESCE(SUM(b.quantity), 0) FROM bundles b"
        "  WHERE b.cut_plan_id = cp.id) > cp.planned_qty",
    ),
    "dq_cutplan_order": (
        "cut_plans_beyond_order_quantity",
        "SELECT COUNT(*) AS n FROM cut_plans cp"
        " JOIN purchase_orders po ON po.id = cp.po_id"
        " WHERE cp.planned_qty > po.quantity",
    ),
    "dq_finishing_defects": (
        "finishing_defects_beyond_quantity",
        "SELECT COUNT(*) AS n FROM finishing_entries WHERE defects > quantity",
    ),
    "dq_invoice_overpaid": (
        "invoices_paid_beyond_amount",
        "SELECT COUNT(*) AS n FROM invoices WHERE paid_cents > amount_cents",
    ),
    "dq_debit_overpaid": (
        "debit_notes_paid_beyond_amount",
        "SELECT COUNT(*) AS n FROM debit_notes WHERE paid_cents > amount_cents",
    ),
    "dq_inspection_sample": (
        "inspections_sample_beyond_lot",
        "SELECT COUNT(*) AS n FROM inspections WHERE sample_size > lot_size",
    ),
    "dq_defect_total": (
        "inspections_defect_total_mismatch",
        "SELECT COUNT(*) AS n FROM inspections i WHERE i.defects_found > 0"
        " AND (SELECT COALESCE(SUM(d.count), 0) FROM defect_records d"
        "      WHERE d.inspection_id = i.id) != i.defects_found",
    ),
    "dq_rework_bundle": (
        "rework_beyond_bundle_quantity",
        "SELECT COUNT(*) AS n FROM rework_orders r JOIN bundles b ON b.id = r.bundle_id"
        " WHERE r.quantity > b.quantity",
    ),
    "dq_subcontract_received": (
        "subcontract_received_beyond_sent",
        "SELECT COUNT(*) AS n FROM subcontract_orders WHERE received_qty + rejected_qty > quantity",
    ),
    "dq_certificate_window": (
        "certificates_expiry_not_after_issue",
        "SELECT COUNT(*) AS n FROM certificates WHERE expiry_date <= issued_date",
    ),
    "dq_capa_evidence": (
        "capa_verified_without_evidence",
        "SELECT COUNT(*) AS n FROM capa_actions WHERE status = 'verified' AND evidence = ''",
    ),
    "dq_sample_window": (
        "samples_due_before_sent",
        "SELECT COUNT(*) AS n FROM samples WHERE due_date < sent_date",
    ),
    "dq_tna_done": (
        "tna_done_without_date",
        "SELECT COUNT(*) AS n FROM tna_tasks WHERE status = 'done' AND done_date = ''",
    ),
    "dq_operator_efficiency": (
        "operators_efficiency_beyond_full",
        "SELECT COUNT(*) AS n FROM line_operators"
        " WHERE status = 'active' AND efficiency_bp > 10000",
    ),
    "dq_incentive_cap": (
        "incentive_payouts_beyond_cap",
        "SELECT COUNT(*) AS n FROM incentive_payouts p"
        " JOIN incentive_schemes s ON s.id = p.scheme_id"
        " WHERE s.cap_cents_per_operator > 0"
        " AND p.amount_cents > s.cap_cents_per_operator",
    ),
    "dq_bom_consumption": (
        "bom_lines_nonpositive_consumption",
        "SELECT COUNT(*) AS n FROM bom_lines WHERE consumption COLLATE DEC <= '0'",
    ),
    "dq_operation_smv": (
        "operations_nonpositive_smv",
        "SELECT COUNT(*) AS n FROM operations WHERE smv_minutes COLLATE DEC <= '0'",
    ),
    "dq_roll_length": (
        "rolls_nonpositive_length",
        "SELECT COUNT(*) AS n FROM fabric_rolls WHERE length_m COLLATE DEC <= '0'",
    ),
    "dq_trim_negative": (
        "trim_stock_negative_quantity",
        "SELECT COUNT(*) AS n FROM trim_stock WHERE quantity < 0",
    ),
    "dq_carton_weight": (
        "packed_cartons_without_weight",
        "SELECT COUNT(*) AS n FROM cartons"
        " WHERE status = 'packed' AND gross_weight_kg COLLATE DEC <= '0'",
    ),
    "dq_invoice_dates": (
        "invoices_due_before_issued",
        "SELECT COUNT(*) AS n FROM invoices WHERE due_date < issued_date",
    ),
    "dq_sample_decision": (
        "samples_decided_before_sent",
        "SELECT COUNT(*) AS n FROM samples WHERE decision_date != '' AND decision_date < sent_date",
    ),
    "dq_maintenance_window": (
        "maintenance_completed_before_scheduled",
        "SELECT COUNT(*) AS n FROM maintenance_jobs"
        " WHERE completed_date != '' AND completed_date < scheduled_date",
    ),
    "dq_meter_cost": (
        "meter_readings_negative_cost",
        "SELECT COUNT(*) AS n FROM meter_readings WHERE cost_cents < 0",
    ),
    "dq_label_serial": (
        "label_batches_nonpositive_count",
        "SELECT COUNT(*) AS n FROM label_batches WHERE label_count <= 0",
    ),
    "dq_wash_result": (
        "wash_batches_done_without_result",
        "SELECT COUNT(*) AS n FROM wash_batches WHERE status = 'done' AND result = ''",
    ),
    "dq_amendment_change": (
        "amendments_applied_without_change",
        "SELECT COUNT(*) AS n FROM order_amendments WHERE status = 'applied'"
        " AND new_quantity IS NULL AND new_price_cents IS NULL"
        " AND new_ship_date IS NULL",
    ),
    "dq_aql_numbers": (
        "inspections_reject_not_above_accept",
        "SELECT COUNT(*) AS n FROM inspections WHERE reject_no <= accept_no",
    ),
    "dq_cutplan_efficiency": (
        "cut_plans_efficiency_beyond_full",
        "SELECT COUNT(*) AS n FROM cut_plans WHERE efficiency_bp > 10000",
    ),
    "dq_line_capacity": (
        "sewing_lines_nonpositive_capacity",
        "SELECT COUNT(*) AS n FROM sewing_lines"
        " WHERE status = 'active' AND (operators <= 0 OR shift_minutes <= 0)",
    ),
    "dq_production_operators": (
        "production_entries_without_operators",
        "SELECT COUNT(*) AS n FROM production_entries"
        " WHERE produced > 0 AND operators_present <= 0",
    ),
    "dq_rework_window": (
        "rework_closed_before_opened",
        "SELECT COUNT(*) AS n FROM rework_orders"
        " WHERE closed_date != '' AND closed_date < opened_date",
    ),
    "dq_subcontract_window": (
        "subcontract_due_before_sent",
        "SELECT COUNT(*) AS n FROM subcontract_orders WHERE due_date < sent_date",
    ),
    "dq_operator_cert_window": (
        "operator_certs_expiry_not_after_issue",
        "SELECT COUNT(*) AS n FROM operator_certifications WHERE expiry_date <= issued_date",
    ),
    "dq_freight_terms": (
        "freight_quotes_nonpositive_terms",
        "SELECT COUNT(*) AS n FROM freight_quotes"
        " WHERE rate_cents_per_cbm <= 0 OR transit_days <= 0",
    ),
    "dq_wash_recipe_dose": (
        "wash_recipes_nonpositive_dose",
        "SELECT COUNT(*) AS n FROM wash_recipes WHERE dose_g_per_litre COLLATE DEC <= '0'",
    ),
    "dq_grade_tolerance": (
        "grade_rules_negative_tolerance",
        "SELECT COUNT(*) AS n FROM grade_rules WHERE tolerance COLLATE DEC < '0'",
    ),
    "dq_bundle_quantity": (
        "bundles_nonpositive_quantity",
        "SELECT COUNT(*) AS n FROM bundles WHERE quantity <= 0",
    ),
    "dq_cost_actual_negative": (
        "cost_actuals_negative_amount",
        "SELECT COUNT(*) AS n FROM cost_actuals WHERE amount_cents < 0",
    ),
    "dq_penalty_waiver": (
        "penalties_waived_without_reason",
        "SELECT COUNT(*) AS n FROM penalty_accruals WHERE status = 'waived' AND waiver_reason = ''",
    ),
    "dq_fabric_test_closed_pending": (
        "fabric_tests_closed_without_verdict",
        "SELECT COUNT(*) AS n FROM fabric_tests WHERE status = 'closed' AND verdict = 'pending'",
    ),
    "dq_inspection_closed_pending": (
        "inspections_closed_without_result",
        "SELECT COUNT(*) AS n FROM inspections WHERE status = 'closed' AND result = 'pending'",
    ),
    "dq_defect_record_count": (
        "defect_records_nonpositive_count",
        "SELECT COUNT(*) AS n FROM defect_records WHERE count <= 0",
    ),
    "dq_rework_terminal_date": (
        "rework_terminal_without_closed_date",
        "SELECT COUNT(*) AS n FROM rework_orders"
        " WHERE status IN ('done', 'scrapped') AND closed_date = ''",
    ),
    "dq_capa_unowned_open": (
        "capa_open_without_owner",
        "SELECT COUNT(*) AS n FROM capa_actions"
        " WHERE status IN ('open', 'in_progress', 'overdue') AND owner = ''",
    ),
    "dq_finding_closed_open_capa": (
        "findings_closed_with_open_capa",
        "SELECT COUNT(DISTINCT f.id) AS n FROM audit_findings f"
        " JOIN capa_actions ca ON ca.finding_id = f.id"
        " WHERE f.status IN ('verified', 'closed')"
        " AND ca.status NOT IN ('done', 'verified')",
    ),
    "dq_certificate_valid_expired": (
        "certificates_valid_past_expiry",
        "SELECT COUNT(*) AS n FROM certificates"
        " WHERE status IN ('valid', 'expiring') AND expiry_date < :as_of",
    ),
    "dq_operator_cert_active_expired": (
        "operator_certs_active_past_expiry",
        "SELECT COUNT(*) AS n FROM operator_certifications"
        " WHERE status = 'active' AND expiry_date < :as_of",
    ),
    "dq_sample_approved_critical": (
        "samples_approved_with_critical_comments",
        "SELECT COUNT(*) AS n FROM samples sm WHERE sm.status = 'approved'"
        " AND EXISTS (SELECT 1 FROM fit_comments fc WHERE fc.sample_id = sm.id"
        " AND fc.severity = 'critical' AND fc.status = 'open')",
    ),
    "dq_chemical_limit": (
        "chemical_restrictions_nonpositive_limit",
        "SELECT COUNT(*) AS n FROM chemical_restrictions"
        " WHERE status = 'active' AND limit_value COLLATE DEC <= '0'",
    ),
    "dq_grade_step_zero": (
        "grade_rules_zero_step",
        "SELECT COUNT(*) AS n FROM grade_rules WHERE grade_step COLLATE DEC = '0'",
    ),
    "dq_roll_dimensions": (
        "rolls_nonpositive_dimensions",
        "SELECT COUNT(*) AS n FROM fabric_rolls WHERE width_cm <= 0 OR gsm <= 0",
    ),
    "dq_inspection_unattributed": (
        "inspections_closed_without_inspector_or_date",
        "SELECT COUNT(*) AS n FROM inspections WHERE status = 'closed'"
        " AND (inspector = '' OR inspected_date = '')",
    ),
    "dq_label_void_reason": (
        "label_batches_void_without_reason",
        "SELECT COUNT(*) AS n FROM label_batches WHERE status = 'void' AND void_reason = ''",
    ),
    "dq_cutplan_dimensions": (
        "cut_plans_marker_or_plies_nonpositive",
        "SELECT COUNT(*) AS n FROM cut_plans"
        " WHERE marker_length_m COLLATE DEC <= '0' OR plies <= 0",
    ),
    "dq_bundle_stage_status": (
        "bundles_stage_status_mismatch",
        "SELECT COUNT(*) AS n FROM bundles"
        " WHERE (stage = 'shipped' AND status != 'shipped')"
        " OR (status = 'shipped' AND stage != 'shipped')",
    ),
    "dq_bundle_cancelled_plan": (
        "open_bundles_on_cancelled_cut_plans",
        "SELECT COUNT(*) AS n FROM bundles b"
        " JOIN cut_plans cp ON cp.id = b.cut_plan_id"
        " WHERE cp.status = 'cancelled' AND b.status IN ('open', 'rework')",
    ),
    "dq_operator_maintenance_line": (
        "active_operators_on_maintenance_lines",
        "SELECT COUNT(*) AS n FROM line_operators lo"
        " JOIN sewing_lines sl ON sl.id = lo.line_id"
        " WHERE sl.status = 'maintenance' AND lo.status = 'active'",
    ),
    "dq_production_hour": (
        "production_entries_hour_out_of_range",
        "SELECT COUNT(*) AS n FROM production_entries WHERE hour < 0 OR hour > 23",
    ),
    "dq_production_cancelled_order": (
        "production_entries_on_cancelled_orders",
        "SELECT COUNT(*) AS n FROM production_entries pe"
        " JOIN purchase_orders po ON po.id = pe.po_id WHERE po.status = 'cancelled'",
    ),
    "dq_finishing_closed_order": (
        "open_finishing_on_closed_orders",
        "SELECT COUNT(*) AS n FROM finishing_entries fe"
        " JOIN purchase_orders po ON po.id = fe.po_id"
        " WHERE fe.status IN ('open', 'rework')"
        " AND po.status IN ('shipped', 'closed', 'cancelled')",
    ),
    "dq_carton_colour_matrix": (
        "cartons_colour_outside_order_matrix",
        "SELECT COUNT(*) AS n FROM cartons c WHERE"
        " EXISTS (SELECT 1 FROM po_lines pl WHERE pl.po_id = c.po_id)"
        " AND NOT EXISTS (SELECT 1 FROM po_lines pl"
        "  WHERE pl.po_id = c.po_id AND pl.colour = c.colour)",
    ),
    "dq_line_roster_overcount": (
        "lines_roster_beyond_declared_operators",
        "SELECT COUNT(*) AS n FROM sewing_lines sl WHERE"
        " (SELECT COUNT(*) FROM line_operators lo WHERE lo.line_id = sl.id"
        "  AND lo.status = 'active') > sl.operators",
    ),
    "dq_carton_shipped_unlinked": (
        "shipped_cartons_without_shipment_link",
        "SELECT COUNT(*) AS n FROM cartons c WHERE c.status = 'shipped'"
        " AND NOT EXISTS (SELECT 1 FROM shipment_cartons sc"
        "  WHERE sc.carton_id = c.id)",
    ),
    "dq_bundle_terminal_rework": (
        "terminal_bundles_with_open_rework",
        "SELECT COUNT(*) AS n FROM bundles b"
        " WHERE b.status IN ('complete', 'shipped')"
        " AND EXISTS (SELECT 1 FROM rework_orders r WHERE r.bundle_id = b.id"
        "  AND r.status IN ('open', 'in_progress'))",
    ),
    "dq_label_serial_overlap": (
        "label_batches_serial_overlap",
        "SELECT COUNT(*) AS n FROM label_batches a"
        " JOIN label_batches b ON b.id > a.id AND b.po_id = a.po_id"
        "  AND b.kind = a.kind AND b.prefix = a.prefix"
        " WHERE a.status != 'void' AND b.status != 'void'"
        " AND a.start_serial <= b.start_serial + b.label_count - 1"
        " AND b.start_serial <= a.start_serial + a.label_count - 1",
    ),
    "dq_invoice_buyer_mismatch": (
        "invoices_buyer_differs_from_order",
        "SELECT COUNT(*) AS n FROM invoices i"
        " JOIN purchase_orders po ON po.id = i.po_id"
        " WHERE i.buyer_id != po.buyer_id AND i.status != 'void'",
    ),
    "dq_invoice_status_paid": (
        "invoices_status_disagrees_with_paid",
        "SELECT COUNT(*) AS n FROM invoices WHERE"
        " (status = 'paid' AND paid_cents < amount_cents)"
        " OR (status = 'issued' AND paid_cents > 0)"
        " OR (status = 'part_paid' AND (paid_cents = 0 OR paid_cents >= amount_cents))",
    ),
    "dq_lc_amount_share": (
        "lc_amounts_disagree_with_share",
        "SELECT COUNT(*) AS n FROM lc_milestones lc"
        " JOIN purchase_orders po ON po.id = lc.po_id WHERE ABS("
        " lc.amount_cents * 10000"
        " - po.quantity * po.unit_price_cents * lc.pct_bp) > 50000",
    ),
    "dq_freight_quote_expired": (
        "freight_quotes_active_past_validity",
        "SELECT COUNT(*) AS n FROM freight_quotes WHERE status = 'active' AND valid_until < :as_of",
    ),
    "dq_penalty_over_order": (
        "penalties_beyond_order_value",
        "SELECT COUNT(*) AS n FROM penalty_accruals pa"
        " JOIN purchase_orders po ON po.id = pa.po_id"
        " WHERE pa.amount_cents > po.quantity * po.unit_price_cents",
    ),
    "dq_cost_actual_before_order": (
        "cost_actuals_before_order_date",
        "SELECT COUNT(*) AS n FROM cost_actuals ca"
        " JOIN purchase_orders po ON po.id = ca.po_id"
        " WHERE ca.recorded_date < po.order_date",
    ),
    "dq_incentive_payout_unearned": (
        "incentive_payouts_without_pieces",
        "SELECT COUNT(*) AS n FROM incentive_payouts WHERE amount_cents > 0 AND pieces = 0",
    ),
    "dq_subcontract_unrated_received": (
        "subcontract_received_without_rate",
        "SELECT COUNT(*) AS n FROM subcontract_orders"
        " WHERE received_qty > 0 AND rate_cents_per_piece = 0",
    ),
    # Supply assertions: fabric, shade and trim records that
    # disagree with the reservations and stock states built on them.
    "dq_roll_rejected_reserved": (
        "rejected_rolls_still_reserved",
        "SELECT COUNT(*) AS n FROM reservations r"
        " JOIN fabric_rolls fr ON fr.id = r.roll_id"
        " WHERE r.status IN ('held', 'issued')"
        " AND fr.status IN ('rejected', 'exhausted')",
    ),
    "dq_reservation_closed_order": (
        "held_reservations_on_closed_orders",
        "SELECT COUNT(*) AS n FROM reservations r"
        " JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE r.status = 'held' AND po.status IN ('closed', 'cancelled')",
    ),
    "dq_trim_exhausted_stock": (
        "exhausted_trim_with_quantity",
        "SELECT COUNT(*) AS n FROM trim_stock WHERE status = 'exhausted' AND quantity > 0",
    ),
    "dq_roll_inspected_unreceived": (
        "inspected_rolls_without_receipt_date",
        "SELECT COUNT(*) AS n FROM fabric_rolls"
        " WHERE inspected_m COLLATE DEC > '0' AND received_date = ''",
    ),
    "dq_remnant_rejected_roll": (
        "available_remnants_on_rejected_rolls",
        "SELECT COUNT(*) AS n FROM remnants rm"
        " JOIN fabric_rolls fr ON fr.id = rm.roll_id"
        " WHERE rm.status = 'available' AND fr.status = 'rejected'",
    ),
    "dq_reservation_zero_metres": (
        "live_reservations_without_metres",
        "SELECT COUNT(*) AS n FROM reservations"
        " WHERE status IN ('held', 'issued') AND metres COLLATE DEC <= '0'",
    ),
    "dq_roll_points_uninspected": (
        "roll_points_without_inspected_metres",
        "SELECT COUNT(*) AS n FROM fabric_rolls"
        " WHERE points > 0 AND inspected_m COLLATE DEC <= '0'",
    ),
    "dq_shade_blank_reserved": (
        "held_reservations_without_shade_lot",
        "SELECT COUNT(*) AS n FROM reservations r"
        " JOIN fabric_rolls fr ON fr.id = r.roll_id"
        " WHERE r.status = 'held' AND fr.shade_lot = ''",
    ),
    # Planning assertions: TNA calendars, booking windows and line
    # rosters that disagree with the orders they plan.
    "dq_tna_planned_after_ship": ( "tna_tasks_planned_after_ship",
        "SELECT COUNT(*) AS n FROM tna_tasks t"
        " JOIN purchase_orders po ON po.id = t.po_id"
        " WHERE t.planned_date > po.ship_date",
    ),
    "dq_tna_done_after_ship": ( "tna_tasks_done_after_ship",
        "SELECT COUNT(*) AS n FROM tna_tasks t"
        " JOIN purchase_orders po ON po.id = t.po_id"
        " WHERE t.status = 'done' AND t.done_date > po.ship_date",
    ),
    "dq_tna_waived_done_date": ( "tna_tasks_waived_with_done_date",
        "SELECT COUNT(*) AS n FROM tna_tasks WHERE status = 'waived' AND done_date != ''",
    ),
    "dq_tna_blocked_closed_order": ( "blocked_tna_on_closed_orders",
        "SELECT COUNT(*) AS n FROM tna_tasks t"
        " JOIN purchase_orders po ON po.id = t.po_id"
        " WHERE t.status = 'blocked' AND po.status IN ('closed','cancelled')",
    ),
    "dq_tna_planned_before_order": ( "tna_tasks_planned_before_order",
        "SELECT COUNT(*) AS n FROM tna_tasks t"
        " JOIN purchase_orders po ON po.id = t.po_id"
        " WHERE t.planned_date < po.order_date",
    ),
    "dq_booking_cutoff_after_ship": ( "booking_cutoffs_after_ship_date",
        "SELECT COUNT(*) AS n FROM shipment_bookings bk"
        " JOIN purchase_orders po ON po.id = bk.po_id"
        " WHERE bk.status IN ('booked','confirmed','loaded')"
        " AND bk.cutoff_date > po.ship_date",
    ),
    "dq_shipment_before_order": ( "shipments_before_order_date",
        "SELECT COUNT(*) AS n FROM shipments sh"
        " JOIN purchase_orders po ON po.id = sh.po_id"
        " WHERE sh.ship_date < po.order_date",
    ),
    "dq_carton_held_linked": ( "held_cartons_linked_to_shipments",
        "SELECT COUNT(*) AS n FROM cartons c"
        " JOIN shipment_cartons sc ON sc.carton_id = c.id"
        " WHERE c.status = 'held'",
    ),
    "dq_line_idle_roster": ( "active_operators_on_idle_lines",
        "SELECT COUNT(*) AS n FROM line_operators lo"
        " JOIN sewing_lines sl ON sl.id = lo.line_id"
        " WHERE sl.status = 'idle' AND lo.status = 'active'",
    ),
    "dq_production_future_entry": ( "production_entries_after_as_of",
        "SELECT COUNT(*) AS n FROM production_entries WHERE entry_date > :as_of",
    ),
    # Workplace assertions: crew, safety and resource records that
    # disagree with the states built on them.
    "dq_operator_left_cert_active": ( "left_operators_with_active_certs",
        "SELECT COUNT(*) AS n FROM operator_certifications oc"
        " JOIN line_operators lo ON lo.operator_code = oc.operator_code"
        " WHERE oc.status = 'active' AND lo.status = 'left'",
    ),
    "dq_finding_critical_no_capa": ( "critical_findings_without_capa",
        "SELECT COUNT(*) AS n FROM audit_findings f"
        " WHERE f.severity = 'critical'"
        " AND f.status IN ('open','corrective_action')"
        " AND NOT EXISTS (SELECT 1 FROM capa_actions c WHERE c.finding_id = f.id)",
    ),
    "dq_capa_past_due_open": ( "capa_actions_past_due_still_open",
        "SELECT COUNT(*) AS n FROM capa_actions"
        " WHERE status IN ('open','in_progress') AND due_date < :as_of",
    ),
    "dq_maintenance_done_no_date": ( "maintenance_done_without_completed_date",
        "SELECT COUNT(*) AS n FROM maintenance_jobs"
        " WHERE status = 'done' AND completed_date = ''",
    ),
    "dq_maintenance_retired_machine": ( "open_jobs_on_retired_machines",
        "SELECT COUNT(*) AS n FROM maintenance_jobs mj"
        " JOIN machines m ON m.id = mj.machine_id"
        " WHERE mj.status IN ('scheduled','in_progress') AND m.status = 'retired'",
    ),
    "dq_meter_retired_readings": ( "retired_meters_with_recorded_readings",
        "SELECT COUNT(*) AS n FROM (SELECT um.id FROM utility_meters um"
        " JOIN meter_readings mr ON mr.meter_id = um.id"
        " WHERE um.status = 'retired' AND mr.status = 'recorded'"
        " GROUP BY um.id)",
    ),
    "dq_meter_reading_value_drop": ( "meter_readings_below_previous_value",
        "SELECT COUNT(*) AS n FROM meter_readings mr"
        " WHERE mr.status = 'recorded' AND EXISTS ("
        "  SELECT 1 FROM meter_readings prev WHERE prev.meter_id = mr.meter_id"
        "  AND prev.status = 'recorded' AND prev.reading_date < mr.reading_date"
        "  AND prev.value COLLATE DEC > mr.value)",
    ),
    "dq_wash_done_no_date": ( "wash_batches_done_without_completed_date",
        "SELECT COUNT(*) AS n FROM wash_batches"
        " WHERE status = 'done' AND completed_date = ''",
    ),
    "dq_incentive_paid_below_threshold": ( "incentive_payouts_paid_below_threshold",
        "SELECT COUNT(*) AS n FROM incentive_payouts p"
        " JOIN incentive_schemes s ON s.id = p.scheme_id"
        " WHERE p.status = 'paid' AND p.efficiency_bp < s.threshold_bp",
    ),
    "dq_line_maintenance_roster": ( "active_operators_on_maintenance_lines",
        "SELECT COUNT(*) AS n FROM line_operators lo"
        " JOIN sewing_lines sl ON sl.id = lo.line_id"
        " WHERE sl.status = 'maintenance' AND lo.status = 'active'",
    ),
    # Order-depth assertions: buyer, style and tech-pack records
    # that disagree with the orders built on them.
    "dq_buyer_closed_open_orders": ( "closed_buyers_with_open_orders",
        "SELECT COUNT(DISTINCT b.id) AS n FROM buyers b"
        " JOIN purchase_orders po ON po.buyer_id = b.id"
        " WHERE b.status = 'closed'"
        " AND po.status IN ('confirmed','in_production')",
    ),
    "dq_style_discontinued_open": ( "discontinued_styles_with_open_orders",
        "SELECT COUNT(DISTINCT s.id) AS n FROM styles s"
        " JOIN purchase_orders po ON po.style_id = s.id"
        " WHERE s.status = 'discontinued'"
        " AND po.status IN ('confirmed','in_production')",
    ),
    "dq_style_production_no_bom": ( "production_styles_without_bom",
        "SELECT COUNT(*) AS n FROM styles s WHERE s.status = 'production'"
        " AND NOT EXISTS (SELECT 1 FROM bom_lines bl WHERE bl.style_id = s.id)",
    ),
    "dq_style_production_no_ops": ( "production_styles_without_operations",
        "SELECT COUNT(*) AS n FROM styles s WHERE s.status = 'production'"
        " AND NOT EXISTS (SELECT 1 FROM operations op WHERE op.style_id = s.id)",
    ),
    "dq_style_approved_no_grade": ( "approved_styles_without_grade_rules",
        "SELECT COUNT(*) AS n FROM styles s"
        " WHERE s.status IN ('approved','production')"
        " AND NOT EXISTS (SELECT 1 FROM grade_rules gr WHERE gr.style_id = s.id)",
    ),
    "dq_bom_duplicate_item": ( "duplicate_bom_item_lines",
        "SELECT COUNT(*) AS n FROM (SELECT style_id FROM bom_lines"
        " GROUP BY style_id, item_kind, item_code HAVING COUNT(*) > 1)",
    ),
    "dq_operation_seq_gap": ( "operation_bulletins_with_sequence_gaps",
        "SELECT COUNT(*) AS n FROM (SELECT style_id FROM operations"
        " GROUP BY style_id HAVING MIN(seq) != 1 OR MAX(seq) != COUNT(*))",
    ),
    "dq_buyer_contact_missing": ( "open_order_buyers_without_contact",
        "SELECT COUNT(DISTINCT b.id) AS n FROM buyers b"
        " JOIN purchase_orders po ON po.buyer_id = b.id"
        " WHERE COALESCE(b.contact_email, '') = ''"
        " AND po.status IN ('confirmed','in_production')",
    ),
    "dq_style_target_missing": ( "approved_styles_without_target_cost",
        "SELECT COUNT(*) AS n FROM styles"
        " WHERE status IN ('approved','production') AND target_cost_cents = 0",
    ),
    "dq_amendment_terminal_order": ( "open_amendments_on_terminal_orders",
        "SELECT COUNT(*) AS n FROM order_amendments oa"
        " JOIN purchase_orders po ON po.id = oa.po_id"
        " WHERE oa.status IN ('proposed','approved')"
        " AND po.status IN ('closed','cancelled')",
    ),
}
DQ_KINDS = frozenset(kind for kind in PIPELINE_WATCHES if kind.startswith("dq_"))
PIPELINE_KINDS = tuple(PIPELINE_WATCHES)
