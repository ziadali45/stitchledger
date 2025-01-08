"""Roll-end optimisation, reservation continuity and relaxation outcomes.

Seeded optimisation case: free rolls 62/55/45/40m, lay 100m. Exact
subset 55+45 leaves nothing; largest-first greedy 62+55 leaves 17m.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import Cli, inspect_roll_ok

from stitchledger.domain_continuity import choose_rolls


def rolls(*pairs: tuple[str, str]) -> list[tuple[str, Decimal]]:
    return [(rolls_code, Decimal(metres)) for rolls_code, metres in pairs]


def test_choose_rolls_exact_beats_greedy() -> None:
    chosen, method = choose_rolls(
        rolls(("R-A", "62"), ("R-B", "55"), ("R-C", "45"), ("R-D", "40")), Decimal(100)
    )
    assert method == "exact_subset"
    assert [choose_rolls_code for choose_rolls_code, _ in chosen] == ["R-B", "R-C"]
    assert sum(metres for _, metres in chosen) == Decimal(100)


def test_choose_rolls_tie_breaks_to_fewer_rolls() -> None:
    chosen, _ = choose_rolls(rolls(("R-A", "100"), ("R-B", "50"), ("R-C", "50")), Decimal(100))
    assert [choose_rolls_code for choose_rolls_code, _ in chosen] == ["R-A"]


def test_choose_rolls_shortfall_returns_all() -> None:
    chosen, method = choose_rolls(rolls(("R-A", "30"), ("R-B", "20")), Decimal(100))
    assert method == "all_available"
    assert [choose_rolls_code for choose_rolls_code, _ in chosen] == ["R-A", "R-B"]


def test_choose_rolls_greedy_beyond_exact_limit() -> None:
    candidates = [(f"R-{index:02d}", Decimal(10)) for index in range(25)]
    chosen, method = choose_rolls(candidates, Decimal(95))
    assert method == "greedy_largest_first"
    assert len(chosen) == 10
    assert sum(metres for _, metres in chosen) == Decimal(100)


def test_choose_rolls_fractional_metres() -> None:
    chosen, _ = choose_rolls(
        rolls(("R-A", "33.5"), ("R-B", "33.5"), ("R-C", "33.5"), ("R-D", "99")), Decimal("100.5")
    )
    assert [choose_rolls_code for choose_rolls_code, _ in chosen] == ["R-A", "R-B", "R-C"]


def make_roll(
    factory: Cli, code: str, metres: str, shade: str = "S1", received: str = "2026-01-10"
) -> None:
    factory.create(
        "fabric-roll", code, colour="navy", shade_lot=shade, length_m=metres, received_date=received
    )
    inspect_roll_ok(factory, code, metres)


def test_roll_end_plan_exact(factory: Cli) -> None:
    make_roll(factory, "R-A", "62")
    make_roll(factory, "R-B", "55")
    make_roll(factory, "R-C", "45")
    make_roll(factory, "R-D", "40")
    roll_end_payload = factory.ok(
        "fabric roll-end-plan", fabric_code="FAB-1", colour="navy", shade_lot="S1", required_m="100"
    )
    assert roll_end_payload["verdict"] == "covered"
    assert roll_end_payload["method"] == "exact_subset"
    assert roll_end_payload["candidate_rolls"] == 4
    assert roll_end_payload["free_m"] == "202"
    assert [row["roll"] for row in roll_end_payload["rolls"]] == ["R-B", "R-C"]
    assert roll_end_payload["selected_m"] == "100"
    assert roll_end_payload["leftover_m"] == "0"
    assert roll_end_payload["greedy_leftover_m"] == "17"
    assert roll_end_payload["saving_vs_greedy_m"] == "17"
    assert roll_end_payload["shortfall_m"] == "0"


def test_roll_end_plan_shortfall_and_lot_isolation(factory: Cli) -> None:
    make_roll(factory, "R-A", "60")
    make_roll(factory, "R-E", "500", shade="S2")
    roll_end_payload = factory.negative(
        "fabric roll-end-plan", fabric_code="FAB-1", colour="navy", shade_lot="S1", required_m="100"
    )
    # The 500m S2 roll must not cover an S1 lay: shade continuity is
    # the point of the plan, so the shortfall is stated exactly.
    assert roll_end_payload["verdict"] == "shortfall"
    assert roll_end_payload["candidate_rolls"] == 1
    assert roll_end_payload["selected_m"] == "60"
    assert roll_end_payload["shortfall_m"] == "40"


def test_roll_end_plan_held_metres_not_free(factory: Cli) -> None:
    make_roll(factory, "R-A", "100")
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-A", metres="70")
    roll_end_payload = factory.negative(
        "fabric roll-end-plan", fabric_code="FAB-1", colour="navy", shade_lot="S1", required_m="50"
    )
    assert roll_end_payload["free_m"] == "30"
    assert roll_end_payload["shortfall_m"] == "20"


def test_roll_end_plan_bad_requirement(factory: Cli) -> None:
    roll_end_payload = factory.unusable(
        "fabric roll-end-plan", fabric_code="FAB-1", colour="navy", shade_lot="S1", required_m="0"
    )
    assert isinstance(roll_end_payload, dict)
    assert roll_end_payload["error"] == "out_of_range"


def test_reservation_continuity_single_then_multi(factory: Cli) -> None:
    reservation_continuity_payload = factory.ok("fabric reservation-continuity")
    assert reservation_continuity_payload["verdict"] == "no_reservations"
    assert reservation_continuity_payload["orders"] == 0
    make_roll(factory, "R-A", "200", shade="S1")
    make_roll(factory, "R-E", "100", shade="S2")
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-A", metres="90")
    factory.ok("reservation create", code="RES-2", po_id="PO-1", roll_id="R-E", metres="10")
    reservation_continuity_payload = factory.ok("fabric reservation-continuity")
    # 90 of 100 held metres in S1 is exactly the 90% threshold: passes.
    assert reservation_continuity_payload["verdict"] == "single_lot_dominant"
    (row,) = reservation_continuity_payload["rows"]
    assert row["po"] == "PO-1"
    assert row["shade_lots"] == 2
    assert row["held_m"] == "100"
    assert row["dominant_lot"] == "S1"
    assert row["dominant_share_pct"] == "90.00"
    assert row["multi_lot"] is False
    factory.ok("reservation create", code="RES-3", po_id="PO-1", roll_id="R-E", metres="10")
    reservation_continuity_payload = factory.negative("fabric reservation-continuity")
    # Now 90 of 110 = 81.82% dominant: flagged before cutting.
    assert reservation_continuity_payload["verdict"] == "multi_lot_present"
    assert reservation_continuity_payload["multi_lot_orders"] == 1
    (row,) = reservation_continuity_payload["rows"]
    assert row["dominant_share_pct"] == "81.82"
    assert row["multi_lot"] is True
    assert [(lot["shade_lot"], lot["metres"]) for lot in row["lots"]] == [
        ("S1", "90"),
        ("S2", "20"),
    ]


def test_reservation_continuity_threshold_parameter(factory: Cli) -> None:
    make_roll(factory, "R-A", "200", shade="S1")
    make_roll(factory, "R-E", "100", shade="S2")
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-A", metres="80")
    factory.ok("reservation create", code="RES-2", po_id="PO-1", roll_id="R-E", metres="20")
    reservation_continuity_payload = factory.negative("fabric reservation-continuity")
    assert reservation_continuity_payload["verdict"] == "multi_lot_present"
    relaxed = factory.ok("fabric reservation-continuity", min_dominant_bp=7500)
    assert relaxed["verdict"] == "single_lot_dominant"
    assert relaxed["min_dominant_bp"] == 7500


def test_relaxation_board(factory: Cli) -> None:
    # Seeded R-1: received 2026-01-10, 1500m, still 'received' status.
    factory.create(
        "fabric-roll",
        "R-NEW",
        colour="navy",
        shade_lot="S1",
        length_m="100",
        received_date="2026-03-30",
    )
    factory.create("fabric-roll", code="R-UNDATED", colour="navy", shade_lot="S1", length_m="50")
    relaxation_board_payload = factory.negative("fabric relaxation-board", as_of="2026-03-31")
    assert relaxation_board_payload["verdict"] == "relaxing_present"
    assert relaxation_board_payload["ready_rolls"] == 1
    assert relaxation_board_payload["ready_m"] == "1500"
    assert relaxation_board_payload["relaxing_rolls"] == 1
    assert relaxation_board_payload["relaxing_m"] == "100"
    assert relaxation_board_payload["undated_rolls"] == 1
    assert [(row["code"], row["age_days"]) for row in relaxation_board_payload["rows"]] == [
        ("R-NEW", 1),
        ("R-UNDATED", None),
    ]
    later = factory.ok("fabric relaxation-board", as_of="2026-04-02")
    assert later["verdict"] == "ready"
    assert later["ready_rolls"] == 2
    assert later["relaxing_rolls"] == 0


@pytest.mark.parametrize("days", [-1, 31])
def test_relaxation_board_bad_window(factory: Cli, days: int) -> None:
    relaxation_board_payload = factory.unusable(
        "fabric relaxation-board", as_of="2026-03-31", relaxation_days=days
    )
    assert isinstance(relaxation_board_payload, dict)
    assert relaxation_board_payload["error"] == "out_of_range"


def test_continuity_reports(factory: Cli) -> None:
    make_roll(factory, "R-A", "200", shade="S1", received="2026-03-28")
    make_roll(factory, "R-E", "100", shade="S2", received="2026-03-28")
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-A", metres="90")
    factory.ok("reservation create", code="RES-2", po_id="PO-1", roll_id="R-E", metres="10")
    free = factory.ok("report run", name="free-metres-by-lot", as_of="2026-03-31")
    assert [
        (
            continuity_reports_row["shade_lot"],
            continuity_reports_row["rolls"],
            continuity_reports_row["inspected_m"],
            continuity_reports_row["held_m"],
            continuity_reports_row["free_m"],
        )
        for continuity_reports_row in free["rows"]
    ] == [("S1", 1, "200.000", "90.000", "110.000"), ("S2", 1, "100.000", "10.000", "90.000")]
    held = factory.ok("report run", name="held-metres-by-order-lot", as_of="2026-03-31")
    assert [
        (
            continuity_reports_row["po"],
            continuity_reports_row["shade_lot"],
            continuity_reports_row["held_m"],
        )
        for continuity_reports_row in held["rows"]
    ] == [("PO-1", "S1", "90.000"), ("PO-1", "S2", "10.000")]
    recent = factory.ok("report run", name="rolls-received-recently", as_of="2026-03-31")
    (continuity_reports_row,) = recent["rows"]
    assert continuity_reports_row["fabric_code"] == "FAB-1"
    assert continuity_reports_row["rolls"] == 2
    assert continuity_reports_row["metres"] == "300.000"
    assert continuity_reports_row["latest_received"] == "2026-03-28"
