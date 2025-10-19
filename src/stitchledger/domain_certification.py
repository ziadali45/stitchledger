"""Operator certifications: skill evidence with an expiry date.

Buyer audits ask who is certified for what and whether it is current.
A certification is issued for a window, the board separates expired
from expiring-soon from current by date (not by a status someone
remembered to flip), and renewal moves the window forward through one
command so a lapsed certificate cannot quietly become current by
editing a date.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record
from stitchledger.render import BoardResult, Payload, verdict_payload
from stitchledger.specs import entity
from stitchledger.store import Session, require_row, row_int

EXPIRING_SOON_DAYS = 30


def _window(issued: object, expiry: object) -> tuple[date, date]:
    issued_date = v.parse_date(issued, "issued_date")
    expiry_date = v.parse_date(expiry, "expiry_date")
    if expiry_date <= issued_date:
        raise refused(
            "certification_window",
            f"expiry {expiry_date.isoformat()} must be after issue {issued_date.isoformat()}",
            issued_date=issued_date.isoformat(),
            expiry_date=expiry_date.isoformat(),
        )
    return issued_date, expiry_date


def issue_certification(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Issue a certification with a validated validity window."""
    issued_date, expiry_date = _window(raw.get("issued_date"), raw.get("expiry_date"))
    created = create_record(session, entity("operator-certification"), raw)
    return verdict_payload("issued", **created, valid_days=(expiry_date - issued_date).days)


def renew_certification(
    session: Session, certification_id: int, *, issued_date: str, expiry_date: str, actor: str
) -> Payload:
    """Renew a certification into a new validity window.

    Revoked certifications stay revoked: renewal is for lapsed
    evidence, not for reversing a withdrawal decision.
    """
    issued, expiry = _window(issued_date, expiry_date)
    with session.transaction():
        cert = get_record(session, entity("operator-certification"), certification_id)
        if cert["status"] == "revoked":
            raise refused(
                "certification_revoked", f"certification {cert['code']} is revoked and cannot renew"
            )
        if issued.isoformat() < str(cert["issued_date"]):
            raise refused(
                "renewal_backdated",
                f"renewal issue {issued.isoformat()} predates current issue {cert['issued_date']}",
                current_issued=cert["issued_date"],
            )
        session.update(
            "operator_certifications",
            certification_id,
            {
                "issued_date": issued.isoformat(),
                "expiry_date": expiry.isoformat(),
                "status": "active",
            },
            action="operator-certification.renew",
            expect={"status": str(cert["status"])},
        )
        renewed = get_record(session, entity("operator-certification"), certification_id)
    return verdict_payload("renewed", **renewed, valid_days=(expiry - issued).days)


def certification_board(session: Session, *, as_of: str) -> BoardResult:
    """Certification currency and skill coverage as of a date."""
    as_of_date = v.parse_date(as_of, "as_of")
    certification_rows = session.fetchall(
        "SELECT code, operator_code, skill, level, issued_date, expiry_date"
        " FROM operator_certifications WHERE status = 'active'"
        " ORDER BY expiry_date, code"
    )
    expired: list[Payload] = []
    expiring: list[Payload] = []
    current = 0
    coverage: dict[str, dict[str, object]] = {}
    for row in certification_rows:
        days_left = (date.fromisoformat(str(row["expiry_date"])) - as_of_date).days
        certification_board_entry = {
            "code": row["code"],
            "operator_code": row["operator_code"],
            "skill": row["skill"],
            "level": row["level"],
            "expiry_date": row["expiry_date"],
            "days_left": days_left,
        }
        if days_left < 0:
            expired.append(certification_board_entry)
            continue
        if days_left <= EXPIRING_SOON_DAYS:
            expiring.append(certification_board_entry)
        else:
            current += 1
        skill = coverage.setdefault(
            str(row["skill"]), {"skill": row["skill"], "certified": 0, "advanced": 0}
        )
        skill["certified"] = int(str(skill["certified"])) + 1
        if row["level"] == "advanced":
            skill["advanced"] = int(str(skill["advanced"])) + 1
    total_row = session.fetchone(
        "SELECT COUNT(*) AS total FROM operator_certifications WHERE status != 'revoked'"
    )
    total_row = require_row(total_row, "aggregate")
    return ("action_needed" if expired or expiring else "covered"), {
        "as_of": as_of_date.isoformat(),
        "total_certifications": row_int(total_row, "total"),
        "current": current,
        "expiring_soon": expiring,
        "expired": expired,
        "coverage": [coverage[skill] for skill in sorted(coverage)],
    }
