"""Data-quality assertions, second family: dimensions to amendments.

The later assertion catalogue, split from
:mod:`stitchledger.pipeline_watches` so each family reads as one
table; kinds keep their original declaration order when the two
families merge there.
"""

from __future__ import annotations

# Declared assertions: kind -> (summary key, count SQL with :as_of).
DQ_DEPTH_WATCHES: dict[str, tuple[str, str]] = {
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
