"""Attendance impact, skill coverage and training gaps.

A line's roster is not its attendance: production entries record
operators present per hour, so absenteeism and its piece cost can be
measured instead of guessed. Skill coverage shows where one absent
operator stops a grade entirely, and the training plan prices the
efficiency gap to a stated target in sessions, assuming a realistic
gain per session rather than instant mastery.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_incentives import validate_period
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, require_row, row_int

TRAINING_GAIN_BP_PER_SESSION = 500


def attendance_impact(session: Session, line_id: int, *, period: str) -> Payload:
    """Absenteeism and estimated lost pieces for a line in one month.

    Lost pieces apply the demonstrated pieces-per-operator-hour to the
    missing operator-hours, so the estimate uses the line's own rate.
    """
    period = validate_period(period)
    line = get_record(session, entity("sewing-line"), line_id)
    roster = row_int(line, "operators")
    row = session.fetchone(
        "SELECT COUNT(*) AS entry_hours, COALESCE(SUM(produced), 0) AS produced,"
        " COALESCE(SUM(defects), 0) AS defects,"
        " COALESCE(SUM(operators_present), 0) AS present_hours"
        " FROM production_entries WHERE line_id = ? AND substr(entry_date, 1, 7) = ?",
        (line_id, period),
    )
    row = require_row(row, "aggregate")
    entry_hours = row_int(row, "entry_hours")
    present_hours = row_int(row, "present_hours")
    produced = row_int(row, "produced")
    expected_hours = roster * entry_hours
    missing_hours = max(expected_hours - present_hours, 0)
    attendance_impact_rate = Decimal(produced) / present_hours if present_hours else Decimal(0)
    lost = int((attendance_impact_rate * missing_hours).quantize(Decimal("1")))
    absenteeism = v.percent_text(missing_hours, expected_hours) if expected_hours else "0.00"
    return {
        "line_code": line["code"],
        "period": period,
        "roster_operators": roster,
        "entry_hours": entry_hours,
        "present_operator_hours": present_hours,
        "missing_operator_hours": missing_hours,
        "absenteeism_pct": absenteeism,
        "produced": produced,
        "pieces_per_operator_hour": v.quantize(attendance_impact_rate, "0.01"),
        "estimated_lost_pieces": lost,
        "verdict": "high_absence"
        if expected_hours and missing_hours * 10 > expected_hours
        else "normal",
    }


def skill_matrix(session: Session) -> Payload:
    """Active operators by line and skill grade with single-cover risk."""
    skill_matrix_rows = session.fetchall(
        "SELECT l.code AS line_code, o.skill_grade, COUNT(*) AS operators,"
        " ROUND(AVG(o.efficiency_bp)) AS avg_efficiency_bp"
        " FROM line_operators o JOIN sewing_lines l ON l.id = o.line_id"
        " WHERE o.status = 'active' AND l.status = 'active'"
        " GROUP BY l.code, o.skill_grade ORDER BY l.code, o.skill_grade"
    )
    matrix: list[Payload] = []
    single_cover: list[Payload] = []
    for row in skill_matrix_rows:
        skill_matrix_entry = {
            "line_code": row["line_code"],
            "skill_grade": row["skill_grade"],
            "operators": row_int(row, "operators"),
            "avg_efficiency_bp": int(Decimal(str(row["avg_efficiency_bp"] or 0))),
            "single_cover": row_int(row, "operators") == 1,
        }
        matrix.append(skill_matrix_entry)
        if skill_matrix_entry["single_cover"]:
            single_cover.append({"line_code": row["line_code"], "skill_grade": row["skill_grade"]})
    return {
        "rows": matrix,
        "single_cover": single_cover,
        "verdict": "single_cover_risk" if single_cover else "covered",
    }


def training_plan(session: Session, *, target_efficiency_bp: int) -> Payload:
    """Operators below a target efficiency with sessions to close the gap."""
    target = v.bp_range(target_efficiency_bp, "target_efficiency_bp")
    training_rows = session.fetchall(
        "SELECT l.code AS line_code, o.operator_code, o.name, o.skill_grade,"
        " o.efficiency_bp FROM line_operators o"
        " JOIN sewing_lines l ON l.id = o.line_id"
        " WHERE o.status = 'active' AND o.efficiency_bp < ?"
        " ORDER BY o.efficiency_bp, l.code, o.operator_code",
        (target,),
    )
    plan: list[Payload] = []
    for row in training_rows:
        training_plan_gap = target - row_int(row, "efficiency_bp")
        sessions = -(-training_plan_gap // TRAINING_GAIN_BP_PER_SESSION)
        plan.append(
            {
                "line_code": row["line_code"],
                "operator_code": row["operator_code"],
                "name": row["name"],
                "skill_grade": row["skill_grade"],
                "efficiency_bp": row_int(row, "efficiency_bp"),
                "gap_bp": training_plan_gap,
                "sessions_needed": sessions,
            }
        )
    return {
        "target_efficiency_bp": target,
        "gain_bp_per_session": TRAINING_GAIN_BP_PER_SESSION,
        "rows": plan,
        "operators_below_target": len(plan),
        "total_sessions": sum(row_int(row, "sessions_needed") for row in plan),
        "verdict": "training_needed" if plan else "at_target",
    }
