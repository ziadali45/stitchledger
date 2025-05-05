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
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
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


def skill_coverage_board(session: Session, *, as_of: date) -> BoardResult:
    """Certified depth per skill; one operator is a single point of failure."""
    depth = _certified(session, as_of)
    skill_coverage_rows: list[Payload] = []
    single_points: list[str] = []
    thin: list[str] = []
    for skill in SKILLS:
        skill_coverage_entry = depth[skill]
        skill_coverage_operators = int(str(skill_coverage_entry["operators"]))
        if skill_coverage_operators <= 1:
            skill_coverage_state = "single_point"
            single_points.append(skill)
        elif skill_coverage_operators == 2:
            skill_coverage_state = "thin"
            thin.append(skill)
        else:
            skill_coverage_state = "covered"
        skill_coverage_rows.append({**skill_coverage_entry, "state": skill_coverage_state})
    skill_coverage_rows.sort(key=lambda item: (int(str(item["operators"])), str(item["skill"])))
    if single_points:
        skill_coverage_verdict = "single_point_present"
    elif thin:
        skill_coverage_verdict = "thin_coverage"
    else:
        skill_coverage_verdict = "covered"
    return (
        as_of,
        skill_coverage_rows,
        skill_coverage_verdict,
        {
            "expiry_horizon_days": EXPIRY_HORIZON_DAYS,
            "skills": len(skill_coverage_rows),
            "single_point_skills": single_points,
            "thin_skills": thin,
            "expiring_soon": sum(int(str(row["expiring_soon"])) for row in skill_coverage_rows),
        },
    )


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
    return (
        as_of,
        cross_training_rows,
        cross_training_verdict,
        {
            "target_per_skill": target,
            "skills_below_target": len(cross_training_rows),
            "total_deficit": total_deficit,
            "unfillable": unfillable,
        },
    )


def absence_risk_board(session: Session, *, as_of: date, window_days: int = 30) -> BoardResult:
    """Attendance rate per line from recorded operator-hours, worst first."""
    window = v.require_range(window_days, "window_days", 7, 180)
    since = (as_of - timedelta(days=window)).isoformat()
    absence_risk_rows = session.fetchall(
        "SELECT l.code AS line, l.operators AS staffed, l.status,"
        " COUNT(pe.id) AS entry_hours,"
        " COALESCE(SUM(pe.operators_present), 0) AS present_hours,"
        " COALESCE(SUM(pe.produced), 0) AS produced,"
        " (SELECT COUNT(*) FROM line_operators lo"
        "   WHERE lo.line_id = l.id AND lo.status = 'absent') AS absent_operators"
        " FROM sewing_lines l"
        " LEFT JOIN production_entries pe ON pe.line_id = l.id"
        "   AND pe.entry_date > ? AND pe.entry_date <= ?"
        " WHERE l.status = 'active' GROUP BY l.id ORDER BY l.code",
        (since, as_of.isoformat()),
    )
    absence_risk_entries: list[Payload] = []
    at_risk: list[str] = []
    for row in absence_risk_rows:
        staffed = row_int(row, "staffed")
        entry_hours = row_int(row, "entry_hours")
        present = row_int(row, "present_hours")
        expected = staffed * entry_hours
        absence_risk_rate = (
            v.quantize(Decimal(present) * 100 / expected) if expected else Decimal(100)
        )
        if not entry_hours:
            absence_risk_state = "no_entries"
        elif absence_risk_rate < 85:
            absence_risk_state = "high_absence"
            at_risk.append(str(row["line"]))
        elif absence_risk_rate < 95:
            absence_risk_state = "watch"
        else:
            absence_risk_state = "staffed"
        absence_risk_entries.append(
            {
                "line": row["line"],
                "staffed_operators": staffed,
                "entry_hours": entry_hours,
                "present_hours": present,
                "expected_hours": expected,
                "attendance_rate_pct": str(absence_risk_rate),
                "absent_operators": row_int(row, "absent_operators"),
                "produced": row_int(row, "produced"),
                "state": absence_risk_state,
            }
        )
    absence_risk_entries.sort(
        key=lambda item: (Decimal(str(item["attendance_rate_pct"])), str(item["line"]))
    )
    if at_risk:
        absence_risk_verdict = "absence_risk_present"
    elif any(row["state"] == "watch" for row in absence_risk_entries):
        absence_risk_verdict = "watch"
    elif absence_risk_entries:
        absence_risk_verdict = "staffed"
    else:
        absence_risk_verdict = "no_active_lines"
    return (
        as_of,
        absence_risk_entries,
        absence_risk_verdict,
        {
            "window_days": window,
            "since": since,
            "lines": len(absence_risk_entries),
            "at_risk_lines": at_risk,
        },
    )
