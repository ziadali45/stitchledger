"""AQL switching replay and rectifying plan outcomes.

Seeded plan arithmetic: lot 1000 at AQL 2.5 samples 80, accepts at
7 defects, rejects at 8. The judge helper closes final inspections
with 3 defects (accept) or 9 defects (reject) on successive dates.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from tests.conftest import Cli, close, open_final

from stitchledger.domain_switching import LotResult, SwitchingReplay


def replay(sequence: str) -> SwitchingReplay:
    state = SwitchingReplay()
    for index, mark in enumerate(sequence):
        state.judge(
            LotResult(
                code=f"INS-{index}",
                po="PO-1",
                inspected_date="2026-03-20",
                result="accept" if mark == "A" else "reject",
            )
        )
    return state


@pytest.mark.parametrize(
    ("sequence", "expected_state", "expected_switches"),
    [
        ("", "normal", 0),
        ("A", "normal", 0),
        ("R", "normal", 0),
        ("RAR", "tightened", 1),
        ("RR", "tightened", 1),
        # Rejects five apart never share a five-lot window.
        ("RAAAAR", "normal", 0),
        ("RAAAARR", "tightened", 1),
        # Tightened recovery needs the full five-accept run.
        ("RRAAAA", "tightened", 1),
        ("RRAAAAA", "normal", 2),
        # A reject inside tightened resets the accept run.
        ("RRAAAARAAAA", "tightened", 1),
        ("RRAAAARAAAAA", "normal", 2),
        # Five cumulative rejects while tightened discontinue.
        ("RRRRRR", "tightened", 1),
        ("RRRRRRR", "discontinued", 2),
        ("RRRRRRRAA", "discontinued", 2),
        # Ten consecutive accepts earn reduced; a reject revokes it.
        ("AAAAAAAAA", "normal", 0),
        ("AAAAAAAAAA", "reduced", 1),
        ("AAAAAAAAAAA", "reduced", 1),
        ("AAAAAAAAAAR", "normal", 2),
        # After revocation the accept run restarts from zero.
        ("AAAAAAAAAARAAAAAAAAA", "normal", 2),
        ("AAAAAAAAAARAAAAAAAAAA", "reduced", 3),
    ],
)
def test_switching_replay_sequences(
    sequence: str, expected_state: str, expected_switches: int
) -> None:
    state = replay(sequence)
    assert state.state == expected_state, sequence
    assert state.switches == expected_switches, sequence


def test_switching_triggers_name_the_rule() -> None:
    assert "two of five" in replay("RAR").last_trigger
    assert "five consecutive accepted" in replay("RRAAAAA").last_trigger
    assert "discontinued" in replay("RRRRRRR").last_trigger
    assert "ten consecutive accepted" in replay("AAAAAAAAAA").last_trigger
    assert "reduced" in replay("AAAAAAAAAAR").last_trigger


def judge(factory: Cli, sequence: str, *, po: str = "PO-1", start: int = 0) -> None:
    """Close final inspections for one order in A/R sequence order."""
    for offset, mark in enumerate(sequence):
        judge_code = f"INS-{po}-{start + offset}"
        factory.ok(
            "inspection create", code=judge_code, po_id=po, kind="final", lot_size=1000, aql="2.5"
        )
        day = date(2026, 3, 2) + timedelta(days=start + offset)
        close(factory, judge_code, 3 if mark == "A" else 9, date=day.isoformat())


def test_board_no_history(factory: Cli) -> None:
    board_no_payload = factory.ok("quality switching-board", as_of="2026-04-01")
    assert board_no_payload["verdict"] == "no_history"
    assert board_no_payload["buyers"] == 0
    assert board_no_payload["rows"] == []
    assert board_no_payload["by_state"] == {
        "normal": 0,
        "tightened": 0,
        "reduced": 0,
        "discontinued": 0,
    }


def test_board_tightened_buyer(factory: Cli) -> None:
    judge(factory, "RAR")
    board_tightened_payload = factory.negative("quality switching-board", as_of="2026-04-01")
    assert board_tightened_payload["verdict"] == "tightened_present"
    assert board_tightened_payload["by_state"]["tightened"] == 1
    (board_tightened_row,) = board_tightened_payload["rows"]
    assert board_tightened_row["buyer"] == "B-01"
    assert board_tightened_row["state"] == "tightened"
    assert board_tightened_row["lots_judged"] == 3
    assert board_tightened_row["accepted"] == 1
    assert board_tightened_row["rejected"] == 2
    assert board_tightened_row["switches"] == 1
    assert board_tightened_row["last_switch_lot"] == "INS-PO-1-2"


def test_board_as_of_excludes_later_lots(factory: Cli) -> None:
    judge(factory, "RAR")
    # Lots land 2026-03-02..04; as of 2026-03-03 only R,A judged.
    board_as_payload = factory.ok("quality switching-board", as_of="2026-03-03")
    assert board_as_payload["verdict"] == "normal_or_reduced"
    (board_as_row,) = board_as_payload["rows"]
    assert board_as_row["lots_judged"] == 2
    assert board_as_row["state"] == "normal"


def test_board_two_buyers_independent_states(factory: Cli) -> None:
    factory.create("buyer", code="B-02", name="Southwind", country="FR")
    factory.create("purchase-order", code="PO-2", buyer_id="B-02", quantity=500)
    judge(factory, "AAAAAAAAAA")
    judge(factory, "RR", po="PO-2")
    board_two_payload = factory.negative("quality switching-board", as_of="2026-04-01")
    assert board_two_payload["buyers"] == 2
    assert board_two_payload["by_state"]["reduced"] == 1
    assert board_two_payload["by_state"]["tightened"] == 1
    states = {row["buyer"]: row["state"] for row in board_two_payload["rows"]}
    assert states == {"B-01": "reduced", "B-02": "tightened"}


def test_buyer_switching_trace(factory: Cli) -> None:
    judge(factory, "RRAAAAA")
    buyer_switching_payload = factory.ok("buyer switching", key="B-01", as_of="2026-04-01")
    assert buyer_switching_payload["buyer"] == "B-01"
    assert buyer_switching_payload["state"] == "normal"
    assert buyer_switching_payload["verdict"] == "normal"
    assert buyer_switching_payload["lots_judged"] == 7
    assert buyer_switching_payload["switches"] == 2
    trace = [
        (row["result"], row["state_before"], row["state_after"])
        for row in buyer_switching_payload["rows"]
    ]
    assert trace == [
        ("reject", "normal", "normal"),
        ("reject", "normal", "tightened"),
        ("accept", "tightened", "tightened"),
        ("accept", "tightened", "tightened"),
        ("accept", "tightened", "tightened"),
        ("accept", "tightened", "tightened"),
        ("accept", "tightened", "normal"),
    ]
    assert "five consecutive" in buyer_switching_payload["rows"][-1]["trigger"]


def test_buyer_switching_discontinued_is_negative(factory: Cli) -> None:
    judge(factory, "RRRRRRR")
    buyer_switching_payload = factory.negative("buyer switching", key="B-01", as_of="2026-04-01")
    assert buyer_switching_payload["state"] == "discontinued"
    assert buyer_switching_payload["verdict"] == "discontinued"
    board = factory.negative("quality switching-board", as_of="2026-04-01")
    assert board["verdict"] == "discontinued_present"


def test_buyer_switching_unknown_buyer(factory: Cli) -> None:
    buyer_switching_payload = factory.refused("buyer switching", key="B-99", as_of="2026-04-01")
    assert buyer_switching_payload["error"] == "missing_reference"


def test_rectifying_plan_at_aql_rate(factory: Cli) -> None:
    open_final(factory, "INS-1")
    rectifying_plan_payload = factory.ok(
        "purchase-order rectifying-plan", key="PO-1", defect_rate_pct="2.5"
    )
    assert rectifying_plan_payload["inspection"] == "INS-1"
    assert rectifying_plan_payload["lot_size"] == 1000
    assert rectifying_plan_payload["sample_size"] == 80
    assert rectifying_plan_payload["accept_no"] == 7
    # Poisson lambda 80 * 0.025 = 2; P(X <= 7) = 0.9989.
    assert rectifying_plan_payload["acceptance_probability"] == "0.9989"
    assert rectifying_plan_payload["average_total_inspection"] == "81.01"
    assert rectifying_plan_payload["aoq_pct"] == "2.2975"
    assert rectifying_plan_payload["expected_escaped_defectives"] == "22.97"
    assert rectifying_plan_payload["verdict"] == "sampling_light"


def test_rectifying_plan_at_high_rate(factory: Cli) -> None:
    open_final(factory, "INS-1")
    rectifying_plan_payload = factory.ok(
        "purchase-order rectifying-plan", key="PO-1", defect_rate_pct="10"
    )
    # Lambda 8; P(X <= 7) = 0.4530, so most lots get screened.
    assert rectifying_plan_payload["acceptance_probability"] == "0.4530"
    assert rectifying_plan_payload["average_total_inspection"] == "583.28"
    assert rectifying_plan_payload["aoq_pct"] == "4.1672"
    assert rectifying_plan_payload["expected_escaped_defectives"] == "41.67"
    assert rectifying_plan_payload["verdict"] == "rectifying"


def test_rectifying_plan_screening_heavy_is_negative(factory: Cli) -> None:
    open_final(factory, "INS-1")
    rectifying_plan_payload = factory.negative(
        "purchase-order rectifying-plan", key="PO-1", defect_rate_pct="20"
    )
    assert rectifying_plan_payload["average_total_inspection"] == "990.80"
    assert rectifying_plan_payload["verdict"] == "screening_heavy"


def test_rectifying_plan_without_inspection_refused(factory: Cli) -> None:
    rectifying_plan_payload = factory.refused("purchase-order rectifying-plan", key="PO-1")
    assert rectifying_plan_payload["error"] == "no_final_inspection"


def test_rectifying_plan_rate_out_of_range(factory: Cli) -> None:
    open_final(factory, "INS-1")
    rectifying_plan_payload = factory.unusable(
        "purchase-order rectifying-plan", key="PO-1", defect_rate_pct="101"
    )
    assert isinstance(rectifying_plan_payload, dict)
    assert rectifying_plan_payload["error"] == "out_of_range"


def test_inspection_outcome_reports(factory: Cli) -> None:
    judge(factory, "AAR")
    outcomes = factory.ok("report run", name="inspection-outcomes-by-buyer", as_of="2026-04-01")
    (inspection_outcome_row,) = outcomes["rows"]
    assert inspection_outcome_row["buyer"] == "B-01"
    assert inspection_outcome_row["lots"] == 3
    assert inspection_outcome_row["accepted"] == 2
    assert inspection_outcome_row["rejected"] == 1
    assert inspection_outcome_row["reject_pct"] == 33.33
    monthly = factory.ok("report run", name="final-inspection-monthly", as_of="2026-04-01")
    (month,) = monthly["rows"]
    assert month["month"] == "2026-03"
    assert month["lots"] == 3
    assert month["accepted"] == 2
    # Two accepts at 3 defects and one reject at 9; samples of 80.
    assert month["defects"] == 15
    assert month["sampled"] == 240


def test_open_inspections_ageing_report(factory: Cli) -> None:
    open_final(factory, "INS-OPEN")
    open_inspections_payload = factory.ok(
        "report run", name="open-inspections-ageing", as_of="2026-04-05"
    )
    (open_inspections_row,) = open_inspections_payload["rows"]
    assert open_inspections_row["code"] == "INS-OPEN"
    assert open_inspections_row["po"] == "PO-1"
    assert open_inspections_row["lot_size"] == 1000
    assert open_inspections_row["sample_size"] == 80
    # PO-1 ships 2026-04-01, four days before the as-of date.
    assert open_inspections_row["days_past_ship"] == 4
