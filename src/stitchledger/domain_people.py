"""Line output history, operator roster health and absence cover.

Efficiency snapshots say how a line ran in one hour; these views say
how it runs over a period and whether the roster behind it is sound.
Output history aggregates production entries by day with defect rate
against a stated limit. Roster health compares declared headcount
with active operators by skill grade and prices absenteeism. The
cover plan turns an absence count into lost operator-minutes and the
overtime each remaining operator must work to hold the day's output.
"""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.dates import require_order
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

GRADES = ("A", "B", "C", "D")


def line_output(
    session: Session,
    line_id: int,
    *,
    from_date: object,
    to_date: object,
    defect_limit_bp: int = 500,
) -> Payload:
    """Daily produced/defects for one line over a bounded date range."""
    line = get_record(session, entity("sewing-line"), line_id)
    start = v.parse_date(from_date, "from_date")
    end = v.parse_date(to_date, "to_date")
    require_order(start, end, "from_date", "to_date")
    if (end - start).days > 366:
        raise refused("range_too_wide", "output range may span at most 366 days")
    limit_bp = v.bp_range(defect_limit_bp, "defect_limit_bp")
    line_output_rows = session.fetchall(
        "SELECT entry_date, SUM(produced) AS produced, SUM(defects) AS defects,"
        " MAX(operators_present) AS operators_present, COUNT(*) AS entries"
        " FROM production_entries WHERE line_id = ? AND entry_date BETWEEN ? AND ?"
        " GROUP BY entry_date ORDER BY entry_date",
        (line_id, start.isoformat(), end.isoformat()),
    )
    line_output_days: list[Payload] = []
    produced_total = defects_total = operator_days = 0
    best_day: str | None = None
    worst_day: str | None = None
    best_produced = -1
    worst_produced = 0
    for row in line_output_rows:
        produced = row_int(row, "produced")
        defects = row_int(row, "defects")
        produced_total += produced
        defects_total += defects
        operator_days += row_int(row, "operators_present")
        if produced > best_produced:
            best_produced = produced
            best_day = str(row["entry_date"])
        if worst_day is None or produced < worst_produced:
            worst_produced = produced
            worst_day = str(row["entry_date"])
        line_output_days.append(
            {
                "entry_date": row["entry_date"],
                "produced": produced,
                "defects": defects,
                "defect_rate_pct": v.percent_text(defects, produced),
                "operators_present": row_int(row, "operators_present"),
                "entries": row_int(row, "entries"),
            }
        )
    defect_rate_bp = (
        int(Decimal(defects_total * 10000) / Decimal(produced_total)) if produced_total else 0
    )
    return {
        "sewing_line": line["code"],
        "from_date": start.isoformat(),
        "to_date": end.isoformat(),
        "days_worked": len(line_output_days),
        "produced": produced_total,
        "defects": defects_total,
        "defect_rate_pct": v.percent_text(defects_total, produced_total),
        "defect_limit_bp": limit_bp,
        "pieces_per_operator_day": str(v.quantize(Decimal(produced_total) / Decimal(operator_days)))
        if operator_days
        else "0.00",
        "best_day": best_day,
        "worst_day": worst_day,
        "days": line_output_days,
        "verdict": "no_entries"
        if not line_output_days
        else "defects_over_limit"
        if defect_rate_bp > limit_bp
        else "within_limit",
    }


def operator_roster(session: Session, line_id: int) -> Payload:
    """Declared headcount versus active roster by grade and absence."""
    line = get_record(session, entity("sewing-line"), line_id)
    operator_roster_rows = session.fetchall(
        "SELECT skill_grade, status, COUNT(*) AS operators,"
        " COALESCE(AVG(efficiency_bp), 0) AS avg_efficiency_bp"
        " FROM line_operators WHERE line_id = ? GROUP BY skill_grade, status",
        (line_id,),
    )
    by_grade: dict[str, dict[str, int]] = {
        grade: {"active": 0, "absent": 0, "left": 0} for grade in GRADES
    }
    active = absent = left = 0
    efficiency_weighted = Decimal(0)
    for row in operator_roster_rows:
        grade = str(row["skill_grade"])
        status = str(row["status"])
        operator_roster_count = row_int(row, "operators")
        if grade in by_grade and status in by_grade[grade]:
            by_grade[grade][status] += operator_roster_count
        if status == "active":
            active += operator_roster_count
            efficiency_weighted += Decimal(str(row["avg_efficiency_bp"])) * operator_roster_count
        elif status == "absent":
            absent += operator_roster_count
        elif status == "left":
            left += operator_roster_count
    declared = row_int(line, "operators")
    rostered = active + absent
    absenteeism_bp = int(Decimal(absent * 10000) / Decimal(rostered)) if rostered else 0
    if active < declared:
        operator_roster_verdict = "understaffed"
    elif absenteeism_bp > 1000:
        operator_roster_verdict = "high_absence"
    else:
        operator_roster_verdict = "staffed"
    return {
        "sewing_line": line["code"],
        "declared_operators": declared,
        "active_operators": active,
        "absent_operators": absent,
        "left_operators": left,
        "shortfall": max(declared - active, 0),
        "absenteeism_pct": v.percent_text(absent, rostered),
        "avg_active_efficiency_bp": int(efficiency_weighted / active) if active else 0,
        "by_grade": [{"grade": grade, **counts} for grade, counts in by_grade.items()],
        "verdict": operator_roster_verdict,
    }


def cover_plan(session: Session, line_id: int, *, absent: int) -> Payload:
    """Overtime needed to hold output when operators are absent."""
    line = get_record(session, entity("sewing-line"), line_id)
    cover_plan_operators = row_int(line, "operators")
    shift = row_int(line, "shift_minutes")
    absent_count = v.nonnegative_int(absent, "absent")
    if absent_count > cover_plan_operators:
        raise refused(
            "absent_exceeds_operators",
            f"absent {absent_count} exceeds declared operators {cover_plan_operators}",
            absent=absent_count,
            operators=cover_plan_operators,
        )
    remaining = cover_plan_operators - absent_count
    planned_minutes = cover_plan_operators * shift
    available_minutes = remaining * shift
    lost_minutes = planned_minutes - available_minutes
    overtime_each = math.ceil(lost_minutes / remaining) if remaining else 0
    return {
        "sewing_line": line["code"],
        "operators": cover_plan_operators,
        "absent": absent_count,
        "remaining": remaining,
        "shift_minutes": shift,
        "planned_operator_minutes": planned_minutes,
        "available_operator_minutes": available_minutes,
        "lost_operator_minutes": lost_minutes,
        "output_loss_pct": v.percent_text(absent_count, cover_plan_operators),
        "floaters_needed": absent_count,
        "overtime_minutes_each": overtime_each,
        "verdict": "line_down" if remaining == 0 else "coverable" if absent_count else "full_crew",
    }
