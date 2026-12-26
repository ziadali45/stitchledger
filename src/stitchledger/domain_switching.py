"""AQL switching rules and rectifying inspection, replayed from history.

Switching state is never stored: it is replayed from closed final and
pre-shipment inspection results per buyer, oldest first, under declared
rules modelled on ISO 2859-1 switching:

- normal to tightened when two of five consecutive lots judged in
  normal are rejected;
- tightened to normal after five consecutive accepted lots;
- tightened to discontinued after five cumulative rejected lots while
  tightened (inspection stops pending corrective action);
- normal to reduced after ten consecutive accepted lots;
- reduced to normal on any rejected lot.

The simplification against the standard is stated plainly: the
switching score and production-steadiness conditions for reduced
inspection collapse to the ten-accept run, and discontinued is
terminal in the replay until history is corrected. Rectifying
inspection prices what a rejected lot costs to screen: average total
inspection and average outgoing quality at a stated defect rate, with
acceptance probability by the Poisson approximation the AQL
calculators already use.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.engine import poisson_acceptance
from stitchledger.errors import refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload, board_payload, dated_payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_int

STATES = ("normal", "tightened", "reduced", "discontinued")


@dataclass(frozen=True)
class LotResult:
    """One closed final/pre-shipment lot outcome in replay order."""

    code: str
    po: str
    inspected_date: str
    result: str  # accept | reject


@dataclass
class SwitchingReplay:
    """Mutable replay counters; one instance per buyer history."""

    state: str = "normal"
    normal_window: list[str] = field(default_factory=list)
    accept_run: int = 0
    tightened_rejects: int = 0
    switches: int = 0
    last_switch_code: str | None = None
    last_trigger: str = "initial normal inspection"

    def judge(self, lot: LotResult) -> tuple[str, str, str]:
        """Advance one lot; return (state_before, state_after, trigger)."""
        before = self.state
        trigger = ""
        if self.state == "discontinued":
            trigger = "discontinued: lot judged after inspection stopped"
        elif self.state == "reduced":
            if lot.result == "reject":
                self.state = "normal"
                self.normal_window = []
                self.accept_run = 0
                trigger = "rejected lot under reduced inspection returns to normal"
            else:
                trigger = "accepted under reduced inspection"
        elif self.state == "tightened":
            if lot.result == "accept":
                self.accept_run += 1
                if self.accept_run >= 5:
                    self.state = "normal"
                    self.normal_window = []
                    self.accept_run = 0
                    self.tightened_rejects = 0
                    trigger = "five consecutive accepted lots restore normal"
                else:
                    trigger = f"accepted under tightened ({self.accept_run} of 5)"
            else:
                self.accept_run = 0
                self.tightened_rejects += 1
                if self.tightened_rejects >= 5:
                    self.state = "discontinued"
                    trigger = "five cumulative rejects while tightened: discontinued"
                else:
                    trigger = f"rejected under tightened ({self.tightened_rejects} of 5)"
        else:  # normal
            self.normal_window = [*self.normal_window[-4:], lot.result]
            self.accept_run = self.accept_run + 1 if lot.result == "accept" else 0
            if self.normal_window.count("reject") >= 2:
                self.state = "tightened"
                self.accept_run = 0
                self.tightened_rejects = 0
                trigger = "two of five consecutive lots rejected: tightened"
            elif self.accept_run >= 10:
                self.state = "reduced"
                self.accept_run = 0
                trigger = "ten consecutive accepted lots: reduced"
            else:
                trigger = f"judged in normal, accept run {self.accept_run}"
        if self.state != before:
            self.switches += 1
            self.last_switch_code = lot.code
            self.last_trigger = trigger
        return before, self.state, trigger


def _buyer_lots(session: Session) -> dict[str, list[LotResult]]:
    """Closed final/pre-shipment lots grouped by buyer, one query."""
    _buyer_lots_rows = session.fetchall(
        declared_sql(
            "SELECT b.code AS buyer, i.code, po.code AS po, i.inspected_date, i.result"
            " FROM inspections i"
            " JOIN purchase_orders po ON po.id = i.po_id",
            rt.ORDER_BUYER_JOIN,
            " WHERE i.kind IN ('final', 'pre_shipment') AND i.status = 'closed'"
            " ORDER BY b.code, i.inspected_date, i.id",
        )
    )
    grouped: dict[str, list[LotResult]] = {}
    for row in _buyer_lots_rows:
        lot = LotResult(
            code=str(row["code"]),
            po=str(row["po"]),
            inspected_date=str(row["inspected_date"] or ""),
            result=str(row["result"]),
        )
        grouped.setdefault(str(row["buyer"]), []).append(lot)
    return grouped


def _replay(lots: list[LotResult]) -> SwitchingReplay:
    replay = SwitchingReplay()
    for lot in lots:
        replay.judge(lot)
    return replay


def switching_board(session: Session, *, as_of: date) -> BoardResult:
    """Current AQL switching state per buyer, replayed from lot history."""
    grouped = _buyer_lots(session)
    switching_board_rows: list[Payload] = []
    by_state = dict.fromkeys(STATES, 0)
    for buyer in sorted(grouped):
        switching_board_lots = [
            lot for lot in grouped[buyer] if lot.inspected_date <= as_of.isoformat()
        ]
        if not switching_board_lots:
            continue
        replay = _replay(switching_board_lots)
        by_state[replay.state] += 1
        switching_board_rows.append(
            {
                "buyer": buyer,
                "state": replay.state,
                "lots_judged": len(switching_board_lots),
                "accepted": sum(1 for lot in switching_board_lots if lot.result == "accept"),
                "rejected": sum(1 for lot in switching_board_lots if lot.result == "reject"),
                "switches": replay.switches,
                "last_switch_lot": replay.last_switch_code,
                "last_trigger": replay.last_trigger,
            }
        )
    if by_state["discontinued"]:
        switching_board_verdict = "discontinued_present"
    elif by_state["tightened"]:
        switching_board_verdict = "tightened_present"
    elif switching_board_rows:
        switching_board_verdict = "normal_or_reduced"
    else:
        switching_board_verdict = "no_history"
    return board_payload(
        as_of,
        switching_board_rows,
        switching_board_verdict,
        buyers=len(switching_board_rows),
        by_state=by_state,
    )


def buyer_switching(session: Session, buyer_id: int, *, as_of: date) -> BoardResult:
    """One buyer's switching replay, lot by lot with every trigger."""
    switching_buyer = fetch_record(session, "buyer", buyer_id)
    buyer_switching_lots = [
        lot
        for lot in _buyer_lots(session).get(str(switching_buyer["code"]), [])
        if lot.inspected_date <= as_of.isoformat()
    ]
    replay = SwitchingReplay()
    trace: list[Payload] = []
    for lot in buyer_switching_lots:
        before, after, trigger = replay.judge(lot)
        trace.append(
            {
                "lot": lot.code,
                "po": lot.po,
                "inspected_date": lot.inspected_date,
                "result": lot.result,
                "state_before": before,
                "state_after": after,
                "trigger": trigger,
            }
        )
    return replay.state, dated_payload(
        as_of,
        buyer=switching_buyer["code"],
        state=replay.state,
        lots_judged=len(buyer_switching_lots),
        switches=replay.switches,
        last_switch_lot=replay.last_switch_code,
        last_trigger=replay.last_trigger,
        rows=trace,
    )


def rectifying_plan(session: Session, po_id: int, *, defect_rate_pct: str = "2.5") -> BoardResult:
    """Average total inspection and outgoing quality for one order's lot.

    Uses the order's latest final/pre-shipment inspection plan (lot,
    sample and accept numbers as opened). At the stated true defect
    rate, rejected lots are screened 100 percent and defectives
    replaced, so outgoing quality is the accepted-lot defect rate
    diluted by the uninspected remainder.
    """
    rate_pct = v.decimal_range(defect_rate_pct, "defect_rate_pct", "0", "100", allow_zero=True)
    plan_order = fetch_record(session, "purchase-order", po_id)
    rectifying_row = session.fetchone(
        "SELECT code, kind, lot_size, sample_size, accept_no, status, result"
        " FROM inspections WHERE po_id = :po_id AND kind IN ('final', 'pre_shipment')"
        " ORDER BY id DESC LIMIT 1",
        {"po_id": po_id},
    )
    if rectifying_row is None:
        refuse(
            "no_final_inspection",
            f"purchase order {plan_order['code']} has no final or pre-shipment inspection plan",
            po=str(plan_order["code"]),
        )
    lot_size = row_int(rectifying_row, "lot_size")
    sample_size = row_int(rectifying_row, "sample_size")
    accept_no = row_int(rectifying_row, "accept_no")
    rectifying_plan_rate = rate_pct / Decimal(100)
    pa = poisson_acceptance(sample_size, accept_no, rectifying_plan_rate)
    ati = Decimal(sample_size) + (1 - pa) * Decimal(lot_size - sample_size)
    aoq_pct = pa * rate_pct * Decimal(lot_size - sample_size) / Decimal(lot_size)
    escaped = aoq_pct * Decimal(lot_size) / Decimal(100)
    if ati > Decimal(lot_size) * Decimal("0.8"):
        rectifying_plan_verdict = "screening_heavy"
    elif pa < Decimal("0.9"):
        rectifying_plan_verdict = "rectifying"
    else:
        rectifying_plan_verdict = "sampling_light"
    return rectifying_plan_verdict, {
        "po": plan_order["code"],
        "inspection": rectifying_row["code"],
        "kind": rectifying_row["kind"],
        "lot_size": lot_size,
        "sample_size": sample_size,
        "accept_no": accept_no,
        "defect_rate_pct": str(v.quantize(rate_pct)),
        "acceptance_probability": str(v.quantize(pa, "0.0001")),
        "average_total_inspection": str(v.quantize(ati, "0.01")),
        "aoq_pct": str(v.quantize(aoq_pct, "0.0001")),
        "expected_escaped_defectives": str(v.quantize(escaped, "0.01")),
    }
