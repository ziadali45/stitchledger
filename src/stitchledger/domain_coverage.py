"""People coverage: certified-skill depth, cross-training, absence risk.

A skill matrix shows who can do what today. Coverage asks what
happens when that person is absent: a skill with one certified
operator is a single point of failure for every order needing it,
and a certificate expiring inside ninety days is depth that is
about to evaporate. Cross-training priority follows the deficit
against a stated target depth, naming actual grade A/B operators
who could train, rather than reporting a gap nobody owns.

Absence risk reads production entries, not rosters: operators
present per recorded hour against the line's staffed strength over
the last thirty days, so chronic short-staffing is measured where
it costs pieces.
"""

from __future__ import annotations

from stitchledger.boards import board_row
from stitchledger.sql_fragments import declared_sql

_SKILLS_SQL = (
    "WITH skills(skill) AS (VALUES ('sewing'), ('overlock'), ('flatlock'),"
    " ('quality'), ('cutting'), ('pressing'))"
)


skill_coverage_board = board_row(
    "skill_coverage_board",
    declared_sql(
        _SKILLS_SQL,
        " SELECT skills.skill,"
        " COUNT(DISTINCT c.operator_code) AS operators,"
        " COUNT(DISTINCT CASE WHEN c.level = 'advanced'"
        "     THEN c.operator_code END) AS advanced,"
        " COALESCE(SUM(CASE WHEN c.expiry_date <= date(?, '+90 days')"
        "     THEN 1 ELSE 0 END), 0) AS expiring_soon"
        " FROM skills LEFT JOIN operator_certifications c"
        "   ON c.skill = skills.skill AND c.status = 'active'"
        "   AND c.expiry_date >= ?"
        " GROUP BY skills.skill ORDER BY operators, skills.skill",
    ),
    "skill; operators; advanced; expiring_soon;"
    " state='single_point' if operators <= 1"
    "   else 'thin' if operators == 2 else 'covered'",
    "'single_point_present' if n_state('single_point')"
    " else 'thin_coverage' if n_state('thin') else 'covered'",
    "expiry_horizon_days=90; skills=len(entries);"
    " single_point_skills=[skill for skill in"
    "   ('sewing', 'overlock', 'flatlock', 'quality', 'cutting', 'pressing')"
    "   if skill in names_where('state', 'single_point', 'skill')];"
    " thin_skills=[skill for skill in"
    "   ('sewing', 'overlock', 'flatlock', 'quality', 'cutting', 'pressing')"
    "   if skill in names_where('state', 'thin', 'skill')];"
    " expiring_soon=total('expiring_soon')",
    doc="Certified depth per skill; one operator is a single point of failure.",
)


cross_training_plan = board_row(
    "cross_training_plan",
    declared_sql(
        _SKILLS_SQL,
        " SELECT skills.skill,"
        " COUNT(DISTINCT c.operator_code) AS certified,"
        " (SELECT group_concat(operator_code, char(31)) FROM ("
        "   SELECT lo.operator_code FROM line_operators lo"
        "   WHERE lo.status = 'active' AND lo.skill_grade IN ('A', 'B')"
        "   AND NOT EXISTS (SELECT 1 FROM operator_certifications oc"
        "     WHERE oc.operator_code = lo.operator_code"
        "     AND oc.skill = skills.skill AND oc.status = 'active'"
        "     AND oc.expiry_date >= ?)"
        "   ORDER BY lo.skill_grade, lo.operator_code)) AS candidates_text"
        " FROM skills LEFT JOIN operator_certifications c"
        "   ON c.skill = skills.skill AND c.status = 'active'"
        "   AND c.expiry_date >= ?"
        " GROUP BY skills.skill",
    ),
    "skill; certified; target=target;"
    " deficit=max(target - certified, 0);"
    " candidates=take(text_list(candidates_text), deficit);"
    " unfillable=deficit - len(candidates)",
    "'roster_cannot_fill' if total('unfillable')"
    " else 'training_needed'"
    "   if sum(1 for entry in entries if entry['deficit']) else 'depth_met'",
    "target_per_skill=target;"
    " skills_below_target=int(sum(1 for entry in entries if entry['deficit']));"
    " total_deficit=total('deficit'); unfillable=total('unfillable')",
    keep="deficit > 0",
    sort_by="(-deficit, skill)",
    board_params="target_per_skill:int=3:1..50",
    derive="target=target_per_skill",
    doc="""Deficit per skill against target depth, with named trainee candidates.

    Candidates are active grade A/B line operators not already
    certified in the skill, best grade first; a plan that names
    nobody is a wish, so each deficit carries its people or states
    that the roster cannot fill it.
    """,
)


absence_risk_board = board_row(
    "absence_risk_board",
    "SELECT l.code AS line, l.operators AS staffed, l.status,"
    " COUNT(pe.id) AS entry_hours,"
    " COALESCE(SUM(pe.operators_present), 0) AS present_hours,"
    " COALESCE(SUM(pe.produced), 0) AS produced,"
    " (SELECT COUNT(*) FROM line_operators lo"
    "   WHERE lo.line_id = l.id AND lo.status = 'absent')"
    "   AS absent_operators"
    " FROM sewing_lines l"
    " LEFT JOIN production_entries pe ON pe.line_id = l.id"
    "   AND pe.entry_date > date(?, ?) AND pe.entry_date <= ?"
    " WHERE l.status = 'active' GROUP BY l.id ORDER BY l.code",
    "line; staffed_operators=staffed; entry_hours; present_hours;"
    " expected_hours=staffed * entry_hours;"
    " _rate=q(present_hours * 100 / expected_hours)"
    "   if expected_hours else dec('100.00');"
    " attendance_rate_pct=str(_rate); absent_operators; produced;"
    " state='no_entries' if not entry_hours"
    "   else 'high_absence' if _rate < 85"
    "   else 'watch' if _rate < 95 else 'staffed'",
    "'absence_risk_present' if n_state('high_absence')"
    " else 'watch' if n_state('watch')"
    " else 'staffed' if entries else 'no_active_lines'",
    "window_days=window; since=since; lines=len(entries);"
    " at_risk_lines=sorted(names_where('state', 'high_absence', 'line'))",
    params=("as_of", "window_modifier", "as_of"),
    sort_by="(dec(attendance_rate_pct), line)",
    board_params="window_days:int=30:7..180",
    derive="window=window_days; window_modifier=day_modifier(window, '-');"
    " since=date_shift(as_of, -window)",
    doc="Attendance rate per line from recorded operator-hours, worst first.",
)
