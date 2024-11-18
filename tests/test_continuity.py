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
    return [(code, Decimal(metres)) for code, metres in pairs]


def test_choose_rolls_exact_beats_greedy() -> None:
    chosen, method = choose_rolls(
        rolls(("R-A", "62"), ("R-B", "55"), ("R-C", "45"), ("R-D", "40")), Decimal(100)
    )
    assert method == "exact_subset"
    assert [code for code, _ in chosen] == ["R-B", "R-C"]
    assert sum(metres for _, metres in chosen) == Decimal(100)


def test_choose_rolls_tie_breaks_to_fewer_rolls() -> None:
    chosen, _ = choose_rolls(rolls(("R-A", "100"), ("R-B", "50"), ("R-C", "50")), Decimal(100))
    assert [code for code, _ in chosen] == ["R-A"]


def test_choose_rolls_shortfall_returns_all() -> None:
    chosen, method = choose_rolls(rolls(("R-A", "30"), ("R-B", "20")), Decimal(100))
    assert method == "all_available"
    assert [code for code, _ in chosen] == ["R-A", "R-B"]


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
    assert [code for code, _ in chosen] == ["R-A", "R-B", "R-C"]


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
    payload = factory.ok(
        "fabric roll-end-plan", fabric_code="FAB-1", colour="navy", shade_lot="S1", required_m="100"
    )
    assert payload["verdict"] == "covered"
    assert payload["method"] == "exact_subset"
    assert payload["candidate_rolls"] == 4
    assert payload["free_m"] == "202.0"
    assert [row["roll"] for row in payload["rolls"]] == ["R-B", "R-C"]
    assert payload["selected_m"] == "100.0"
    assert payload["leftover_m"] == "0.0"
    assert payload["greedy_leftover_m"] == "17.0"
    assert payload["saving_vs_greedy_m"] == "17.0"
    assert payload["shortfall_m"] == "0"


def test_roll_end_plan_shortfall_and_lot_isolation(factory: Cli) -> None:
    make_roll(factory, "R-A", "60")
    make_roll(factory, "R-E", "500", shade="S2")
    payload = factory.negative(
        "fabric roll-end-plan", fabric_code="FAB-1", colour="navy", shade_lot="S1", required_m="100"
    )
    # The 500m S2 roll must not cover an S1 lay: shade continuity is
    # the point of the plan, so the shortfall is stated exactly.
    assert payload["verdict"] == "shortfall"
    assert payload["candidate_rolls"] == 1
    assert payload["selected_m"] == "60.0"
    assert payload["shortfall_m"] == "40.0"


def test_roll_end_plan_held_metres_not_free(factory: Cli) -> None:
    make_roll(factory, "R-A", "100")
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-A", metres="70")
    payload = factory.negative(
        "fabric roll-end-plan", fabric_code="FAB-1", colour="navy", shade_lot="S1", required_m="50"
    )
    assert payload["free_m"] == "30.0"
    assert payload["shortfall_m"] == "20.0"


def test_roll_end_plan_bad_requirement(factory: Cli) -> None:
    payload = factory.unusable(
        "fabric roll-end-plan", fabric_code="FAB-1", colour="navy", shade_lot="S1", required_m="0"
    )
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"


def test_reservation_continuity_single_then_multi(factory: Cli) -> None:
    payload = factory.ok("fabric reservation-continuity")
    assert payload["verdict"] == "no_reservations"
    assert payload["orders"] == 0
    make_roll(factory, "R-A", "200", shade="S1")
    make_roll(factory, "R-E", "100", shade="S2")
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-A", metres="90")
    factory.ok("reservation create", code="RES-2", po_id="PO-1", roll_id="R-E", metres="10")
    payload = factory.ok("fabric reservation-continuity")
    # 90 of 100 held metres in S1 is exactly the 90% threshold: passes.
    assert payload["verdict"] == "single_lot_dominant"
    (row,) = payload["rows"]
    assert row["po"] == "PO-1"
    assert row["shade_lots"] == 2
    assert row["held_m"] == "100.0"
    assert row["dominant_lot"] == "S1"
    assert row["dominant_share_pct"] == "90.00"
    assert row["multi_lot"] is False
    factory.ok("reservation create", code="RES-3", po_id="PO-1", roll_id="R-E", metres="10")
    payload = factory.negative("fabric reservation-continuity")
    # Now 90 of 110 = 81.82% dominant: flagged before cutting.
    assert payload["verdict"] == "multi_lot_present"
    assert payload["multi_lot_orders"] == 1
    (row,) = payload["rows"]
    assert row["dominant_share_pct"] == "81.82"
    assert row["multi_lot"] is True
    assert [(lot["shade_lot"], lot["metres"]) for lot in row["lots"]] == [
        ("S1", "90.0"),
        ("S2", "20.0"),
    ]


def test_reservation_continuity_threshold_parameter(factory: Cli) -> None:
    make_roll(factory, "R-A", "200", shade="S1")
    make_roll(factory, "R-E", "100", shade="S2")
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-A", metres="80")
    factory.ok("reservation create", code="RES-2", po_id="PO-1", roll_id="R-E", metres="20")
    payload = factory.negative("fabric reservation-continuity")
    assert payload["verdict"] == "multi_lot_present"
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
    payload = factory.negative("fabric relaxation-board", as_of="2026-03-31")
    assert payload["verdict"] == "relaxing_present"
    assert payload["ready_rolls"] == 1
    assert payload["ready_m"] == "1500"
    assert payload["relaxing_rolls"] == 1
    assert payload["relaxing_m"] == "100"
    assert payload["undated_rolls"] == 1
    assert [(row["code"], row["age_days"]) for row in payload["rows"]] == [
        ("R-NEW", 1),
        ("R-UNDATED", None),
    ]
    later = factory.ok("fabric relaxation-board", as_of="2026-04-02")
    assert later["verdict"] == "ready"
    assert later["ready_rolls"] == 2
    assert later["relaxing_rolls"] == 0


@pytest.mark.parametrize("days", [-1, 31])
def test_relaxation_board_bad_window(factory: Cli, days: int) -> None:
    payload = factory.unusable("fabric relaxation-board", as_of="2026-03-31", relaxation_days=days)
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"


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
    ] == [("S1", 1, 200.0, 90.0, 110.0), ("S2", 1, 100.0, 10.0, 90.0)]
    held = factory.ok("report run", name="held-metres-by-order-lot", as_of="2026-03-31")
    assert [
        (
            continuity_reports_row["po"],
            continuity_reports_row["shade_lot"],
            continuity_reports_row["held_m"],
        )
        for continuity_reports_row in held["rows"]
    ] == [("PO-1", "S1", 90.0), ("PO-1", "S2", 10.0)]
    recent = factory.ok("report run", name="rolls-received-recently", as_of="2026-03-31")
    (continuity_reports_row,) = recent["rows"]
    assert continuity_reports_row["fabric_code"] == "FAB-1"
    assert continuity_reports_row["rolls"] == 2
    assert continuity_reports_row["metres"] == 300.0
    assert continuity_reports_row["latest_received"] == "2026-03-28"
