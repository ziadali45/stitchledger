"""Round-7 insight reports: due months, rates and spreads.

Declared SQL rows over the shared runner. These answer the timing
and rate questions earlier families group differently: outstanding
by due month, inspection defect rate by kind, repeat rework per
bundle, carton density, shipment mix by status, bundle age by
stage, cut-plan share of its order, operator grade mix, category
sold value, GSM spread, zero-stock trims and sample overdue days.
Money stays integer cents; decimal aggregates use dec_* functions.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_REPORTS: tuple[Report, ...] = reports(
    "invoice-due-month-outstanding | Outstanding invoice value by due month | SELECT "
    "substr(due_date, 1, 7) AS due_month, COUNT(*) AS invoices, "
    "SUM(amount_cents) AS billed_cents, SUM(paid_cents) AS paid_cents, "
    "SUM(amount_cents - paid_cents) AS outstanding_cents "
    "FROM invoices WHERE status != 'void' AND paid_cents < amount_cents "
    "GROUP BY due_month ORDER BY due_month",
    "inspection-defect-rate-by-kind | Defects per sampled piece by inspection kind | SELECT "
    "kind, COUNT(*) AS inspections, SUM(sample_size) AS sampled, "
    "SUM(defects_found) AS defects, "
    "SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected "
    "FROM inspections GROUP BY kind ORDER BY defects DESC, kind",
    "rework-repeat-bundles-by-defect | Bundles reworked more than once by defect | SELECT "
    "defect_code, COUNT(*) AS rework_orders, COUNT(DISTINCT bundle_id) AS bundles, "
    "SUM(quantity) AS pieces FROM rework_orders "
    "GROUP BY defect_code HAVING COUNT(*) > COUNT(DISTINCT bundle_id) "
    "ORDER BY rework_orders DESC, defect_code",
    "carton-density-by-colour | Carton pieces and gross weight by colour | SELECT "
    "colour, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_sum(gross_weight_kg), 2) AS gross_kg "
    "FROM cartons GROUP BY colour ORDER BY pieces DESC, colour",
    "shipment-quantity-by-method-status | Shipment quantity by method and status | SELECT "
    "method, status, COUNT(*) AS shipments, SUM(quantity) AS pieces "
    "FROM shipments GROUP BY method, status ORDER BY pieces DESC, method",
    "bundle-open-age-by-stage | Open bundle age in days by stage | SELECT "
    "stage, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
    "ROUND(AVG(julianday(:as_of) - julianday(date(created_at))), 1) AS avg_age_days, "
    "MAX(CAST(julianday(:as_of) - julianday(date(created_at)) AS INTEGER)) AS oldest_days "
    "FROM bundles WHERE status = 'open' GROUP BY stage ORDER BY oldest_days DESC, stage",
    "cut-plan-planned-share-of-order | Planned cut quantity against order quantity | SELECT "
    "po.code AS po, COUNT(cp.id) AS cut_plans, SUM(cp.planned_qty) AS planned_qty, "
    "po.quantity AS order_qty FROM cut_plans cp "
    "JOIN purchase_orders po ON po.id = cp.po_id "
    "GROUP BY po.code, po.quantity ORDER BY planned_qty DESC, po",
    "operator-grade-mix-by-line | Active operators by line and skill grade | SELECT "
    "sl.code AS line, lo.skill_grade, COUNT(*) AS operators, "
    "CAST(AVG(lo.efficiency_bp) AS INTEGER) AS avg_efficiency_bp "
    "FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id "
    "WHERE lo.status = 'active' GROUP BY sl.code, lo.skill_grade "
    "ORDER BY line, lo.skill_grade",
    "style-category-sold-value | Order value and pieces by style category | SELECT "
    "s.category, COUNT(DISTINCT s.id) AS styles, COUNT(po.id) AS orders, "
    "SUM(po.quantity) AS pieces, SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.category ORDER BY value_cents DESC, s.category",
    "fabric-roll-gsm-spread-by-fabric | GSM range across rolls by fabric | SELECT "
    "fabric_code, COUNT(*) AS rolls, MIN(gsm) AS min_gsm, MAX(gsm) AS max_gsm, "
    "MAX(gsm) - MIN(gsm) AS gsm_spread, dec_round(dec_sum(length_m), 1) AS length_m "
    "FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted') "
    "GROUP BY fabric_code ORDER BY gsm_spread DESC, fabric_code",
    "trim-zero-stock-items | Trim items at zero quantity by unit | SELECT "
    "unit, COUNT(*) AS items, SUM(unit_cost_cents) AS unit_cost_cents "
    "FROM trim_stock WHERE quantity = 0 AND status != 'exhausted' "
    "GROUP BY unit ORDER BY items DESC, unit",
    "sample-overdue-days-by-kind | Undecided samples past due by kind | SELECT "
    "kind, COUNT(*) AS samples, "
    "SUM(CASE WHEN due_date < :as_of THEN 1 ELSE 0 END) AS overdue, "
    "MAX(CAST(julianday(:as_of) - julianday(due_date) AS INTEGER)) AS worst_overdue_days "
    "FROM samples WHERE decision_date = '' "
    "GROUP BY kind ORDER BY overdue DESC, kind",
)
