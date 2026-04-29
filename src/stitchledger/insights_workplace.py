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
        "crew-cert-skill-level-mix | Active certifications by skill and level | SELECT "  # noqa: S608
        "skill, level, COUNT(*) AS certifications, "
        + rt.pct(
            "COUNT(*)",
            "(SELECT COUNT(*) FROM operator_certifications WHERE status = 'active')",
            "share_pct",
        )
        + "FROM operator_certifications WHERE status = 'active' "
        "GROUP BY skill, level ORDER BY certifications DESC, skill, level",
        "crew-line-roster-gap | Planned line operators against active roster | SELECT "
        "sl.code AS line, sl.operators AS planned_operators, "
        "SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END) AS active_roster, "
        "sl.operators - SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END) AS gap, "
        + rt.pct(
            "SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END)",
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
        + rt.pct(
            "SUM(CASE WHEN status IN ('verified','closed') THEN 1 ELSE 0 END)",
            "COUNT(*)",
            "closure_pct",
        )
        + "FROM audit_findings GROUP BY severity ORDER BY severity",
    )
)
