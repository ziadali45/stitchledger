"""Round-7 insight reports, second family: bands, gaps and rates.

Declared SQL rows over the shared runner: production by hour band,
defects by inspector, maintenance intervals, meter reading gaps,
wash liquor by recipe, label serial spans, remnant stock by
fabric, reservation age, certificate matrix, finding age, CAPA
closure rate and fit-comment backlog by sample round.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_MORE_REPORTS: tuple[Report, ...] = reports(
    "production-hour-band-output | Produced and defects by shift hour band | SELECT "
    "CASE WHEN hour < 10 THEN 'early' WHEN hour < 14 THEN 'midday' "
    "WHEN hour < 18 THEN 'afternoon' ELSE 'evening' END AS hour_band, "
    "COUNT(*) AS entries, SUM(produced) AS produced, SUM(defects) AS defects "
    "FROM production_entries GROUP BY hour_band ORDER BY produced DESC",
    "defect-count-by-inspector | Recorded defects by inspector and severity | SELECT "
    "i.inspector, d.severity, COUNT(DISTINCT i.id) AS inspections, "
    "SUM(d.count) AS defects FROM defect_records d "
    "JOIN inspections i ON i.id = d.inspection_id "
    "GROUP BY i.inspector, d.severity ORDER BY defects DESC, i.inspector",
    "maintenance-interval-by-kind | Maintenance jobs and downtime by kind | SELECT "
    "kind, COUNT(*) AS jobs, "
    "SUM(CASE WHEN completed_date != '' THEN 1 ELSE 0 END) AS completed, "
    "SUM(downtime_minutes) AS downtime_minutes, SUM(cost_cents) AS cost_cents "
    "FROM maintenance_jobs GROUP BY kind ORDER BY downtime_minutes DESC, kind",
    "meter-reading-span-by-meter | Meter readings span and consumption by meter | SELECT "
    "um.code AS meter, um.kind, COUNT(mr.id) AS readings, "
    "MIN(mr.reading_date) AS first_reading, MAX(mr.reading_date) AS last_reading, "
    "dec_round(dec_sum(mr.consumption), 2) AS consumption, SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.code, um.kind ORDER BY cost_cents DESC, meter",
    "wash-batch-weight-by-recipe | Wash batches and garment weight by recipe | SELECT "
    "wr.code AS recipe, COUNT(wb.id) AS batches, SUM(wb.quantity) AS pieces, "
    "dec_round(dec_sum(wb.garment_weight_kg), 1) AS garment_kg, "
    "CAST(AVG(wb.shrinkage_bp) AS INTEGER) AS avg_shrinkage_bp "
    "FROM wash_recipes wr LEFT JOIN wash_batches wb ON wb.recipe_id = wr.id "
    "GROUP BY wr.code ORDER BY batches DESC, recipe",
    "label-serial-span-by-kind-status | Label batches and serial span by kind and status | SELECT "
    "kind, status, COUNT(*) AS batches, SUM(label_count) AS labels, "
    "MIN(start_serial) AS first_serial, MAX(start_serial + label_count - 1) AS last_serial "
    "FROM label_batches GROUP BY kind, status ORDER BY labels DESC, kind",
    "remnant-stock-by-fabric-status | Remnant metres by fabric and status | SELECT "
    "fr.fabric_code, r.status, COUNT(*) AS remnants, "
    "dec_round(dec_sum(r.metres), 1) AS metres "
    "FROM remnants r JOIN fabric_rolls fr ON fr.id = r.roll_id "
    "GROUP BY fr.fabric_code, r.status ORDER BY metres COLLATE DEC DESC, fr.fabric_code",
    "reservation-held-age-by-order | Held reservation age and metres by order | SELECT "
    "po.code AS po, COUNT(*) AS reservations, dec_round(dec_sum(r.metres), 1) AS held_m, "
    "MAX(CAST(julianday(:as_of) - julianday(date(r.created_at)) AS INTEGER)) AS oldest_days "
    "FROM reservations r JOIN purchase_orders po ON po.id = r.po_id "
    "WHERE r.status = 'held' GROUP BY po.code ORDER BY oldest_days DESC, po",
    "certificate-matrix-by-kind-issuer | Certificates by kind and issuer | SELECT "
    "kind, issuer, COUNT(*) AS certificates, MIN(expiry_date) AS next_expiry, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired "
    "FROM certificates GROUP BY kind, issuer ORDER BY expired DESC, kind, issuer",
    "audit-finding-age-by-buyer-severity | Open findings age by buyer and severity | SELECT "
    "COALESCE(b.code, 'unassigned') AS buyer, f.severity, COUNT(*) AS findings, "
    "MAX(CAST(julianday(:as_of) - julianday(f.due_date) AS INTEGER)) AS worst_overdue_days "
    "FROM audit_findings f LEFT JOIN buyers b ON b.id = f.buyer_id "
    "WHERE f.status = 'open' GROUP BY buyer, f.severity "
    "ORDER BY worst_overdue_days DESC, buyer",
    "capa-closure-rate-by-owner | CAPA actions closed share by owner | SELECT "
    "owner, COUNT(*) AS actions, "
    "SUM(CASE WHEN status IN ('done', 'verified') THEN 1 ELSE 0 END) AS closed, "
    "SUM(CASE WHEN status NOT IN ('done', 'verified') AND due_date < :as_of "
    "THEN 1 ELSE 0 END) AS overdue "
    "FROM capa_actions GROUP BY owner ORDER BY overdue DESC, owner",
    "fit-comment-backlog-by-round | Open fit comments by sample round and area | SELECT "
    "s.round_no, fc.area, COUNT(*) AS comments, "
    "SUM(CASE WHEN fc.status = 'open' THEN 1 ELSE 0 END) AS open_comments "
    "FROM fit_comments fc JOIN samples s ON s.id = fc.sample_id "
    "WHERE fc.status != 'verified' GROUP BY s.round_no, fc.area "
    "ORDER BY comments DESC, s.round_no",
)
