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
from stitchledger.boards import declared_rows
from stitchledger.domain_incentives import validate_period
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult
from stitchledger.store import Session, row_int

TRAINING_GAIN_BP_PER_SESSION = 500


def attendance_impact(session: Session, line_id: int, *, attendance_period: str) -> BoardResult:
    """Absenteeism and estimated lost pieces for a line in one month.

    Lost pieces apply the demonstrated pieces-per-operator-hour to the
    missing operator-hours, so the estimate uses the line's own rate.
    """
    attendance_period = validate_period(attendance_period)
    attendance_line = fetch_record(session, "sewing-line", line_id)
    roster = row_int(attendance_line, "operators")
    row = session.fetch_aggregate(
        "SELECT COUNT(*) AS entry_hours, COALESCE(SUM(produced), 0) AS produced,"
        " COALESCE(SUM(defects), 0) AS defects,"
        " COALESCE(SUM(operators_present), 0) AS present_hours"
        " FROM production_entries WHERE line_id = ? AND substr(entry_date, 1, 7) = ?",
        (line_id, attendance_period),
    )
    entry_hours = row_int(row, "entry_hours")
    present_hours = row_int(row, "present_hours")
    produced = row_int(row, "produced")
    expected_hours = roster * entry_hours
    missing_hours = max(expected_hours - present_hours, 0)
    attendance_impact_rate = Decimal(produced) / present_hours if present_hours else Decimal(0)
    lost = int((attendance_impact_rate * missing_hours).quantize(Decimal("1")))
    absenteeism = v.percent_text(missing_hours, expected_hours) if expected_hours else "0.00"
    return ( "high_absence" if expected_hours and missing_hours * 10 > expected_hours else "normal"
    ), { "line_code": attendance_line["code"],
        "period": attendance_period,
        "roster_operators": roster,
        "entry_hours": entry_hours,
        "present_operator_hours": present_hours,
        "missing_operator_hours": missing_hours,
        "absenteeism_pct": absenteeism,
        "produced": produced,
        "pieces_per_operator_hour": v.quantize(attendance_impact_rate, "0.01"),
        "estimated_lost_pieces": lost,
    }


def skill_matrix(session: Session) -> BoardResult:
    """Active operators by line and skill grade with single-cover risk."""
    return declared_rows(session,
        "SELECT l.code AS line_code, o.skill_grade, COUNT(*) AS operators,"
        " dec_round(dec_avg(o.efficiency_bp), 0) AS avg_efficiency_bp"
        " FROM line_operators o JOIN sewing_lines l ON l.id = o.line_id"
        " WHERE o.status = 'active' AND l.status = 'active'"
        " GROUP BY l.code, o.skill_grade ORDER BY l.code, o.skill_grade",
        (),
        "line_code;skill_grade;operators;"
        "avg_efficiency_bp=int(avg_efficiency_bp or 0);single_cover=operators == 1",
        "'single_cover_risk' if n_where('single_cover', True) else 'covered'",
        "single_cover=[{'line_code': e['line_code'], 'skill_grade': e['skill_grade']}"
        " for e in entries if e['single_cover']]",
    )

def training_plan(session: Session, *, target_efficiency_bp: int) -> BoardResult:
    """Operators below a target efficiency with sessions to close the gap."""
    target = v.bp_range(target_efficiency_bp, "target_efficiency_bp")
    return declared_rows(session,
        "SELECT l.code AS line_code, o.operator_code, o.name, o.skill_grade,"
        " o.efficiency_bp FROM line_operators o"
        " JOIN sewing_lines l ON l.id = o.line_id"
        " WHERE o.status = 'active' AND o.efficiency_bp < ?"
        " ORDER BY o.efficiency_bp, l.code, o.operator_code",
        (target,),
        "line_code;operator_code;name;skill_grade;efficiency_bp;"
        "_gap=target - efficiency_bp;gap_bp=_gap;"
        "sessions_needed=-(-_gap // gain)",
        "'training_needed' if entries else 'at_target'",
        "target_efficiency_bp=target;gain_bp_per_session=gain;"
        "operators_below_target=len(entries);total_sessions=total('sessions_needed')",
        extra={"target": target, "gain": TRAINING_GAIN_BP_PER_SESSION},
    )
