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
        "crew-cert-skill-level-mix | Active certifications by skill and level | SELECT "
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
    )
)
