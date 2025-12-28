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

from datetime import date, timedelta

from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int

SKILLS = ("sewing", "overlock", "flatlock", "quality", "cutting", "pressing")
EXPIRY_HORIZON_DAYS = 90


def _certified(session: Session, as_of: date) -> dict[str, dict[str, object]]:
    """Active, unexpired certification depth per declared skill."""
    horizon = (as_of + timedelta(days=EXPIRY_HORIZON_DAYS)).isoformat()
    _certified_rows = session.fetchall(
        "SELECT skill, COUNT(DISTINCT operator_code) AS operators,"
        " COUNT(DISTINCT CASE WHEN level = 'advanced' THEN operator_code END) AS advanced,"
        " SUM(CASE WHEN expiry_date <= ? THEN 1 ELSE 0 END) AS expiring_soon"
        " FROM operator_certifications"
        " WHERE status = 'active' AND expiry_date >= ? GROUP BY skill",
        (horizon, as_of.isoformat()),
    )
    depth: dict[str, dict[str, object]] = {
        skill: {"skill": skill, "operators": 0, "advanced": 0, "expiring_soon": 0}
        for skill in SKILLS
    }
    for row in _certified_rows:
        depth[str(row["skill"])] = {
            "skill": row["skill"],
            "operators": row_int(row, "operators"),
            "advanced": row_int(row, "advanced"),
            "expiring_soon": row_int(row, "expiring_soon"),
        }
    return depth


@board(
    "WITH skills(skill) AS (VALUES ('sewing'), ('overlock'), ('flatlock'),"
    " ('quality'), ('cutting'), ('pressing'))"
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
    params=("as_of", "as_of"),
)
def skill_coverage_board(session: Session, *, as_of: date) -> None:
    """Certified depth per skill; one operator is a single point of failure."""


def cross_training_plan(session: Session, *, as_of: date, target_per_skill: int = 3) -> BoardResult:
    """Deficit per skill against target depth, with named trainee candidates.

    Candidates are active grade A/B line operators not already
    certified in the skill, best grade first; a plan that names
    nobody is a wish, so each deficit carries its people or states
    that the roster cannot fill it.
    """
    target = v.require_range(target_per_skill, "target_per_skill", 1, 50)
    depth = _certified(session, as_of)
    cross_training_operators = session.fetchall(
        "SELECT operator_code, name, skill_grade FROM line_operators"
        " WHERE status = 'active' AND skill_grade IN ('A', 'B')"
        " ORDER BY skill_grade, operator_code",
        (),
    )
    certified_pairs = {
        (str(row["operator_code"]), str(row["skill"]))
        for row in session.fetchall(
            "SELECT operator_code, skill FROM operator_certifications"
            " WHERE status = 'active' AND expiry_date >= ?",
            (as_of.isoformat(),),
        )
    }
    cross_training_rows: list[Payload] = []
    total_deficit = 0
    unfillable = 0
    for skill in SKILLS:
        current = int(str(depth[skill]["operators"]))
        deficit = max(target - current, 0)
        if not deficit:
            continue
        candidates = [
            str(operator["operator_code"])
            for operator in cross_training_operators
            if (str(operator["operator_code"]), skill) not in certified_pairs
        ][:deficit]
        total_deficit += deficit
        unfillable += deficit - len(candidates)
        cross_training_rows.append(
            {
                "skill": skill,
                "certified": current,
                "target": target,
                "deficit": deficit,
                "candidates": candidates,
                "unfillable": deficit - len(candidates),
            }
        )
    cross_training_rows.sort(key=lambda item: (-int(str(item["deficit"])), str(item["skill"])))
    if unfillable:
        cross_training_verdict = "roster_cannot_fill"
    elif cross_training_rows:
        cross_training_verdict = "training_needed"
    else:
        cross_training_verdict = "depth_met"
    return board_payload(
        as_of,
        cross_training_rows,
        cross_training_verdict,
        target_per_skill=target,
        skills_below_target=len(cross_training_rows),
        total_deficit=total_deficit,
        unfillable=unfillable,
    )


@board(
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
)
def absence_risk_board(
    session: Session, *, as_of: date, window_days: int = 30
) -> dict[str, object]:
    """Attendance rate per line from recorded operator-hours, worst first."""
    window = v.require_range(window_days, "window_days", 7, 180)
    return {
        "window": window,
        "window_modifier": f"-{window} days",
        "since": (as_of - timedelta(days=window)).isoformat(),
    }
