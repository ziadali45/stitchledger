"""Workplace insight reports: crew depth, safety load, resource use.

The people, safety and sustainability questions over recorded
operators, certifications, findings, machines and meters: where
grade depth is thin, which expiries bunch, whose corrective
actions age, and which meters carry the resource bill. Percents
divide in exact Decimal through the shared fragments.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports
from stitchledger.sql_fragments import declared_sql

WORKPLACE_REPORTS: tuple[Report, ...] = ( reports(
        "crew-line-grade-depth | Operator grade depth and mean efficiency by line | SELECT "
        "sl.code AS line, COUNT(lo.id) AS operators, "
        "SUM(CASE WHEN lo.skill_grade = 'A' THEN 1 ELSE 0 END) AS grade_a, "
        "SUM(CASE WHEN lo.skill_grade = 'B' THEN 1 ELSE 0 END) AS grade_b, "
        "SUM(CASE WHEN lo.skill_grade IN ('C','D') THEN 1 ELSE 0 END) AS grade_c_plus, "
        "SUM(CASE WHEN lo.status = 'absent' THEN 1 ELSE 0 END) AS absent, "
        "dec_round(dec_div(SUM(lo.efficiency_bp), COUNT(lo.id)), 0) "
        "AS mean_efficiency_bp FROM sewing_lines sl "
        "LEFT JOIN line_operators lo ON lo.line_id = sl.id "
        "GROUP BY sl.id ORDER BY sl.code",
        "crew-cert-expiry-wave | Active operator certifications expiring by month | SELECT "
        "substr(expiry_date, 1, 7) AS expiry_month, COUNT(*) AS certifications, "
        "COUNT(DISTINCT operator_code) AS operators FROM operator_certifications "
        "WHERE status = 'active' AND expiry_date >= :as_of "
        "GROUP BY expiry_month ORDER BY expiry_month",
        declared_sql(
            "crew-cert-skill-level-mix | Active certifications by skill and level | SELECT "
        "skill, level, COUNT(*) AS certifications, ",
        rt.pct( "COUNT(*)",
            "(SELECT COUNT(*) FROM operator_certifications WHERE status = 'active')",
            "share_pct",
        )
        , "FROM operator_certifications WHERE status = 'active' "
        "GROUP BY skill, level ORDER BY certifications DESC, skill, level"),
        "crew-line-roster-gap | Planned line operators against active roster | SELECT "
        "sl.code AS line, sl.operators AS planned_operators, "
        "SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END) AS active_roster, "
        "sl.operators - SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END) AS gap, "
        + rt.pct( "SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END)",
            "sl.operators",
            "fill_pct",
        )
        + "FROM sewing_lines sl LEFT JOIN line_operators lo ON lo.line_id = sl.id "
        "GROUP BY sl.id ORDER BY gap DESC, sl.code",
        "crew-production-presence | Produced pieces per operator present by line | SELECT "
        "sl.code AS line, COUNT(pe.id) AS entries, SUM(pe.produced) AS produced, "
        "SUM(pe.defects) AS defects, SUM(pe.operators_present) AS present_total, "
        "dec_round(dec_div(SUM(pe.produced), SUM(pe.operators_present)), 2) "
        "AS pieces_per_present FROM production_entries pe "
        "JOIN sewing_lines sl ON sl.id = pe.line_id "
        "GROUP BY sl.id ORDER BY produced DESC, sl.code",
        "crew-cert-level-horizon | Active certifications by level and expiry horizon | SELECT "
        "level, COUNT(*) AS active, "
        "SUM(CASE WHEN expiry_date >= :as_of "
        "AND julianday(expiry_date) - julianday(:as_of) <= 90 THEN 1 ELSE 0 END) "
        "AS expiring_90d, "
        "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS lapsed "
        "FROM operator_certifications WHERE status = 'active' "
        "GROUP BY level ORDER BY level",
        "safe-finding-category-age | Audit findings, open and overdue by category | SELECT "
        "category, COUNT(*) AS findings, "
        "SUM(CASE WHEN status IN ('open','corrective_action') THEN 1 ELSE 0 END) "
        "AS open_findings, "
        "SUM(CASE WHEN status IN ('open','corrective_action') "
        "AND due_date < :as_of THEN 1 ELSE 0 END) AS overdue, "
        "SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) AS critical "
        "FROM audit_findings GROUP BY category ORDER BY overdue DESC, category",
        "safe-capa-owner-load | Corrective action load and overdue count by owner | SELECT "
        "CASE WHEN owner = '' THEN 'unassigned' ELSE owner END AS owner, "
        "SUM(CASE WHEN status IN ('open','in_progress','overdue') THEN 1 ELSE 0 END) "
        "AS open_actions, "
        "SUM(CASE WHEN status IN ('open','in_progress','overdue') "
        "AND due_date < :as_of THEN 1 ELSE 0 END) AS past_due, "
        "SUM(CASE WHEN status IN ('done','verified') THEN 1 ELSE 0 END) AS completed "
        "FROM capa_actions GROUP BY owner ORDER BY past_due DESC, owner",
        "safe-certificate-kind-horizon | Certificates by kind and expiry horizon | SELECT "
        "kind, COUNT(*) AS certificates, "
        "SUM(CASE WHEN status IN ('valid','expiring') AND expiry_date >= :as_of "
        "AND julianday(expiry_date) - julianday(:as_of) <= 90 THEN 1 ELSE 0 END) "
        "AS expiring_90d, "
        "SUM(CASE WHEN status IN ('valid','expiring') "
        "AND expiry_date < :as_of THEN 1 ELSE 0 END) AS lapsed_still_valid "
        "FROM certificates GROUP BY kind ORDER BY kind",
        "safe-chemical-unit-limits | Active chemical restrictions by unit | SELECT "
        "unit, COUNT(*) AS restrictions, COUNT(DISTINCT substance) AS substances, "
        "COUNT(DISTINCT applies_to) AS scopes FROM chemical_restrictions "
        "WHERE status = 'active' GROUP BY unit ORDER BY restrictions DESC, unit",
        "safe-machine-maintenance-load | Maintenance load and downtime by machine kind | "
        "SELECT m.kind, COUNT(DISTINCT m.id) AS machines, COUNT(mj.id) AS jobs, "
        "SUM(CASE WHEN mj.status IN ('scheduled','in_progress') THEN 1 ELSE 0 END) "
        "AS open_jobs, "
        "SUM(CASE WHEN mj.status IN ('scheduled','in_progress') "
        "AND mj.scheduled_date < :as_of THEN 1 ELSE 0 END) AS overdue_jobs, "
        "COALESCE(SUM(mj.downtime_minutes), 0) AS downtime_minutes "
        "FROM machines m LEFT JOIN maintenance_jobs mj ON mj.machine_id = m.id "
        "GROUP BY m.kind ORDER BY overdue_jobs DESC, m.kind",
        "safe-finding-severity-closure | Finding closure share by severity | SELECT "
        "severity, COUNT(*) AS findings, "
        "SUM(CASE WHEN status IN ('verified','closed') THEN 1 ELSE 0 END) AS closed, "
        "SUM(CASE WHEN status IN ('open','corrective_action') THEN 1 ELSE 0 END) "
        "AS open_findings, "
        + rt.pct( "SUM(CASE WHEN status IN ('verified','closed') THEN 1 ELSE 0 END)",
            "COUNT(*)",
            "closure_pct",
        )
        + "FROM audit_findings GROUP BY severity ORDER BY severity",
        "reso-meter-kind-intensity | Meter readings, consumption and cost by kind | SELECT "
        "um.kind, COUNT(DISTINCT um.id) AS meters, COUNT(mr.id) AS readings, "
        "dec_round(dec_sum(mr.consumption), 2) AS consumption, "
        "COALESCE(SUM(mr.cost_cents), 0) AS cost_cents "
        "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
        "GROUP BY um.kind ORDER BY cost_cents DESC, um.kind",
        "reso-meter-month-cost | Meter consumption and cost by month and kind | SELECT "
        "substr(mr.reading_date, 1, 7) AS month, um.kind, COUNT(mr.id) AS readings, "
        "dec_round(dec_sum(mr.consumption), 2) AS consumption, "
        "SUM(mr.cost_cents) AS cost_cents FROM meter_readings mr "
        "JOIN utility_meters um ON um.id = mr.meter_id "
        "GROUP BY month, um.kind ORDER BY month, um.kind",
        "reso-wash-process-load | Wash batches, weight and shrinkage by process | SELECT "
        "wr.process, COUNT(wb.id) AS batches, SUM(wb.quantity) AS quantity, "
        "dec_round(dec_sum(wb.garment_weight_kg), 1) AS garment_kg, "
        "dec_round(dec_div(SUM(wb.shrinkage_bp), COUNT(wb.id)), 0) "
        "AS mean_shrinkage_bp FROM wash_batches wb "
        "JOIN wash_recipes wr ON wr.id = wb.recipe_id "
        "GROUP BY wr.process ORDER BY batches DESC, wr.process",
        "reso-maintenance-kind-cost | Completed maintenance downtime and cost by kind | "
        "SELECT m.kind, SUM(CASE WHEN mj.status = 'done' THEN 1 ELSE 0 END) AS done_jobs, "
        "COALESCE(SUM(CASE WHEN mj.status = 'done' THEN mj.downtime_minutes END), 0) "
        "AS downtime_minutes, "
        "COALESCE(SUM(CASE WHEN mj.status = 'done' THEN mj.cost_cents END), 0) "
        "AS cost_cents FROM machines m "
        "LEFT JOIN maintenance_jobs mj ON mj.machine_id = m.id "
        "GROUP BY m.kind ORDER BY cost_cents DESC, m.kind",
        "reso-utility-rate-spread | Utility meter count and rate spread by kind | SELECT "
        "kind, COUNT(*) AS meters, MIN(rate_cents_per_unit) AS min_rate_cents, "
        "MAX(rate_cents_per_unit) AS max_rate_cents, "
        "SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active_meters "
        "FROM utility_meters GROUP BY kind ORDER BY kind",
        "reso-meter-reading-gap | Days since each meter was last read | SELECT "
        "um.code AS meter, um.kind, COUNT(mr.id) AS readings, "
        "MAX(mr.reading_date) AS last_reading, "
        "CAST(julianday(:as_of) - julianday(MAX(mr.reading_date)) AS INTEGER) "
        "AS days_since_reading, dec_round(dec_sum(mr.consumption), 2) AS consumption "
        "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
        "GROUP BY um.id ORDER BY days_since_reading DESC, um.code",
    )
)
