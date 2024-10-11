"""Finance, compliance, style and audit reports.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`;
adding a report is adding a row here, not copying a handler.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

FINANCE_REPORTS: tuple[Report, ...] = reports(
    "style-smv | Styles by SMV with operation count | SELECT st.code AS style, st.category, "
    "st.smv_minutes, COUNT(op.id) AS operations FROM styles st LEFT JOIN operations op ON "
    "op.style_id = st.id GROUP BY st.code, st.category, st.smv_minutes ORDER BY "
    "CAST(st.smv_minutes AS REAL) DESC LIMIT :limit",
    "audit-activity | Audit rows by actor and action (all time) | SELECT actor, action, "
    "COUNT(*) AS events FROM audit_log GROUP BY actor, action ORDER BY events DESC LIMIT :limit",
    "bundle-shortages | Bundles marked short by colour and size | SELECT colour, size, COUNT(*) "
    "AS bundles, SUM(quantity) AS pieces FROM bundles WHERE status = 'short' GROUP BY colour, "
    "size ORDER BY pieces DESC LIMIT :limit",
    "fabric-test-failures | Closed fabric tests that failed, by kind | SELECT kind, COUNT(*) AS "
    "failures, COUNT(DISTINCT roll_id) AS rolls FROM fabric_tests WHERE status = 'closed' AND "
    "verdict = 'fail' GROUP BY kind ORDER BY failures DESC LIMIT :limit",
    "remnant-stock | Available remnant metres by colour and shade lot | SELECT colour, "
    "shade_lot, COUNT(*) AS pieces, SUM(CAST(metres AS REAL)) AS metres FROM remnants WHERE "
    "status = 'available' GROUP BY colour, shade_lot ORDER BY metres DESC LIMIT :limit",
    "finishing-progress | Finished pieces by process across open orders | SELECT process, "
    "SUM(quantity) AS done_pieces, SUM(defects) AS defects FROM finishing_entries WHERE status "
    "= 'done' GROUP BY process ORDER BY process LIMIT :limit",
    "lc-milestones-due | Unpaid LC milestones by due date | SELECT po.code AS po, lc.code AS "
    "milestone, lc.name, lc.amount_cents, lc.due_date, lc.status, CAST(julianday(lc.due_date) - "
    "julianday(:as_of) AS INTEGER) AS days_to_due FROM lc_milestones lc JOIN purchase_orders po "
    "ON po.id = lc.po_id WHERE lc.status != 'paid' ORDER BY lc.due_date LIMIT :limit",
    "capa-actions-overdue | Overdue CAPA actions with finding severity | SELECT f.code AS "
    "finding, f.severity, c.code AS action_code, c.owner, c.due_date, CAST(julianday(:as_of) - "
    "julianday(c.due_date) AS INTEGER) AS days_overdue FROM capa_actions c JOIN audit_findings "
    "f ON f.id = c.finding_id WHERE c.status NOT IN ('done', 'verified') AND c.due_date < "
    ":as_of ORDER BY days_overdue DESC LIMIT :limit",
    "cost-actuals-by-order | Actual cost recorded per purchase order | SELECT po.code AS po, "
    "SUM(ca.amount_cents) AS actual_cents, COUNT(*) AS entries FROM cost_actuals ca JOIN "
    "purchase_orders po ON po.id = ca.po_id GROUP BY po.code ORDER BY actual_cents DESC LIMIT "
    ":limit",
    "chemical-restrictions-active | Active chemical restrictions on file | SELECT code, "
    "substance, limit_value, unit, applies_to FROM chemical_restrictions WHERE status = "
    "'active' ORDER BY substance LIMIT :limit",
    "shipment-packing | Linked cartons and pieces per shipment | SELECT s.code AS shipment, "
    "s.quantity AS declared, COUNT(sc.id) AS cartons, COALESCE(SUM(c.quantity), 0) AS "
    "linked_pieces FROM shipments s LEFT JOIN shipment_cartons sc ON sc.shipment_id = s.id LEFT "
    "JOIN cartons c ON c.id = sc.carton_id GROUP BY s.code, s.quantity ORDER BY s.code LIMIT "
    ":limit",
    "operator-efficiency | Average operator efficiency by line and grade | SELECT sl.code AS "
    "line, lo.skill_grade, COUNT(*) AS operators, CAST(AVG(lo.efficiency_bp) AS INTEGER) AS "
    "avg_efficiency_bp FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id WHERE "
    "lo.status = 'active' GROUP BY sl.code, lo.skill_grade ORDER BY sl.code, lo.skill_grade "
    "LIMIT :limit",
    "buyer-payment-behaviour | Invoiced, paid and outstanding by buyer | SELECT b.code AS "
    "buyer, SUM(i.amount_cents) AS invoiced_cents, SUM(i.paid_cents) AS paid_cents, "
    "SUM(i.amount_cents - i.paid_cents) AS outstanding_cents FROM buyers b JOIN invoices i ON "
    "i.buyer_id = b.id WHERE i.status != 'void' GROUP BY b.code ORDER BY outstanding_cents DESC "
    "LIMIT :limit",
    "cut-plan-efficiency | Marker efficiency and planned quantity by cut plan | SELECT cp.code "
    "AS cut_plan, po.code AS po, cp.efficiency_bp, cp.planned_qty, cp.plies, cp.status FROM "
    "cut_plans cp JOIN purchase_orders po ON po.id = cp.po_id ORDER BY cp.efficiency_bp DESC "
    "LIMIT :limit",
    "reservations-by-order | Held and issued fabric metres per purchase order | SELECT po.code "
    "AS po, r.status, COUNT(*) AS reservations, SUM(CAST(r.metres AS REAL)) AS metres FROM "
    "reservations r JOIN purchase_orders po ON po.id = r.po_id WHERE r.status IN ('held', "
    "'issued') GROUP BY po.code, r.status ORDER BY po.code, r.status LIMIT :limit",
    "defects-by-category | Recorded defects by category and severity | SELECT category, "
    "severity, SUM(count) AS defects FROM defect_records GROUP BY category, severity ORDER BY "
    "defects DESC LIMIT :limit",
    "orders-by-buyer-status | Orders, pieces and value by buyer and status | SELECT b.code AS "
    "buyer, po.status, COUNT(*) AS orders, SUM(po.quantity) AS pieces, SUM(po.quantity * "
    "po.unit_price_cents) AS value_cents FROM purchase_orders po JOIN buyers b ON b.id = "
    "po.buyer_id GROUP BY b.code, po.status ORDER BY b.code, po.status LIMIT :limit",
    "style-order-book | Open orders and pieces by style with SMV | SELECT s.code AS style, "
    "s.category, s.smv_minutes, COUNT(po.id) AS open_orders, SUM(po.quantity) AS pieces FROM "
    "styles s JOIN purchase_orders po ON po.style_id = s.id WHERE po.status IN "
    "('confirmed','in_production') GROUP BY s.code, s.category, s.smv_minutes ORDER BY pieces "
    "DESC LIMIT :limit",
    "fabric-by-shade-lot | Rolls and metres by fabric, colour and shade lot | SELECT "
    "fabric_code, colour, shade_lot, status, COUNT(*) AS rolls, SUM(CAST(length_m AS REAL)) AS "
    "length_m FROM fabric_rolls GROUP BY fabric_code, colour, shade_lot, status ORDER BY "
    "fabric_code, colour, shade_lot LIMIT :limit",
    "roll-ageing | Oldest rolls still awaiting inspection or issue | SELECT code AS roll, "
    "fabric_code, colour, status, received_date, CAST(julianday(:as_of) - "
    "julianday(received_date) AS INTEGER) AS age_days, CAST(length_m AS REAL) AS length_m FROM "
    "fabric_rolls WHERE status IN ('received','inspected') AND received_date != '' ORDER BY "
    "age_days DESC, code LIMIT :limit",
    "penalty-exposure-by-buyer | Accrued and invoiced late penalty by buyer | SELECT b.code AS "
    "buyer, COUNT(DISTINCT pa.po_id) AS orders, SUM(CASE WHEN pa.status = 'accrued' THEN "
    "pa.amount_cents ELSE 0 END) AS accrued_cents, SUM(CASE WHEN pa.status = 'invoiced' THEN "
    "pa.amount_cents ELSE 0 END) AS invoiced_cents, SUM(CASE WHEN pa.status = 'waived' THEN "
    "pa.amount_cents ELSE 0 END) AS waived_cents FROM penalty_accruals pa JOIN purchase_orders "
    "po ON po.id = pa.po_id JOIN buyers b ON b.id = po.buyer_id GROUP BY b.code ORDER BY "
    "accrued_cents DESC LIMIT :limit",
    "accruals-by-status | Penalty accrual count and amount by status | SELECT status, COUNT(*) "
    "AS accruals, SUM(amount_cents) AS amount_cents, MAX(week_no) AS latest_week FROM "
    "penalty_accruals GROUP BY status ORDER BY status LIMIT :limit",
    "debit-notes-open | Open debit notes with outstanding balance by order | SELECT dn.code AS "
    "debit_note, po.code AS po, dn.status, dn.amount_cents, dn.paid_cents, dn.amount_cents - "
    "dn.paid_cents AS outstanding_cents, dn.issued_date FROM debit_notes dn JOIN "
    "purchase_orders po ON po.id = dn.po_id WHERE dn.status IN ('issued', 'accepted', "
    "'disputed') ORDER BY dn.issued_date, dn.code LIMIT :limit",
    "payouts-by-line | Incentive payouts and amount by line and period | SELECT l.code AS line, "
    "p.period, COUNT(*) AS payouts, SUM(p.pieces) AS pieces, SUM(p.amount_cents) AS "
    "amount_cents, SUM(CASE WHEN p.amount_cents = 0 THEN 1 ELSE 0 END) AS zero_payouts FROM "
    "incentive_payouts p JOIN sewing_lines l ON l.id = p.line_id GROUP BY l.code, p.period "
    "ORDER BY p.period, l.code LIMIT :limit",
    "payouts-by-status | Incentive payout count and amount by status | SELECT status, COUNT(*) "
    "AS payouts, SUM(amount_cents) AS amount_cents, SUM(pieces) AS pieces FROM "
    "incentive_payouts GROUP BY status ORDER BY status LIMIT :limit",
    "zero-payout-reasons | Zero incentive payouts by recorded reason | SELECT reason, COUNT(*) "
    "AS payouts FROM incentive_payouts WHERE amount_cents = 0 GROUP BY reason ORDER BY payouts "
    "DESC LIMIT :limit",
    "penalty-by-month | Penalty accruals by month accrued | SELECT substr(accrued_date, 1, 7) "
    "AS month, COUNT(*) AS accruals, SUM(amount_cents) AS amount_cents, SUM(CASE WHEN status IN "
    "('accrued','invoiced') THEN amount_cents ELSE 0 END) AS open_cents FROM penalty_accruals "
    "GROUP BY month ORDER BY month LIMIT :limit",
    "debit-notes-by-buyer | Debit notes and outstanding by buyer | SELECT b.code AS buyer, "
    "COUNT(*) AS notes, SUM(d.amount_cents) AS amount_cents, SUM(d.amount_cents - d.paid_cents) "
    "AS outstanding_cents FROM debit_notes d JOIN purchase_orders po ON po.id = d.po_id JOIN "
    "buyers b ON b.id = po.buyer_id WHERE d.status != 'settled' GROUP BY b.code ORDER BY "
    "outstanding_cents DESC LIMIT :limit",
    "incentives-by-scheme | Incentive payouts by scheme and status | SELECT s.code AS scheme, "
    "p.status, COUNT(*) AS payouts, SUM(p.amount_cents) AS amount_cents, SUM(p.pieces) AS "
    "pieces FROM incentive_payouts p JOIN incentive_schemes s ON s.id = p.scheme_id GROUP BY "
    "s.code, p.status ORDER BY s.code, p.status LIMIT :limit",
    "quotes-expiring-soon | Active freight quotes expiring within 30 days of as-of | SELECT "
    "code, carrier, method, origin, destination, rate_cents_per_cbm, valid_until, "
    "CAST(julianday(valid_until) - julianday(:as_of) AS INTEGER) AS days_left FROM "
    "freight_quotes WHERE status = 'active' AND valid_until >= :as_of AND valid_until <= "
    "date(:as_of, '+30 days') ORDER BY valid_until LIMIT :limit",
    "subcontract-by-vendor | Subcontract volume, rejects and payable by vendor | SELECT vendor, "
    "COUNT(*) AS orders, SUM(quantity) AS sent, SUM(received_qty) AS received, "
    "SUM(rejected_qty) AS rejected, SUM(received_qty * rate_cents_per_piece) AS payable_cents "
    "FROM subcontract_orders WHERE status != 'cancelled' GROUP BY vendor ORDER BY payable_cents "
    "DESC LIMIT :limit",
    "subcontract-open | Open subcontract orders by due date | SELECT s.code, s.vendor, "
    "s.process, po.code AS po, s.quantity - s.received_qty - s.rejected_qty AS outstanding, "
    "s.due_date, CAST(julianday(s.due_date) - julianday(:as_of) AS INTEGER) AS days_to_due FROM "
    "subcontract_orders s JOIN purchase_orders po ON po.id = s.po_id WHERE s.status IN "
    "('sent','partially_received') ORDER BY s.due_date LIMIT :limit",
    "maintenance-cost-by-kind | Maintenance downtime and cost by job kind | SELECT kind, "
    "COUNT(*) AS jobs_done, SUM(downtime_minutes) AS downtime_minutes, SUM(cost_cents) AS "
    "cost_cents, ROUND(AVG(downtime_minutes), 1) AS avg_downtime FROM maintenance_jobs WHERE "
    "status = 'done' GROUP BY kind ORDER BY cost_cents DESC LIMIT :limit",
    "energy-by-month | Utility consumption and cost by month and kind | SELECT "
    "substr(r.reading_date, 1, 7) AS month, m.kind, SUM(CAST(r.consumption AS REAL)) AS "
    "consumption, SUM(r.cost_cents) AS cost_cents FROM meter_readings r JOIN utility_meters m "
    "ON m.id = r.meter_id WHERE r.status = 'recorded' GROUP BY month, m.kind ORDER BY month, "
    "m.kind LIMIT :limit",
    "subcontract-by-process | Subcontract volume and reject rate by process | SELECT process, "
    "COUNT(*) AS orders, SUM(quantity) AS sent, SUM(received_qty) AS received, "
    "SUM(rejected_qty) AS rejected, SUM(received_qty * rate_cents_per_piece) AS payable_cents "
    "FROM subcontract_orders WHERE status != 'cancelled' GROUP BY process ORDER BY "
    "payable_cents DESC LIMIT :limit",
    "incentives-by-period | Incentive payouts by period | SELECT period, COUNT(*) AS payouts, "
    "SUM(pieces) AS pieces, SUM(amount_cents) AS amount_cents, SUM(CASE WHEN amount_cents = 0 "
    "THEN 1 ELSE 0 END) AS zero_payouts FROM incentive_payouts GROUP BY period ORDER BY period "
    "LIMIT :limit",
    "buyer-exposure-book | Open orders plus outstanding invoices by buyer | SELECT b.code AS "
    "buyer, COALESCE((SELECT SUM(quantity * unit_price_cents) FROM purchase_orders WHERE "
    "buyer_id = b.id AND status IN ('confirmed','in_production')), 0) AS open_orders_cents, "
    "COALESCE((SELECT SUM(amount_cents - paid_cents) FROM invoices WHERE buyer_id = b.id "
    "AND status IN ('issued','part_paid','overdue')), 0) AS outstanding_cents FROM buyers b "
    "WHERE b.status != 'closed' ORDER BY outstanding_cents DESC, b.code LIMIT :limit",
    "invoice-ageing-by-buyer | Outstanding invoice cents by ageing bucket and buyer | SELECT "
    "b.code AS buyer, SUM(CASE WHEN i.due_date >= :as_of THEN i.amount_cents - i.paid_cents "
    "ELSE 0 END) AS current_cents, SUM(CASE WHEN julianday(:as_of) - julianday(i.due_date) "
    "BETWEEN 1 AND 30 THEN i.amount_cents - i.paid_cents ELSE 0 END) AS overdue_1_30_cents, "
    "SUM(CASE WHEN julianday(:as_of) - julianday(i.due_date) BETWEEN 31 AND 60 THEN "
    "i.amount_cents - i.paid_cents ELSE 0 END) AS overdue_31_60_cents, "
    "SUM(CASE WHEN julianday(:as_of) - julianday(i.due_date) > 60 THEN "
    "i.amount_cents - i.paid_cents ELSE 0 END) AS overdue_over_60_cents FROM invoices i "
    "JOIN buyers b ON b.id = i.buyer_id WHERE i.status IN ('issued','part_paid','overdue') "
    "AND i.amount_cents > i.paid_cents GROUP BY b.code ORDER BY b.code LIMIT :limit",
    "penalty-accruals-by-buyer | Penalty accrual cents by status and buyer | SELECT b.code AS "
    "buyer, pa.status, COUNT(*) AS accruals, SUM(pa.amount_cents) AS amount_cents FROM "
    "penalty_accruals pa JOIN purchase_orders po ON po.id = pa.po_id JOIN buyers b ON "
    "b.id = po.buyer_id GROUP BY b.code, pa.status ORDER BY b.code, pa.status LIMIT :limit",
    "subcontract-yield-by-vendor-month | Subcontract yield and reject rate by vendor and "
    "sent month | SELECT vendor, substr(sent_date, 1, 7) AS month, COUNT(*) AS orders, "
    "SUM(quantity) AS sent, SUM(received_qty) AS received, SUM(rejected_qty) AS rejected, "
    "ROUND(SUM(received_qty) * 100.0 / SUM(quantity), 2) AS yield_pct, "
    "ROUND(SUM(rejected_qty) * 100.0 / NULLIF(SUM(received_qty) + SUM(rejected_qty), 0), 2) "
    "AS reject_rate_pct, SUM(received_qty * rate_cents_per_piece) AS payable_cents "
    "FROM subcontract_orders WHERE status != 'cancelled' GROUP BY vendor, month "
    "ORDER BY month DESC, vendor LIMIT :limit",
    "subcontract-overdue-by-vendor | Overdue open subcontract pieces and value by vendor | "
    "SELECT vendor, COUNT(*) AS overdue_orders, "
    "SUM(quantity - received_qty - rejected_qty) AS overdue_outstanding, "
    "SUM((quantity - received_qty - rejected_qty) * rate_cents_per_piece) "
    "AS outstanding_value_cents, MIN(due_date) AS oldest_due, "
    "CAST(julianday(:as_of) - julianday(MIN(due_date)) AS INTEGER) AS max_days_late "
    "FROM subcontract_orders WHERE status IN ('sent','partially_received') "
    "AND due_date < :as_of GROUP BY vendor "
    "ORDER BY overdue_outstanding DESC, vendor LIMIT :limit",
    "subcontract-process-rate-book | Contracted subcontract rate spread by process | "
    "SELECT process, COUNT(DISTINCT vendor) AS vendors, COUNT(*) AS orders, "
    "SUM(quantity) AS sent, MIN(rate_cents_per_piece) AS min_rate_cents, "
    "MAX(rate_cents_per_piece) AS max_rate_cents, "
    "ROUND(SUM(quantity * rate_cents_per_piece) * 1.0 / SUM(quantity), 2) "
    "AS sent_weighted_rate_cents, SUM(received_qty * rate_cents_per_piece) AS payable_cents "
    "FROM subcontract_orders WHERE status != 'cancelled' GROUP BY process "
    "ORDER BY process LIMIT :limit",
    "lc-coverage-by-buyer | LC scheduled coverage and overdue value by buyer | SELECT "
    "buyer, COUNT(*) AS open_orders, SUM(po_value_cents) AS po_value_cents, "
    "SUM(scheduled_cents) AS scheduled_cents, "
    "SUM(po_value_cents - scheduled_cents) AS unscheduled_cents, "
    "ROUND(SUM(scheduled_cents) * 100.0 / SUM(po_value_cents), 2) AS coverage_pct, "
    "SUM(overdue_cents) AS overdue_cents FROM ("
    "SELECT b.code AS buyer, po.quantity * po.unit_price_cents AS po_value_cents, "
    "COALESCE(m.scheduled_cents, 0) AS scheduled_cents, "
    "COALESCE(m.overdue_cents, 0) AS overdue_cents "
    "FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id "
    "LEFT JOIN (SELECT po_id, SUM(amount_cents) AS scheduled_cents, "
    "SUM(CASE WHEN status IN ('pending','due','overdue') AND due_date < :as_of "
    "THEN amount_cents ELSE 0 END) AS overdue_cents "
    "FROM lc_milestones GROUP BY po_id) m ON m.po_id = po.id "
    "WHERE po.status IN ('confirmed','in_production')) "
    "GROUP BY buyer ORDER BY overdue_cents DESC, buyer LIMIT :limit",
    "certificate-expiry-by-issuer | Certificate expiry risk by issuer | SELECT issuer, "
    "COUNT(*) AS certificates, COUNT(DISTINCT kind) AS kinds, "
    "SUM(CASE WHEN status != 'revoked' AND expiry_date < :as_of THEN 1 ELSE 0 END) "
    "AS expired, "
    "SUM(CASE WHEN status != 'revoked' AND expiry_date >= :as_of "
    "AND expiry_date <= date(:as_of, '+90 days') THEN 1 ELSE 0 END) AS expiring_90d, "
    "SUM(CASE WHEN status != 'revoked' "
    "AND expiry_date > date(:as_of, '+90 days') THEN 1 ELSE 0 END) AS current, "
    "SUM(CASE WHEN status = 'revoked' THEN 1 ELSE 0 END) AS revoked, "
    "MIN(CASE WHEN status != 'revoked' THEN expiry_date END) AS earliest_expiry "
    "FROM certificates GROUP BY issuer ORDER BY expired DESC, issuer LIMIT :limit",
    "freight-quote-staleness-by-carrier | Freight quote staleness and live lanes by carrier | "
    "SELECT carrier, COUNT(*) AS quotes, "
    "SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active, "
    "SUM(CASE WHEN status = 'active' AND valid_until < :as_of THEN 1 ELSE 0 END) AS stale, "
    "SUM(CASE WHEN status = 'active' AND valid_until >= :as_of "
    "AND valid_until <= date(:as_of, '+30 days') THEN 1 ELSE 0 END) AS expiring_30d, "
    "SUM(CASE WHEN status = 'expired' THEN 1 ELSE 0 END) AS expired, "
    "COUNT(DISTINCT CASE WHEN status = 'active' AND valid_until >= :as_of "
    "THEN origin || '|' || destination || '|' || method END) AS live_lanes, "
    "MIN(CASE WHEN status = 'active' AND valid_until >= :as_of "
    "THEN rate_cents_per_cbm END) AS min_live_rate_cents "
    "FROM freight_quotes WHERE status != 'withdrawn' GROUP BY carrier "
    "ORDER BY stale DESC, carrier LIMIT :limit",
)
