"""Compliance analytics: CAPA ageing, repeat findings, buyer audit profile.

The compliance module owns the workflow (close only when verified,
verify only with evidence). This module judges the book: how old the
open corrective actions are, weighted by the severity of the finding
behind them; which buyer/category pairs keep recurring, because a
third labour finding is a system failure rather than an incident;
and one buyer's whole audit position in a single profile.

Exposure weights are declared, not hidden: critical 10, major 4,
minor 1, scaled by one plus a thirtieth per overdue day, so a
critical action thirty days late carries twice the exposure of the
same action due today. Every component is stated beside the total.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_analysis_common import (
    count_where,
    has_value,
    q2,
    quotient_text,
    verdict_of,
)
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, dated_payload, field_values, picked
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_int

SEVERITY_WEIGHT = {"critical": 10, "major": 4, "minor": 1}

# Per-action exposure in SQL, one ? for as_of: severity weight aged a
# thirtieth per overdue day, rounded per action. The exact value is
# never a half-cent (denominators 3/15/30 after reduction), so SQL
# half-up dec_round matches the half-even quantize in Python.
EXPOSURE_SQL = (
    "dec_round(dec_mul("
    " CASE f.severity WHEN 'critical' THEN 10"
    "   WHEN 'major' THEN 4 ELSE 1 END,"
    " dec_div(30 + MAX(CAST(julianday(?) - julianday(c.due_date)"
    "   AS INTEGER), 0), 30)), 2)"
)


def severity_exposure(severity: str, days_overdue: int) -> Decimal:
    """Severity weight aged by a thirtieth per overdue day."""
    weight = Decimal(SEVERITY_WEIGHT.get(severity, 1))
    aged = weight * (1 + Decimal(max(days_overdue, 0)) / 30)
    return v.quantize(aged)


def _capa_ageing_board_derived(session: Session, *, as_of: date) -> dict[str, object]:
    """Derive CAPA owner exposure for the ageing board."""
    owners = [
        {
            **picked(row, "owner"),
            **field_values(row, row_int, "open_actions", "overdue"),
            "exposure": q2(Decimal(str(row["exposure"]))),
        }
        for row in session.fetchall(
            "SELECT COALESCE(NULLIF(c.owner, ''), 'unassigned') AS owner,"
            " COUNT(*) AS open_actions,"
            " SUM(CASE WHEN c.due_date < ? THEN 1 ELSE 0 END) AS overdue,"
            f" dec_sum({EXPOSURE_SQL}) AS exposure"
            + rt.CAPA_FINDING_FROM
            + rt.CAPA_OPEN_WHERE
            + " GROUP BY owner ORDER BY exposure COLLATE DEC DESC, owner",
            (as_of.isoformat(), as_of.isoformat()),
        )
    ]
    return {"owners": owners}


capa_ageing_board = board_row(
    "capa_ageing_board",
    declared_sql(
        "SELECT c.code, c.action, c.owner, c.due_date, c.status,"
        " f.code AS finding, f.category, f.severity,"
        " COALESCE(b.code, 'factory') AS buyer,"
        " COALESCE(NULLIF(c.owner, ''), 'unassigned') AS owner_name"
        " FROM capa_actions c"
        " JOIN audit_findings f ON f.id = c.finding_id"
        " LEFT JOIN buyers b ON b.id = f.buyer_id",
        rt.CAPA_OPEN_WHERE,
        " ORDER BY c.due_date, c.code",
    ),
    "code; action; owner=owner_name; due_date; status; finding; category;"
    " severity; buyer; days_overdue=days_since(due_date);"
    " bucket=ageing_bucket(days_overdue);"
    " _weight=10 if severity == 'critical'"
    "   else 4 if severity == 'major' else 1;"
    " exposure=str(q(_weight * (1 + max(days_overdue, 0) / 30)))",
    "'critical_overdue' if sum(1 for entry in entries"
    "   if entry['days_overdue'] > 0 and entry['severity'] == 'critical')"
    " else 'overdue_present'"
    "   if sum(1 for entry in entries if entry['days_overdue'] > 0)"
    " else 'due_within_7'"
    "   if sum(1 for entry in entries if -7 <= entry['days_overdue'] <= 0)"
    " else 'clear'",
    "open_actions=len(entries);"
    " overdue=int(sum(1 for entry in entries if entry['days_overdue'] > 0));"
    " critical_overdue=int(sum(1 for entry in entries"
    "   if entry['days_overdue'] > 0 and entry['severity'] == 'critical'));"
    " due_within_7=int(sum(1 for entry in entries"
    "   if -7 <= entry['days_overdue'] <= 0));"
    " buckets=counts_where('bucket',"
    "   ('not_due', '1_7', '8_30', '31_90', 'over_90'));"
    " total_exposure=str(q(dec(total('exposure')))); owners=owners",
    sort_by="(-dec(exposure), code)",
    derive_fn=_capa_ageing_board_derived,
    doc="""Open CAPA actions aged into buckets, exposure-weighted, worst first.

    Owner load is one grouped query: exposure per action is the
    declared severity weight aged a thirtieth per overdue day,
    rounded per action before summing, matching the entry rows.
    """,
)


repeat_finding_board = board_row(
    "repeat_finding_board",
    "SELECT COALESCE(b.code, 'factory') AS buyer, f.category,"
    " COUNT(*) AS findings,"
    " SUM(CASE WHEN f.status != 'closed' THEN 1 ELSE 0 END) AS open_findings,"
    " SUM(CASE WHEN f.severity = 'critical' THEN 1 ELSE 0 END) AS critical,"
    " SUM(CASE WHEN f.severity = 'major' THEN 1 ELSE 0 END) AS major,"
    " MAX(f.due_date) AS latest_due,"
    " COUNT(*) * 2"
    "   + SUM(CASE WHEN f.severity = 'critical' THEN 5 ELSE 0 END)"
    "   + SUM(CASE WHEN f.status != 'closed' THEN 3 ELSE 0 END) AS score"
    " FROM audit_findings f LEFT JOIN buyers b ON b.id = f.buyer_id"
    " WHERE substr(f.created_at, 1, 10) >= ?"
    " AND substr(f.created_at, 1, 10) <= ?"
    " GROUP BY buyer, f.category"
    " ORDER BY score DESC, buyer, findings DESC, f.category",
    "buyer; category; findings; open_findings; critical; major; latest_due;"
    " repeat=findings >= 3 or critical >= 2; score",
    "'repeat_present' if n_where('repeat', True)"
    " else 'watch' if entries and max(vals('findings')) >= 2 else 'clear'",
    "window_days=window; since=since; pairs=len(entries); repeat_pairs=n_where('repeat', True)",
    params=("since", "as_of"),
    board_params="window_days:int=365:30..1825",
    derive="window=window_days; since=date_shift(as_of, -window)",
    doc="""Buyer/category pairs with recurring findings inside the window.

    A pair is a repeat at three findings, or two criticals: either
    pattern says the corrective action treated the incident, not the
    cause. Score is declared arithmetic -- two per finding, five per
    critical, three per still-open finding -- stated beside the rows.
    """,
)


def buyer_audit_profile(session: Session, buyer_id: int, *, as_of: date) -> BoardResult:
    """One buyer's audit position: findings, CAPA closure, overdue load."""
    audit_buyer = fetch_record(session, "buyer", buyer_id)
    findings = session.fetchall(
        "SELECT severity, status, COUNT(*) AS n FROM audit_findings"
        " WHERE buyer_id = ? GROUP BY severity, status",
        (buyer_id,),
    )
    by_severity = dict.fromkeys(SEVERITY_WEIGHT, 0)
    open_findings = 0
    closed_findings = 0
    for row in findings:
        buyer_audit_count = row_int(row, "n")
        by_severity[str(row["severity"])] += buyer_audit_count
        if row["status"] == "closed":
            closed_findings += buyer_audit_count
        else:
            open_findings += buyer_audit_count
    actions = session.fetchall(
        "SELECT c.status, c.due_date, f.severity FROM capa_actions c"
        " JOIN audit_findings f ON f.id = c.finding_id WHERE f.buyer_id = ?",
        (buyer_id,),
    )
    verified = count_where(actions, lambda row: row["status"] == "verified")
    open_actions = [row for row in actions if row["status"] not in ("done", "verified")]
    overdue_actions = [
        row for row in open_actions if v.parse_date(row["due_date"], "due_date") < as_of
    ]
    exposure = sum(
        (
            severity_exposure(
                str(row["severity"]), (as_of - v.parse_date(row["due_date"], "due_date")).days
            )
            for row in open_actions
        ),
        Decimal(0),
    )
    total_findings = open_findings + closed_findings
    closure_rate = quotient_text(verified * 100, len(actions)) or "0.00"
    # Declared deduction score: open criticals hurt most, verified
    # closure earns back, overdue actions compound. Floored at zero.
    buyer_audit_score = Decimal(100)
    buyer_audit_score -= Decimal(by_severity["critical"] * 12 + by_severity["major"] * 5)
    buyer_audit_score -= Decimal(len(overdue_actions) * 4)
    buyer_audit_score += Decimal(verified * 2)
    buyer_audit_score = max(min(buyer_audit_score, Decimal(100)), Decimal(0))
    buyer_audit_verdict = verdict_of(
        (has_value(overdue_actions, "severity", "critical"), "critical_overdue"),
        (bool(overdue_actions), "overdue_present"),
        (bool(open_findings), "open_findings"),
        default="clear",
    )
    return buyer_audit_verdict, dated_payload(
        as_of,
        buyer=audit_buyer["code"],
        findings=total_findings,
        open_findings=open_findings,
        closed_findings=closed_findings,
        by_severity=by_severity,
        capa_actions=len(actions),
        verified_actions=verified,
        open_actions=len(open_actions),
        overdue_actions=len(overdue_actions),
        closure_rate_pct=closure_rate,
        exposure=q2(exposure),
        audit_score=q2(buyer_audit_score),
    )
