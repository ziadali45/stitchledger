"""Round-6 insight reports, second family: recovery, lag and yield.

Declared SQL rows over the shared runner. These answer the recovery
and lag questions the first round-6 family does not: penalty days
behind accruals, debit-note recovery, sample decision cycle,
fit-comment verification backlog, incentive payout by efficiency
band, subcontract received yield, certification and audit-finding
horizons against as_of, finishing rework share, CAPA verification
lag, actual cost per piece, and operator-hour productivity. Money
stays integer cents; decimal aggregates use the exact dec_*
functions; the runner appends the bound limit once.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND6_MORE_REPORTS: tuple[Report, ...] = reports(
    "penalty-days-late-by-buyer | Accrued penalty value and days late by buyer | SELECT "
    "b.code AS buyer, COUNT(*) AS accruals, SUM(p.days_late) AS total_days_late, "
    "MAX(p.days_late) AS worst_days_late, SUM(p.amount_cents) AS amount_cents "
    "FROM penalty_accruals p JOIN purchase_orders po ON po.id = p.po_id "
    "JOIN buyers b ON b.id = po.buyer_id WHERE p.status IN ('accrued','invoiced') "
    "GROUP BY b.code ORDER BY amount_cents DESC",
    "debit-note-recovery-rate | Debit note value recovered by status | SELECT "
    "status, COUNT(*) AS notes, SUM(amount_cents) AS amount_cents, "
    "SUM(paid_cents) AS paid_cents, SUM(amount_cents - paid_cents) AS outstanding_cents "
    "FROM debit_notes GROUP BY status ORDER BY outstanding_cents DESC",
    "sample-round-cycle-by-kind | Sample decision cycle days by kind and round | SELECT "
    "kind, round_no, COUNT(*) AS samples, "
    "dec_avg(CAST(julianday(decision_date) - julianday(sent_date) AS INTEGER), 1) "
    "AS avg_cycle_days, "
    "SUM(CASE WHEN decision_date IS NULL OR decision_date = '' THEN 1 ELSE 0 END) "
    "AS undecided FROM samples GROUP BY kind, round_no ORDER BY kind, round_no",
    "fit-comment-verification-backlog | Open fit comments by area and severity | SELECT "
    "area, severity, COUNT(*) AS comments, "
    "SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_comments, "
    "SUM(CASE WHEN status = 'addressed' THEN 1 ELSE 0 END) AS awaiting_verification "
    "FROM fit_comments WHERE status != 'verified' "
    "GROUP BY area, severity ORDER BY comments DESC, area",
    "incentive-efficiency-band-payout | Incentive payout by efficiency band | SELECT "
    "CASE WHEN efficiency_bp >= 9000 THEN '90_plus' "
    "WHEN efficiency_bp >= 7500 THEN '75_to_90' "
    "WHEN efficiency_bp >= 6000 THEN '60_to_75' ELSE 'under_60' END AS band, "
    "COUNT(*) AS payouts, SUM(pieces) AS pieces, SUM(amount_cents) AS amount_cents "
    "FROM incentive_payouts GROUP BY band ORDER BY band",
    "amendment-impact-by-kind | Order amendments by kind and status with stated values | SELECT "
    "kind, status, COUNT(*) AS amendments, SUM(new_quantity) AS stated_new_quantity, "
    "SUM(new_price_cents) AS stated_new_price_cents FROM order_amendments "
    "GROUP BY kind, status ORDER BY kind, amendments DESC",
    "subcontract-received-yield-by-vendor | Subcontract received yield by vendor | SELECT "
    "vendor, process, COUNT(*) AS orders, SUM(quantity) AS sent_qty, "
    "SUM(received_qty) AS received_qty, "
    "SUM(quantity * rate_cents_per_piece) AS order_value_cents "
    "FROM subcontract_orders GROUP BY vendor, process ORDER BY order_value_cents DESC",
    "certification-expiry-horizon | Operator certifications by expiry horizon | SELECT "
    "skill, level, COUNT(*) AS certifications, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired, "
    "SUM(CASE WHEN expiry_date >= :as_of AND expiry_date <= date(:as_of, '+90 days') "
    "THEN 1 ELSE 0 END) AS expiring_90d, MIN(expiry_date) AS next_expiry "
    "FROM operator_certifications GROUP BY skill, level ORDER BY expired DESC, skill",
    "reservation-held-by-fabric-colour | Held reservation metres by fabric and colour | SELECT "
    "fr.fabric_code, fr.colour, COUNT(*) AS reservations, "
    "dec_round(dec_sum(r.metres), 1) AS held_m, COUNT(DISTINCT r.po_id) AS orders "
    "FROM reservations r JOIN fabric_rolls fr ON fr.id = r.roll_id "
    "WHERE r.status = 'held' GROUP BY fr.fabric_code, fr.colour "
    "ORDER BY held_m COLLATE DEC DESC",
    "label-serial-span-by-order | Label counts and serial span by order and kind | SELECT "
    "po.code AS po, lb.kind, COUNT(*) AS batches, SUM(lb.label_count) AS labels, "
    "MIN(lb.start_serial) AS first_serial, "
    "MAX(lb.start_serial + lb.label_count - 1) AS last_serial "
    "FROM label_batches lb JOIN purchase_orders po ON po.id = lb.po_id "
    "WHERE lb.status != 'void' GROUP BY po.code, lb.kind ORDER BY labels DESC",
    "barcode-retired-share-by-style | Barcode assignments active and retired by style | SELECT "
    "s.code AS style, COUNT(*) AS assignments, "
    "SUM(CASE WHEN ba.status = 'active' THEN 1 ELSE 0 END) AS active, "
    "SUM(CASE WHEN ba.status = 'retired' THEN 1 ELSE 0 END) AS retired, "
    "SUM(CASE WHEN ba.upc IS NULL OR ba.upc = '' THEN 1 ELSE 0 END) AS missing_upc "
    "FROM barcode_assignments ba JOIN styles s ON s.id = ba.style_id "
    "GROUP BY s.code ORDER BY assignments DESC, s.code",
    "wash-batch-weight-yield | Wash quantity and garment weight by recipe process | SELECT "
    "wr.process, COUNT(*) AS batches, SUM(wb.quantity) AS pieces, "
    "dec_round(dec_sum(wb.garment_weight_kg), 1) AS garment_kg, "
    "dec_round(dec_div(dec_sum(wb.garment_weight_kg), SUM(wb.quantity)), 3) "
    "AS kg_per_piece FROM wash_batches wb "
    "JOIN wash_recipes wr ON wr.id = wb.recipe_id "
    "WHERE wb.status = 'done' GROUP BY wr.process ORDER BY pieces DESC",
    "machine-kind-age-profile | Machine count and average age by kind and status | SELECT "
    "kind, status, COUNT(*) AS machines, "
    "dec_round(dec_div(dec_sum(CAST(julianday(:as_of) - julianday(installed_date) AS "
    "INTEGER)), dec_mul(COUNT(julianday(installed_date)), '365.25')), 1) "
    "AS avg_age_years, MIN(installed_date) AS oldest_installed "
    "FROM machines GROUP BY kind, status ORDER BY machines DESC, kind",
    "maintenance-kind-downtime-share | Maintenance downtime and cost by job kind | SELECT "
    "kind, COUNT(*) AS jobs, SUM(downtime_minutes) AS downtime_minutes, "
    "SUM(cost_cents) AS cost_cents, "
    "SUM(CASE WHEN completed_date IS NULL OR completed_date = '' THEN 1 ELSE 0 END) "
    "AS open_jobs FROM maintenance_jobs GROUP BY kind ORDER BY downtime_minutes DESC",
    "meter-consumption-cost-by-kind | Metered consumption and cost by utility kind | SELECT "
    "um.kind, um.unit, COUNT(*) AS readings, "
    "dec_round(dec_sum(mr.consumption), 1) AS consumption, "
    "SUM(mr.cost_cents) AS cost_cents FROM meter_readings mr "
    "JOIN utility_meters um ON um.id = mr.meter_id WHERE mr.status = 'recorded' "
    "GROUP BY um.kind, um.unit ORDER BY cost_cents DESC",
    "grade-rule-measurement-coverage | Grade rule measurements and sizes by style | SELECT "
    "s.code AS style, COUNT(*) AS rules, COUNT(DISTINCT gr.measurement) AS measurements, "
    "COUNT(DISTINCT gr.size) AS sizes, "
    "SUM(CASE WHEN gr.tolerance IS NULL THEN 1 ELSE 0 END) AS missing_tolerance "
    "FROM grade_rules gr JOIN styles s ON s.id = gr.style_id "
    "GROUP BY s.code ORDER BY rules DESC, s.code",
    "remnant-metres-by-colour-status | Remnant metres by colour and status | SELECT "
    "COALESCE(NULLIF(colour, ''), 'unstated') AS colour, status, COUNT(*) AS remnants, "
    "dec_round(dec_sum(metres), 1) AS metres, "
    "dec_round(dec_max(metres), 1) AS largest_m FROM remnants "
    "GROUP BY colour, status ORDER BY metres COLLATE DEC DESC",
    "finishing-rework-share-by-process | Finishing defects and rework by process | SELECT "
    "process, COUNT(*) AS entries, SUM(quantity) AS quantity, SUM(defects) AS defects, "
    "SUM(CASE WHEN status = 'rework' THEN quantity ELSE 0 END) AS rework_quantity "
    "FROM finishing_entries GROUP BY process ORDER BY defects DESC, process",
    "capa-verification-lag-by-owner | CAPA actions done awaiting verification by owner | SELECT "
    "COALESCE(NULLIF(owner, ''), 'unassigned') AS owner, COUNT(*) AS actions, "
    "SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) AS awaiting_verification, "
    "SUM(CASE WHEN status = 'verified' THEN 1 ELSE 0 END) AS verified, "
    "SUM(CASE WHEN status IN ('open','in_progress','overdue') "
    "AND due_date < :as_of THEN 1 ELSE 0 END) AS overdue_open "
    "FROM capa_actions GROUP BY owner ORDER BY awaiting_verification DESC, owner",
    "cost-actual-per-piece-by-order | Actual cost per ordered piece by order | SELECT "
    "po.code AS po, po.quantity, COUNT(*) AS cost_lines, "
    "SUM(ca.amount_cents) AS actual_cents, "
    "dec_round(dec_div(SUM(ca.amount_cents), po.quantity), 2) AS cents_per_piece, "
    "po.unit_price_cents FROM cost_actuals ca "
    "JOIN purchase_orders po ON po.id = ca.po_id "
    "GROUP BY po.id ORDER BY cents_per_piece COLLATE DEC DESC",
    "bundle-short-rework-by-size | Bundle pieces short and in rework by size | SELECT "
    "size, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
    "SUM(CASE WHEN status = 'short' THEN quantity ELSE 0 END) AS short_pieces, "
    "SUM(CASE WHEN status = 'rework' THEN quantity ELSE 0 END) AS rework_pieces "
    "FROM bundles GROUP BY size ORDER BY pieces DESC, size",
    "production-operator-hour-productivity | Produced pieces per operator-hour by line | SELECT "
    "sl.code AS line, COUNT(*) AS entries, SUM(pe.produced) AS produced, "
    "SUM(pe.defects) AS defects, SUM(pe.operators_present) AS operator_hours, "
    "dec_round(dec_div(SUM(pe.produced), NULLIF(SUM(pe.operators_present), 0)), 2) "
    "AS pieces_per_operator_hour FROM production_entries pe "
    "JOIN sewing_lines sl ON sl.id = pe.line_id "
    "GROUP BY sl.code ORDER BY pieces_per_operator_hour COLLATE DEC DESC",
    "certificate-issuer-coverage | Certificates by issuer with next expiry | SELECT "
    "issuer, COUNT(*) AS certificates, COUNT(DISTINCT kind) AS kinds, "
    "MIN(expiry_date) AS next_expiry, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired "
    "FROM certificates GROUP BY issuer ORDER BY expired DESC, next_expiry",
    "audit-finding-due-horizon | Open audit findings by severity and due horizon | SELECT "
    "severity, COUNT(*) AS open_findings, "
    "SUM(CASE WHEN due_date < :as_of THEN 1 ELSE 0 END) AS overdue, "
    "SUM(CASE WHEN due_date >= :as_of AND due_date <= date(:as_of, '+30 days') "
    "THEN 1 ELSE 0 END) AS due_30d, MIN(due_date) AS earliest_due "
    "FROM audit_findings WHERE status NOT IN ('closed','verified') "
    "GROUP BY severity ORDER BY overdue DESC, severity",
)
