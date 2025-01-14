"""Sample stages and buyer approvals: proto, fit, PP, size set, shipment.

Stage order is the rule generic writes cannot know: a pre-production
sample is meaningless before the fit is approved, and a shipment sample
before PP approval. Decisions are recorded with who and when, approval
is blocked by open critical fit comments, and resubmission increments
the round so approval ageing measures rounds, not just days. The
approval gate answers per style whether cutting may start; factories
that want it enforced turn on the ``require_pp_approval`` setting and
cut-plan creation then refuses until PP is approved.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record
from stitchledger.render import Payload, dated_payload, verdict_payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

# Stage that must be approved before each later stage may be submitted.
PREREQUISITE = {"pp": "fit", "shipment": "pp", "size_set": "fit"}
GATE_STAGES = ("proto", "fit", "pp")


def _approved(session: Session, style_id: int, kind: str) -> bool:
    return bool(
        session.scalar_int(
            "SELECT COUNT(*) AS n FROM samples"
            " WHERE style_id = ? AND kind = ? AND status = 'approved'",
            (style_id, kind),
        )
    )


def submit_sample(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Submit a sample, enforcing stage order and date sanity."""
    sent = v.parse_date(raw.get("sent_date"), "sent_date")
    due = v.parse_date(raw.get("due_date"), "due_date")
    if due < sent:
        raise refused("due_before_sent", "due_date cannot be before sent_date")
    kind = str(raw.get("kind") or "fit")
    with session.transaction():
        style = get_record(session, entity("style"), raw.get("style_id"))
        prerequisite = PREREQUISITE.get(kind)
        if prerequisite and not _approved(session, row_int(style, "id"), prerequisite):
            raise refused(
                "sample_stage_order",
                f"{kind} sample needs an approved {prerequisite} sample first",
                prerequisite=prerequisite,
            )
        record = create_record(session, entity("sample"), raw)
        record["style_code"] = style["code"]
        record["approval_window_days"] = (due - sent).days
        return record


def decide_sample(
    session: Session,
    sample_id: int,
    *,
    decision: str,
    decided_by: str,
    decision_date: str,
    actor: str,
) -> Payload:
    """Record the buyer decision on a sent sample.

    Approval refuses while critical fit comments are still open: an
    approved sample with an unresolved critical comment is how bulk
    production inherits a known defect.
    """
    v.require_choice(decision, "decision", ("approved", "rejected", "revise"))
    day = v.parse_date(decision_date, "decision_date")
    with session.transaction():
        sample = get_record(session, entity("sample"), sample_id)
        if sample["status"] != "sent":
            raise refused(
                "bad_transition", f"sample is {sample['status']}; only sent can be decided"
            )
        if day < v.parse_date(sample["sent_date"], "sent_date"):
            raise refused("decision_before_sent", "decision_date cannot precede sent_date")
        if decision == "approved":
            critical = session.scalar_int(
                "SELECT COUNT(*) AS n FROM fit_comments"
                " WHERE sample_id = ? AND severity = 'critical' AND status != 'verified'",
                (sample_id,),
            )
            if critical:
                raise refused(
                    "critical_comments_open",
                    f"{critical} critical fit comment(s) not verified; cannot approve",
                    critical_open=critical,
                )
        session.update(
            "samples",
            sample_id,
            {
                "status": decision,
                "decision_date": day.isoformat(),
                "decided_by": v.require_text(decided_by, "decided_by"),
            },
            action="sample.decide",
            expect={"status": "sent"},
        )
        decided = get_record(session, entity("sample"), sample_id)
        decided["verdict"] = decision
        decided["days_to_decision"] = (day - v.parse_date(sample["sent_date"], "sent_date")).days
        return decided


def resubmit_sample(
    session: Session, sample_id: int, *, sent_date: str, due_date: str, actor: str
) -> Payload:
    """Resubmit a revise/rejected sample as the next round."""
    sent = v.parse_date(sent_date, "sent_date")
    due = v.parse_date(due_date, "due_date")
    if due < sent:
        raise refused("due_before_sent", "due_date cannot be before sent_date")
    with session.transaction():
        sample = get_record(session, entity("sample"), sample_id)
        if sample["status"] not in ("revise", "rejected"):
            raise refused(
                "bad_transition", f"sample is {sample['status']}; only revise/rejected can resubmit"
            )
        session.update(
            "samples",
            sample_id,
            {
                "status": "sent",
                "sent_date": sent.isoformat(),
                "due_date": due.isoformat(),
                "round_no": row_int(sample, "round_no") + 1,
                "decision_date": "",
                "decided_by": "",
            },
            action="sample.resubmit",
            expect={"status": str(sample["status"])},
        )
        resent = get_record(session, entity("sample"), sample_id)
        resent["verdict"] = "resubmitted"
        return resent


def verify_comment(session: Session, comment_id: int, *, actor: str) -> Payload:
    """Verify an addressed fit comment against the corrected sample."""
    with session.transaction():
        comment = get_record(session, entity("fit-comment"), comment_id)
        if comment["status"] != "addressed":
            raise refused(
                "bad_transition", f"fit comment is {comment['status']}; only addressed can verify"
            )
        session.update(
            "fit_comments",
            comment_id,
            {"status": "verified"},
            action="fit-comment.verify",
            expect={"status": "addressed"},
        )
        verified = get_record(session, entity("fit-comment"), comment_id)
        verified["verdict"] = "verified"
        return verified


def approval_gate(session: Session, style_id: int, *, as_of: date) -> Payload:
    """Per-stage approval state for a style and whether cutting may start.

    One query takes the latest sample per gate stage; a stage with no
    sample is missing, a sent sample past due is overdue, and the gate
    opens only when PP is approved.
    """
    style = get_record(session, entity("style"), style_id)
    approval_gate_rows = session.fetchall(
        "SELECT kind, code, status, round_no, sent_date, due_date FROM samples"
        " WHERE style_id = ? AND kind IN ('proto', 'fit', 'pp')"
        " ORDER BY kind, id",
        (style_id,),
    )
    latest: dict[str, dict[str, object] | None] = {}
    for row in approval_gate_rows:
        latest[str(row["kind"])] = row
    stages: list[Payload] = []
    for kind in GATE_STAGES:
        stage = latest.get(kind)
        if stage is None:
            stages.append({"kind": kind, "status": "missing", "code": None, "round_no": 0})
            continue
        overdue = stage["status"] == "sent" and v.parse_date(stage["due_date"], "due_date") < as_of
        stages.append(
            {
                "kind": kind,
                "status": stage["status"],
                "code": stage["code"],
                "round_no": row_int(stage, "round_no"),
                "sent_date": stage["sent_date"],
                "due_date": stage["due_date"],
                "overdue": overdue,
                "age_days": (as_of - v.parse_date(stage["sent_date"], "sent_date")).days
                if stage["status"] == "sent"
                else None,
            }
        )
    pp_approved = _approved(session, style_id, "pp")
    pending = [stage["kind"] for stage in stages if stage["status"] != "approved"]
    return verdict_payload(
        "approved" if pp_approved else "blocked",
        style_code=style["code"],
        as_of=as_of.isoformat(),
        stages=stages,
        pending_stages=pending,
        cutting_allowed=pp_approved,
    )


def sample_ageing(session: Session, *, as_of: date) -> Payload:
    """Sent samples awaiting a buyer decision, oldest due date first."""
    sample_ageing_rows = session.fetchall(
        "SELECT s.code, s.kind, s.round_no, s.sent_date, s.due_date,"
        " st.code AS style_code,"
        " (SELECT COUNT(*) FROM fit_comments fc WHERE fc.sample_id = s.id"
        "   AND fc.severity = 'critical' AND fc.status != 'verified') AS critical_open"
        " FROM samples s JOIN styles st ON st.id = s.style_id"
        " WHERE s.status = 'sent' ORDER BY s.due_date, s.code"
    )
    ageing: list[Payload] = []
    for row in sample_ageing_rows:
        due = v.parse_date(row["due_date"], "due_date")
        ageing.append(
            {
                "code": row["code"],
                "style_code": row["style_code"],
                "kind": row["kind"],
                "round_no": row_int(row, "round_no"),
                "sent_date": row["sent_date"],
                "due_date": row["due_date"],
                "days_waiting": (as_of - v.parse_date(row["sent_date"], "sent_date")).days,
                "days_overdue": max((as_of - due).days, 0),
                "critical_open": row_int(row, "critical_open"),
            }
        )
    overdue = sum(1 for row in ageing if row_int(row, "days_overdue") > 0)
    return dated_payload(
        as_of,
        rows=ageing,
        awaiting=len(ageing),
        overdue=overdue,
        verdict="overdue" if overdue else "clear",
    )


def create_cut_plan(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Create a cut plan, honouring the PP-approval gate when enabled."""
    if session.get_setting("require_pp_approval") == "on":
        create_cut_order = get_record(session, entity("purchase-order"), raw.get("po_id"))
        if not _approved(session, row_int(create_cut_order, "style_id"), "pp"):
            raise refused(
                "pp_not_approved",
                "PP sample is not approved for this style; cutting is gated",
                po_code=str(create_cut_order["code"]),
            )
    return create_record(session, entity("cut-plan"), raw)
