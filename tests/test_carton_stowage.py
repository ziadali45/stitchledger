"""Carton stowage plan outcomes on the container-load leaf.

Oracle cases are small enough to solve by hand: first-fit decreasing
packs 60/50/40/30/20kg into two 100kg containers at the capacity
lower bound, while 50/49/48/2/2/2kg under a three-carton slot cap
needs the relocate/swap local search to drop from three containers
to the two an exact pack allows (50+48+2 and 49+2+2).
"""

from __future__ import annotations

import pytest
from tests.conftest import Cli


def make_weighted(factory: Cli, weights: list[str]) -> None:
    for index, weight in enumerate(weights, start=1):
        factory.carton(f"CTN-{index}", quantity=24, gross_weight_kg=weight)


def stowage(payload: dict) -> dict:
    plan = payload["stowage"]
    assert isinstance(plan, dict)
    return plan


def test_stowage_oracle_optimal_and_balanced(factory: Cli) -> None:
    make_weighted(factory, ["60", "50", "40", "30", "20"])
    payload = factory.ok(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", max_payload_kg="100",
    )
    plan = stowage(payload)
    # 200kg over 100kg payload bounds the plan at two containers;
    # first-fit decreasing reaches it with no weight spread.
    assert plan["ffd_containers"] == 2
    assert plan["containers_used"] == 2
    assert plan["lower_bound_containers"] == 2
    assert plan["optimality_gap_containers"] == 0
    assert plan["placed_cartons"] == 5
    assert plan["unplaced_cartons"] == []
    assert plan["mean_weight_utilisation_pct"] == "100.00"
    assert plan["weight_balance"]["spread_kg"] == "0.000"
    loads = sorted(tuple(row["cartons"]) for row in plan["stowage_rows"])
    assert loads == [("CTN-1", "CTN-3"), ("CTN-2", "CTN-4", "CTN-5")]
    assert payload["verdict"] == "planned"


def test_stowage_local_search_empties_a_container(factory: Cli) -> None:
    make_weighted(factory, ["50", "49", "48", "2", "2", "2"])
    payload = factory.ok(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", max_payload_kg="100",
        max_cartons_per_container=3,
    )
    plan = stowage(payload)
    # First-fit decreasing strands the last 2kg carton in a third
    # container; relocate/swap search empties it, then balancing
    # narrows the 100/53 split to 99/54.
    assert plan["ffd_containers"] == 3
    assert plan["containers_used"] == 2
    assert plan["lower_bound_containers"] == 2
    assert plan["optimality_gap_containers"] == 0
    assert plan["placed_cartons"] == 6
    assert plan["weight_balance"]["spread_kg"] == "45.000"
    for row in plan["stowage_rows"]:
        assert row["carton_count"] <= 3
        assert float(row["gross_kg"]) <= 100


def test_stowage_balance_moves_even_the_load(factory: Cli) -> None:
    make_weighted(factory, ["70", "60", "50", "40"])
    payload = factory.ok(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", max_payload_kg="130",
    )
    plan = stowage(payload)
    # First-fit gives 130/90; balance swaps reach 110/110.
    assert plan["containers_used"] == 2
    assert plan["weight_balance"]["heaviest_kg"] == "110.000"
    assert plan["weight_balance"]["lightest_kg"] == "110.000"
    assert plan["weight_balance"]["spread_pct_of_mean"] == "0.00"


def test_stowage_container_cap_names_unplaced(factory: Cli) -> None:
    make_weighted(factory, ["60", "60", "60"])
    payload = factory.negative(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", max_payload_kg="100", max_containers=2,
    )
    plan = stowage(payload)
    assert payload["verdict"] == "unplaced_present"
    assert plan["containers_used"] == 2
    assert plan["placed_cartons"] == 2
    assert plan["unplaced_cartons"] == [
        {"carton": "CTN-3", "reason": "container_cap_reached", "gross_kg": "60.000"}
    ]


def test_stowage_overweight_carton_unplaced_not_refused(factory: Cli) -> None:
    make_weighted(factory, ["150", "10"])
    payload = factory.negative(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", max_payload_kg="100",
    )
    plan = stowage(payload)
    # The average carton fits, so the plan answers and names the one
    # carton no container can take instead of refusing outright.
    assert payload["verdict"] == "unplaced_present"
    assert plan["containers_used"] == 1
    assert plan["unplaced_cartons"] == [
        {"carton": "CTN-1", "reason": "exceeds_payload", "gross_kg": "150.000"}
    ]


def test_stowage_unweighed_carton_placed_by_volume_and_named(factory: Cli) -> None:
    factory.carton("CTN-1", quantity=24, gross_weight_kg="10")
    factory.carton("CTN-2", quantity=24)
    payload = factory.negative(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", max_payload_kg="100",
    )
    plan = stowage(payload)
    assert payload["verdict"] == "unweighed_present"
    assert plan["placed_cartons"] == 2
    assert plan["unweighed_cartons"] == ["CTN-2"]
    assert plan["stowage_rows"][0]["gross_kg"] == "10.000"


@pytest.mark.parametrize(
    "field", ["max_containers", "max_cartons_per_container"]
)
def test_stowage_negative_caps_refused(factory: Cli, field: str) -> None:
    make_weighted(factory, ["10"])
    payload = factory.unusable(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", **{field: -1},
    )
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"


def test_stowage_plan_is_a_pure_read(factory: Cli) -> None:
    make_weighted(factory, ["60", "50", "40"])
    first = factory.ok(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", max_payload_kg="100",
    )
    second = factory.ok(
        "purchase-order container-load-plan",
        key="PO-1", carton_cbm="0.06", max_payload_kg="100",
    )
    assert first == second
