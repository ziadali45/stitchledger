"""Compliance rules: chemical limits, composition labels, CAPA closure.

A chemical result is judged against the active restriction for that
substance and unit; no restriction on file is a negative answer, not a
silent pass. A composition label must sum to 100 percent within
rounding tolerance and list fibres in descending order. An audit
finding closes only when every CAPA action is verified.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import StitchError, refused
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int

CARE_SYMBOLS = frozenset(
    {
        "wash_30",
        "wash_40",
        "wash_60",
        "do_not_bleach",
        "tumble_low",
        "tumble_medium",
        "iron_low",
        "iron_medium",
        "iron_high",
        "dry_clean",
        "do_not_dry_clean",
        "line_dry",
    }
)


def chemical_check(
    session: Session, *, substance: str, result: object, unit: str = "mg/kg"
) -> Payload:
    """Judge one lab result against the active restriction on file."""
    substance = v.require_text(substance, "substance", max_len=100)
    chemical_check_value = v.decimal_range(result, "result", "0", "1000000")
    chemical_row = session.fetchone(
        "SELECT code, limit_value, applies_to FROM chemical_restrictions"
        " WHERE substance = ? AND unit = ? AND status = 'active' ORDER BY id DESC",
        (substance, unit),
    )
    if chemical_row is None:
        return {
            "substance": substance,
            "result": str(chemical_check_value),
            "unit": unit,
            "restriction": None,
            "verdict": "no_restriction",
        }
    chemical_check_limit = row_decimal(chemical_row, "limit_value")
    return {
        "substance": substance,
        "result": str(chemical_check_value),
        "unit": unit,
        "restriction": chemical_row["code"],
        "limit": str(chemical_check_limit),
        "applies_to": chemical_row["applies_to"],
        "margin": str(v.quantize(chemical_check_limit - chemical_check_value, "0.0001")),
        "utilisation_pct": str(
            v.quantize(chemical_check_value * 100 / chemical_check_limit, "0.01")
        )
        if chemical_check_limit
        else "0",
        "verdict": "pass" if chemical_check_value <= chemical_check_limit else "fail",
    }


def composition_label(
    session: Session, style_id: int, *, components: str, origin: str, care: str = ""
) -> Payload:
    """Validate a fibre-composition label for one style.

    Components arrive as ``cotton:60,polyester:40``. The label is
    printable only when shares sum to 100 within 0.5, fibres descend by
    share, an origin country is present and every care symbol is known.
    Problems are listed, not raised, so a merchandiser sees all fixes
    in one pass; the verdict drives the exit code.
    """
    style = get_record(session, entity("style"), style_id)
    problems: list[str] = []
    fibres: list[tuple[str, Decimal]] = []
    seen: set[str] = set()
    for part in components.split(","):
        name, _, composition_label_share = part.partition(":")
        name = name.strip().lower()
        if not name or name in seen:
            problems.append(f"duplicate or blank fibre in {part!r}")
            continue
        seen.add(name)
        try:
            composition_label_value = v.parse_decimal(composition_label_share.strip(), "share")
        except StitchError:
            problems.append(f"share for {name} is not a number")
            continue
        if composition_label_value <= 0 or composition_label_value > 100:
            problems.append(f"share for {name} must be positive and at most 100")
        fibres.append((name, composition_label_value))
    composition_label_total = sum(
        (composition_label_share for _, composition_label_share in fibres), Decimal(0)
    )
    if abs(composition_label_total - Decimal(100)) > Decimal("0.5"):
        problems.append(f"shares sum to {composition_label_total}, not 100")
    shares = [composition_label_share for _, composition_label_share in fibres]
    if shares != sorted(shares, reverse=True):
        problems.append("fibres must list in descending share order")
    origin = origin.strip()
    if not origin:
        problems.append("country of origin is required")
    care_symbols = [symbol.strip() for symbol in care.split(",") if symbol.strip()]
    unknown = [symbol for symbol in care_symbols if symbol not in CARE_SYMBOLS]
    if unknown:
        problems.append(f"unknown care symbols: {', '.join(unknown)}")
    label = ", ".join(
        f"{composition_label_share}% {name}" for name, composition_label_share in fibres
    )
    return {
        "style": style["code"],
        "label": label,
        "origin": origin,
        "care": care_symbols,
        "total_pct": str(composition_label_total),
        "problems": problems,
        "verdict": "printable" if not problems else "fix_label",
    }


def capa_status(session: Session, finding_id: int, *, as_of: date) -> Payload:
    """CAPA actions for one finding: progress, overdue, closability."""
    finding = get_record(session, entity("audit-finding"), finding_id)
    capa_status_rows = session.fetchall(
        "SELECT code, action, owner, due_date, status, evidence FROM capa_actions"
        " WHERE finding_id = ? ORDER BY due_date, id",
        (finding_id,),
    )
    overdue = [
        row["code"]
        for row in capa_status_rows
        if row["status"] not in {"done", "verified"}
        and v.parse_date(row["due_date"], "due_date") < as_of
    ]
    verified = sum(1 for row in capa_status_rows if row["status"] == "verified")
    return {
        "finding": finding["code"],
        "finding_status": finding["status"],
        "severity": finding["severity"],
        "actions": len(capa_status_rows),
        "verified": verified,
        "overdue": overdue,
        "rows": capa_status_rows,
        "closable": bool(capa_status_rows) and verified == len(capa_status_rows),
        "verdict": "closable" if capa_status_rows and verified == len(capa_status_rows) else "open",
    }


def capa_overdue(session: Session, *, as_of: date) -> Payload:
    """Every overdue CAPA action across findings, worst severity first."""
    capa_overdue_rows = session.fetchall(
        "SELECT c.code, c.action, c.owner, c.due_date, c.status,"
        " f.code AS finding, f.severity FROM capa_actions c"
        " JOIN audit_findings f ON f.id = c.finding_id"
        " WHERE c.status NOT IN ('done', 'verified') AND c.due_date < ?"
        " ORDER BY CASE f.severity WHEN 'critical' THEN 0 WHEN 'major' THEN 1 ELSE 2 END,"
        " c.due_date",
        (as_of.isoformat(),),
    )
    enriched = [
        {**row, "days_overdue": (as_of - v.parse_date(row["due_date"], "due_date")).days}
        for row in capa_overdue_rows
    ]
    return {
        "as_of": as_of.isoformat(),
        "overdue": len(enriched),
        "rows": enriched,
        "verdict": "overdue" if enriched else "clear",
    }


def close_finding(session: Session, key: object, *, actor: str) -> Payload:
    """Close an audit finding only when all CAPA actions are verified."""
    with session.transaction():
        finding = get_record(session, entity("audit-finding"), key)
        if finding["status"] == "closed":
            raise refused("bad_transition", "audit-finding is already closed")
        close_finding_rows = session.fetchall(
            "SELECT status FROM capa_actions WHERE finding_id = ?", (row_int(finding, "id"),)
        )
        if close_finding_rows and any(row["status"] != "verified" for row in close_finding_rows):
            open_actions = sum(1 for row in close_finding_rows if row["status"] != "verified")
            raise refused(
                "capa_incomplete",
                f"{open_actions} CAPA action(s) are not verified; finding stays open",
                open_actions=open_actions,
            )
        session.update(
            "audit_findings",
            row_int(finding, "id"),
            {"status": "closed"},
            action="audit-finding.close",
            expect={"status": str(finding["status"])},
        )
        result = get_record(session, entity("audit-finding"), row_int(finding, "id"))
        result["capa_actions"] = len(close_finding_rows)
        return result


def verify_capa(session: Session, key: object, *, actor: str) -> Payload:
    """Verify a CAPA action only from done with recorded evidence."""
    with session.transaction():
        action = get_record(session, entity("capa-action"), key)
        if action["status"] != "done":
            raise refused(
                "bad_transition",
                f"capa-action cannot move {action['status']} -> verified",
                **{"from": str(action["status"]), "to": "verified"},
            )
        if not str(action["evidence"] or "").strip():
            raise refused(
                "evidence_required",
                "CAPA verification needs recorded evidence; update evidence first",
                capa_action=str(action["code"]),
            )
        session.update(
            "capa_actions",
            row_int(action, "id"),
            {"status": "verified"},
            action="capa-action.verify",
            expect={"status": "done"},
        )
        return get_record(session, entity("capa-action"), row_int(action, "id"))
