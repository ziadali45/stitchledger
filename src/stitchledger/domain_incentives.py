"""Operator incentive pay from line production and quality gates.

Production entries are line-level, so an operator's pieces are their
efficiency-weighted share of what the line produced in the period.
Pay then has three gates, all stated on the payout row: the operator
efficiency must reach the scheme threshold, the line DHU (defects per
hundred units) must stay within the quality limit, and the amount is
capped per operator when the scheme declares a cap. A zero payout is
still recorded with its reason, so payroll can answer why.
"""

from __future__ import annotations

import re
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import refused, unusable
from stitchledger.records import create_record, get_record, resolve_ref
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, require_row, row_decimal, row_int

PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def validate_period(value: object) -> str:
    text = v.require_text(value, "period", max_len=7)
    if not PERIOD_RE.match(text):
        raise unusable("bad_period", "period must be YYYY-MM", field="period")
    return text


def _line_period_totals(session: Session, line_id: int, period: str) -> Payload:
    """Produced/defects for a line in a month, one aggregate query."""
    row = session.fetchone(
        "SELECT COALESCE(SUM(produced), 0) AS produced,"
        " COALESCE(SUM(defects), 0) AS defects, COUNT(*) AS entries"
        " FROM production_entries WHERE line_id = ? AND substr(entry_date, 1, 7) = ?",
        (line_id, period),
    )
    row = require_row(row, "aggregate")
    produced = row_int(row, "produced")
    defects = row_int(row, "defects")
    return {
        "produced": produced,
        "defects": defects,
        "entries": row_int(row, "entries"),
        "dhu": (Decimal(defects) * 100 / produced) if produced else Decimal(0),
    }


def _operators(session: Session, line_id: int) -> list[Payload]:
    return session.fetchall(
        "SELECT operator_code, name, efficiency_bp FROM line_operators"
        " WHERE line_id = ? AND status = 'active' ORDER BY operator_code",
        (line_id,),
    )


def _payout_amount(
    scheme: dict[str, object], operator: dict[str, object], share_pieces: int, dhu: Decimal
) -> tuple[int, str]:
    efficiency = row_int(operator, "efficiency_bp")
    if efficiency < row_int(scheme, "threshold_bp"):
        return 0, "below_efficiency_threshold"
    if dhu > row_decimal(scheme, "dhu_limit"):
        return 0, "quality_gate_failed"
    payout_amount_value = share_pieces * row_int(scheme, "rate_cents_per_piece")
    cap = row_int(scheme, "cap_cents_per_operator")
    if cap and payout_amount_value > cap:
        return cap, "capped"
    return payout_amount_value, "earned"


def create_payout(session: Session, raw: dict[str, object], *, actor: str = "") -> Payload:
    """Compute one operator payout from line production in the period."""
    period = validate_period(raw.get("period"))
    with session.transaction():
        scheme = get_record(session, entity("incentive-scheme"), raw.get("scheme_id"))
        if scheme["status"] != "active":
            raise refused("scheme_retired", f"incentive scheme {scheme['code']} is retired")
        line = get_record(session, entity("sewing-line"), raw.get("line_id"))
        operator_code = v.require_code(raw.get("operator_code"), "operator_code")
        create_payout_operators = _operators(session, row_int(line, "id"))
        operator = next(
            (op for op in create_payout_operators if op["operator_code"] == operator_code), None
        )
        if operator is None:
            raise refused(
                "operator_not_on_line",
                f"operator {operator_code} is not active on line {line['code']}",
            )
        existing = session.fetchone(
            "SELECT code FROM incentive_payouts WHERE scheme_id = ? AND line_id = ?"
            " AND operator_code = ? AND period = ?",
            (row_int(scheme, "id"), row_int(line, "id"), operator_code, period),
        )
        if existing:
            raise refused("payout_exists", f"payout already calculated as {existing['code']}")
        totals = _line_period_totals(session, row_int(line, "id"), period)
        if row_int(totals, "produced") == 0:
            raise refused("no_production", "line produced nothing in this period")
        weight = sum(row_int(op, "efficiency_bp") for op in create_payout_operators)
        create_payout_share = (
            row_int(totals, "produced") * row_int(operator, "efficiency_bp") // weight
            if weight
            else 0
        )
        create_payout_amount, reason = _payout_amount(
            scheme, operator, create_payout_share, Decimal(str(totals["dhu"]))
        )
        record = create_record(
            session,
            entity("incentive-payout"),
            {
                **raw,
                "period": period,
                "pieces": create_payout_share,
                "efficiency_bp": row_int(operator, "efficiency_bp"),
                "amount_cents": create_payout_amount,
                "reason": reason,
            },
            internal=True,
        )
        record["line_code"] = line["code"]
        record["scheme_code"] = scheme["code"]
        record["line_produced"] = totals["produced"]
        record["line_dhu"] = v.quantize(Decimal(str(totals["dhu"])), "0.01")
        record["amount_usd"] = v.format_money(create_payout_amount)
        return record


def calculate_payouts(
    session: Session, scheme_id: int, *, line: str, period: str, actor: str
) -> Payload:
    """Calculate payouts for every active operator on a line, idempotently."""
    period = validate_period(period)
    with session.transaction():
        scheme = get_record(session, entity("incentive-scheme"), scheme_id)
        line_id = resolve_ref(session, "sewing_lines", line, "line")
        line_row = get_record(session, entity("sewing-line"), line_id)
        created: list[Payload] = []
        skipped = 0
        for operator in _operators(session, line_id):
            code = f"INC-{line_row['code']}-{period}-{operator['operator_code']}"
            exists = session.fetchone(
                "SELECT id FROM incentive_payouts WHERE scheme_id = ? AND line_id = ?"
                " AND operator_code = ? AND period = ?",
                (scheme_id, line_id, str(operator["operator_code"]), period),
            )
            if exists:
                skipped += 1
                continue
            record = create_payout(
                session,
                {
                    "code": code,
                    "scheme_id": scheme_id,
                    "line_id": line_id,
                    "operator_code": operator["operator_code"],
                    "period": period,
                },
            )
            created.append(
                {
                    "code": record["code"],
                    "operator_code": operator["operator_code"],
                    "pieces": record["pieces"],
                    "amount_cents": record["amount_cents"],
                    "reason": record["reason"],
                }
            )
    calculate_payouts_total = sum(row_int(row, "amount_cents") for row in created)
    return {
        "scheme_code": scheme["code"],
        "line_code": line_row["code"],
        "period": period,
        "created": created,
        "created_count": len(created),
        "skipped_existing": skipped,
        "total_cents": calculate_payouts_total,
        "total_usd": v.format_money(calculate_payouts_total),
        "verdict": "calculated" if created else "nothing_new",
    }


def _move_payout(session: Session, payout_id: int, *, from_status: str, to_status: str) -> Payload:
    with session.transaction():
        payout = get_record(session, entity("incentive-payout"), payout_id)
        if payout["status"] != from_status:
            raise refused(
                "bad_transition",
                f"payout is {payout['status']}; only {from_status} can move to {to_status}",
            )
        session.update(
            "incentive_payouts",
            payout_id,
            {"status": to_status},
            action=f"incentive-payout.{to_status}",
            expect={"status": from_status},
        )
        moved = get_record(session, entity("incentive-payout"), payout_id)
        moved["verdict"] = to_status
        moved["amount_usd"] = v.format_money(row_int(moved, "amount_cents"))
        return moved


def approve_payout(session: Session, payout_id: int, *, actor: str) -> Payload:
    """Approve a calculated payout for payroll (approver only)."""
    return _move_payout(session, payout_id, from_status="calculated", to_status="approved")


def pay_payout(session: Session, payout_id: int, *, actor: str) -> Payload:
    """Mark an approved payout paid."""
    return _move_payout(session, payout_id, from_status="approved", to_status="paid")


def payout_summary(session: Session, *, period: str) -> Payload:
    """Payout totals by line and status for one payroll period."""
    period = validate_period(period)
    payout_rows = session.fetchall(
        "SELECT l.code AS line_code, p.status, COUNT(*) AS payouts,"
        " SUM(p.pieces) AS pieces, SUM(p.amount_cents) AS amount_cents,"
        " SUM(CASE WHEN p.amount_cents = 0 THEN 1 ELSE 0 END) AS zero_payouts"
        " FROM incentive_payouts p JOIN sewing_lines l ON l.id = p.line_id"
        " WHERE p.period = ? GROUP BY l.code, p.status ORDER BY l.code, p.status",
        (period,),
    )
    summary = [
        {
            "line_code": row["line_code"],
            "status": row["status"],
            "payouts": row_int(row, "payouts"),
            "pieces": row_int(row, "pieces"),
            "amount_cents": row_int(row, "amount_cents"),
            "zero_payouts": row_int(row, "zero_payouts"),
        }
        for row in payout_rows
    ]
    payout_summary_total = sum(row_int(row, "amount_cents") for row in summary)
    return {
        "period": period,
        "rows": summary,
        "total_cents": payout_summary_total,
        "total_usd": v.format_money(payout_summary_total),
        "verdict": "summarised" if summary else "empty",
    }


def scheme_simulation(
    session: Session, scheme_id: int, *, line: str, period: str, rate_multiplier_bp: int
) -> Payload:
    """Project payout total at a different piece rate without persisting."""
    period = validate_period(period)
    multiplier = v.require_range(
        v.parse_int(rate_multiplier_bp, "rate_multiplier_bp"), "rate_multiplier_bp", 0, 100_000
    )
    scheme = get_record(session, entity("incentive-scheme"), scheme_id)
    line_id = resolve_ref(session, "sewing_lines", line, "line")
    totals = _line_period_totals(session, line_id, period)
    scheme_simulation_operators = _operators(session, line_id)
    weight = sum(row_int(op, "efficiency_bp") for op in scheme_simulation_operators)
    simulated = dict(scheme)
    simulated["rate_cents_per_piece"] = (
        row_int(scheme, "rate_cents_per_piece") * multiplier // 10_000
    )
    scheme_simulation_rows: list[Payload] = []
    for operator in scheme_simulation_operators:
        scheme_simulation_share = (
            row_int(totals, "produced") * row_int(operator, "efficiency_bp") // weight
            if weight
            else 0
        )
        scheme_simulation_amount, reason = _payout_amount(
            simulated, operator, scheme_simulation_share, Decimal(str(totals["dhu"]))
        )
        scheme_simulation_rows.append(
            {
                "operator_code": operator["operator_code"],
                "pieces": scheme_simulation_share,
                "amount_cents": scheme_simulation_amount,
                "reason": reason,
            }
        )
    scheme_simulation_total = sum(row_int(row, "amount_cents") for row in scheme_simulation_rows)
    return {
        "scheme_code": scheme["code"],
        "period": period,
        "rate_multiplier_bp": multiplier,
        "simulated_rate_cents": simulated["rate_cents_per_piece"],
        "rows": scheme_simulation_rows,
        "total_cents": scheme_simulation_total,
        "total_usd": v.format_money(scheme_simulation_total),
        "verdict": "simulated",
    }
