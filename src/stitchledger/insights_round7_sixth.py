"""Round-7 insight reports, sixth family: concentration shares.

Declared SQL rows over the shared runner: top-buyer share,
defect concentration by code, inspection result concentration,
carton size concentration, invoice status concentration, style
order concentration, roll supplier concentration, trim value
concentration, sample decision concentration, certificate kind
concentration, machine kind concentration and meter kind
concentration -- share-of-total groupings the earlier families
do not use.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_SIXTH_REPORTS: tuple[Report, ...] = reports(
    "buyer-value-share | Buyer share of open order value | SELECT "
    "b.code AS buyer, COUNT(po.id) AS orders, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents, "
    "SUM(po.quantity) AS pieces "
    "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
    "WHERE po.status NOT IN ('closed', 'cancelled') "
    "GROUP BY b.code ORDER BY value_cents DESC, buyer",
    "defect-code-concentration | Defects concentrated by defect code | SELECT "
    "defect_code, severity, SUM(count) AS defects, "
    "COUNT(DISTINCT inspection_id) AS inspections "
    "FROM defect_records GROUP BY defect_code, severity "
    "ORDER BY defects DESC, defect_code",
    "inspection-result-share | Inspection results share by kind | SELECT "
    "kind, result, COUNT(*) AS inspections, SUM(defects_found) AS defects, "
    "SUM(sample_size) AS sampled FROM inspections "
    "GROUP BY kind, result ORDER BY kind, inspections DESC",
    "carton-size-concentration | Cartons concentrated by size mix | SELECT "
    "size_mix, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg "
    "FROM cartons GROUP BY size_mix ORDER BY pieces DESC, size_mix",
    "invoice-status-concentration | Invoices concentrated by status | SELECT "
    "status, COUNT(*) AS invoices, SUM(amount_cents) AS billed_cents, "
    "SUM(paid_cents) AS paid_cents FROM invoices "
    "GROUP BY status ORDER BY billed_cents DESC, status",
    "style-order-concentration | Orders concentrated by style | SELECT "
    "s.code AS style, s.category, COUNT(po.id) AS orders, "
    "SUM(po.quantity) AS pieces, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.code, s.category ORDER BY value_cents DESC, style",
    "roll-supplier-concentration | Fabric stock concentrated by supplier | SELECT "
    "supplier, COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m, "
    "SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END) AS available_rolls "
    "FROM fabric_rolls GROUP BY supplier ORDER BY length_m COLLATE DEC DESC, supplier",
    "trim-value-concentration | Trim stock value concentrated by item | SELECT "
    "code, item_code, unit, quantity, unit_cost_cents, "
    "quantity * unit_cost_cents AS stock_value_cents, status "
    "FROM trim_stock WHERE status != 'exhausted' "
    "ORDER BY stock_value_cents DESC, code",
    "sample-decision-share | Sample decisions share by kind | SELECT "
    "kind, status, COUNT(*) AS samples, CAST(AVG(round_no) AS INTEGER) AS avg_round "
    "FROM samples GROUP BY kind, status ORDER BY kind, samples DESC",
    "certificate-kind-concentration | Certificates concentrated by kind | SELECT "
    "kind, COUNT(*) AS certificates, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired, "
    "MIN(expiry_date) AS next_expiry FROM certificates "
    "GROUP BY kind ORDER BY expired DESC, certificates DESC, kind",
    "machine-kind-concentration | Machines concentrated by kind and status | SELECT "
    "kind, status, COUNT(*) AS machines FROM machines "
    "GROUP BY kind, status ORDER BY kind, machines DESC",
    "meter-kind-concentration | Meters and cost concentrated by kind | SELECT "
    "um.kind, COUNT(DISTINCT um.id) AS meters, "
    "dec_round(dec_sum(mr.consumption), 2) AS consumption, "
    "SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind ORDER BY cost_cents DESC, um.kind",
)
