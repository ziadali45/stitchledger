"""Mixed-carton solver, carton weight audit and container load outcomes.

Seeded matrix: navy S250 M500 L250. At 24 pieces per carton the
derived ratio is 1:2:1 (contents 6/12/6); solid-only needs
11+21+11 = 43 cartons, the solver finds 42 with 38 ratio cartons
leaving S22 M44 L22 for 1+2+1 solid cartons.
"""

from __future__ import annotations

import pytest
from tests.conftest import Cli, pack, refused_call

from stitchledger.calc_packing import pack_sizes, ratio_contents


def test_solver_seeded_matrix_exact() -> None:
    plan = pack_sizes({"S": 250, "M": 500, "L": 250}, {"S": 1, "M": 2, "L": 1}, 24)
    assert plan.ratio_cartons == 38
    assert plan.solid_cartons == {"S": 1, "M": 2, "L": 1}
    assert plan.total_cartons == 42
    assert plan.solid_only_cartons == 43
    assert plan.saving == 1
    assert plan.part_cartons == 3
    assert plan.pieces == 1000


def test_solver_perfect_ratio_pack() -> None:
    plan = pack_sizes({"A": 100, "B": 100, "C": 100}, {"A": 1, "B": 1, "C": 1}, 30)
    assert plan.ratio_cartons == 10
    assert plan.solid_cartons == {}
    assert plan.total_cartons == 10
    assert plan.solid_only_cartons == 12
    assert plan.part_cartons == 0


def test_solver_equal_ratio_never_worse_than_solid() -> None:
    plan = pack_sizes({"S": 250, "M": 500, "L": 250}, {"S": 1, "M": 1, "L": 1}, 24)
    assert plan.total_cartons == 43
    assert plan.saving == 0


def test_solver_empty_and_single_size() -> None:
    empty = pack_sizes({"S": 0, "M": 0}, {"S": 1, "M": 1}, 24)
    assert empty.total_cartons == 0
    assert empty.ratio_cartons == 0
    single = pack_sizes({"M": 50}, {"M": 1}, 24)
    assert single.total_cartons == 3
    assert single.part_cartons == 1


def test_ratio_contents_largest_remainder() -> None:
    # 25 pieces at 1:2:1 is exactly 6.25/12.5/6.25; the spare piece
    # goes to M, the largest remainder, and contents sum to 25.
    contents = ratio_contents({"S": 1, "M": 2, "L": 1}, 25)
    assert contents == {"S": 6, "M": 13, "L": 6}
    assert sum(contents.values()) == 25


def test_solver_refusals() -> None:
    error = refused_call(pack_sizes, {"S": 10}, {"S": 0}, 24)
    assert error.code == "bad_ratio"
    error = refused_call(pack_sizes, {"S": 10}, {"S": 1}, 0)
    assert error.code == "out_of_range"
    error = refused_call(pack_sizes, {"S": -1}, {"S": 1}, 24)
    assert error.code == "out_of_range"


def test_mixed_carton_plan_derived_ratio(factory: Cli) -> None:
    mixed_carton_payload = factory.ok(
        "purchase-order mixed-carton-plan", key="PO-1", pieces_per_carton=24
    )
    assert mixed_carton_payload["ratio_source"] == "derived_from_matrix"
    assert mixed_carton_payload["colours"] == 1
    assert mixed_carton_payload["pieces"] == 1000
    assert mixed_carton_payload["total_cartons"] == 42
    assert mixed_carton_payload["solid_only_cartons"] == 43
    assert mixed_carton_payload["cartons_saved"] == 1
    assert mixed_carton_payload["part_cartons"] == 3
    # 1000 pieces in 42 cartons of 24: 1000/1008 = 99.21 percent.
    assert mixed_carton_payload["fill_pct"] == "99.21"
    assert mixed_carton_payload["verdict"] == "saving"
    (mixed_carton_row,) = mixed_carton_payload["rows"]
    assert mixed_carton_row["colour"] == "navy"
    assert mixed_carton_row["sizes"] == {"L": 250, "M": 500, "S": 250}
    assert mixed_carton_row["ratio"] == {"L": 1, "M": 2, "S": 1}
    assert mixed_carton_row["ratio_carton_contents"] == {"L": 6, "M": 12, "S": 6}
    assert mixed_carton_row["ratio_cartons"] == 38
    assert mixed_carton_row["solid_cartons"] == {"L": 1, "M": 2, "S": 1}


def test_mixed_carton_plan_stated_ratio(factory: Cli) -> None:
    mixed_carton_payload = factory.ok(
        "purchase-order mixed-carton-plan",
        key="PO-1",
        pieces_per_carton=24,
        ratio_spec="S:1,M:1,L:1",
    )
    assert mixed_carton_payload["ratio_source"] == "stated"
    assert mixed_carton_payload["total_cartons"] == 43
    assert mixed_carton_payload["cartons_saved"] == 0
    assert mixed_carton_payload["verdict"] == "solid_only_optimal"


def test_mixed_carton_plan_unknown_ratio_size_refused(factory: Cli) -> None:
    mixed_carton_payload = factory.refused(
        "purchase-order mixed-carton-plan", key="PO-1", pieces_per_carton=24, ratio_spec="S:1,XL:1"
    )
    assert mixed_carton_payload["error"] == "ratio_size_unknown"


def test_mixed_carton_plan_second_colour(factory: Cli) -> None:
    factory.create("po-line", colour="black", size="M", quantity=48)
    mixed_carton_payload = factory.ok(
        "purchase-order mixed-carton-plan", key="PO-1", pieces_per_carton=24
    )
    assert mixed_carton_payload["colours"] == 2
    # Black is 48 of one size: exactly two solid cartons, no saving.
    black = next(row for row in mixed_carton_payload["rows"] if row["colour"] == "black")
    assert black["total_cartons"] == 2
    assert black["cartons_saved"] == 0
    assert mixed_carton_payload["total_cartons"] == 44
    assert mixed_carton_payload["pieces"] == 1048


def make_cartons(factory: Cli, count: int, *, quantity: int = 24, gross: str = "10") -> None:
    for index in range(count):
        factory.create(
            "carton",
            f"CTN-{index + 1}",
            colour="navy",
            size_mix="S:M:L 1:2:1",
            quantity=quantity,
            gross_weight_kg=gross,
        )


def test_carton_weight_plan_ok(factory: Cli) -> None:
    make_cartons(factory, 3)
    carton_weight_payload = factory.ok(
        "purchase-order carton-weight-plan", key="PO-1", garment_weight_kg="0.4"
    )
    assert carton_weight_payload["verdict"] == "weights_ok"
    assert carton_weight_payload["cartons"] == 3
    assert carton_weight_payload["pieces"] == 72
    assert carton_weight_payload["total_declared_kg"] == "30.000"
    assert carton_weight_payload["overweight_cartons"] == []
    (row, *_) = carton_weight_payload["rows"]
    # Estimate 24 * 0.4 + 0.5 tare = 10.1; declared 10 is 0.99% off.
    assert row["estimated_kg"] == "10.100"
    assert row["declared_kg"] == "10.000"
    assert row["variance_pct"] == "0.99"
    assert row["state"] == "ok"


def test_carton_weight_plan_overweight(factory: Cli) -> None:
    pack(factory)  # CTN-1: 1000 pieces declared 420kg
    carton_weight_payload = factory.negative(
        "purchase-order carton-weight-plan", key="PO-1", garment_weight_kg="0.4"
    )
    assert carton_weight_payload["verdict"] == "overweight_present"
    assert carton_weight_payload["overweight_cartons"] == ["CTN-1"]
    (carton_weight_row,) = carton_weight_payload["rows"]
    assert carton_weight_row["estimated_kg"] == "400.500"
    assert carton_weight_row["state"] == "overweight"


def test_carton_weight_plan_variance_and_undeclared(factory: Cli) -> None:
    make_cartons(factory, 1, gross="20")
    factory.create("carton", code="CTN-9", colour="navy", size_mix="M", quantity=24)
    carton_weight_payload = factory.negative(
        "purchase-order carton-weight-plan", key="PO-1", garment_weight_kg="0.4"
    )
    assert carton_weight_payload["verdict"] == "variance_present"
    assert carton_weight_payload["variance_cartons"] == ["CTN-1"]
    assert carton_weight_payload["undeclared_cartons"] == ["CTN-9"]
    states = {row["carton"]: row["state"] for row in carton_weight_payload["rows"]}
    assert states == {"CTN-1": "variance", "CTN-9": "undeclared"}


def test_carton_weight_plan_no_cartons_refused(factory: Cli) -> None:
    carton_weight_payload = factory.refused(
        "purchase-order carton-weight-plan", key="PO-1", garment_weight_kg="0.4"
    )
    assert carton_weight_payload["error"] == "no_cartons"


def test_container_load_volume_bound(factory: Cli) -> None:
    make_cartons(factory, 10)
    container_load_payload = factory.ok(
        "purchase-order container-load-plan", key="PO-1", carton_cbm="10"
    )
    # 67cbm container / 10cbm cartons = 6 per container by volume;
    # payload allows 2800, so volume binds: 10 cartons, 2 containers.
    assert container_load_payload["cartons"] == 10
    assert container_load_payload["pieces"] == 240
    assert container_load_payload["gross_kg"] == "100.000"
    assert container_load_payload["cartons_per_container_by_volume"] == 6
    assert container_load_payload["cartons_per_container_by_weight"] == 2800
    assert container_load_payload["limiting_factor"] == "volume"
    assert container_load_payload["containers"] == 2
    assert container_load_payload["last_container_cartons"] == 4
    assert container_load_payload["last_container_fill_pct"] == "66.67"
    assert container_load_payload["total_cbm"] == "100.000"
    assert container_load_payload["verdict"] == "planned"


def test_container_load_weight_bound(factory: Cli) -> None:
    make_cartons(factory, 10)
    container_load_payload = factory.ok(
        "purchase-order container-load-plan", key="PO-1", carton_cbm="0.06", max_payload_kg="50"
    )
    # Average 10kg a carton against 50kg payload: 5 per container.
    assert container_load_payload["cartons_per_container_by_weight"] == 5
    assert container_load_payload["limiting_factor"] == "weight"
    assert container_load_payload["containers"] == 2
    assert container_load_payload["last_container_cartons"] == 5
    assert container_load_payload["last_container_fill_pct"] == "100.00"


def test_container_load_unweighed_negative(factory: Cli) -> None:
    factory.create("carton", code="CTN-1", colour="navy", size_mix="M", quantity=24)
    container_load_payload = factory.negative(
        "purchase-order container-load-plan", key="PO-1", carton_cbm="0.06"
    )
    assert container_load_payload["verdict"] == "unweighed_present"
    assert container_load_payload["unweighed_cartons"] == 1
    assert container_load_payload["containers"] == 1


def test_container_load_no_cartons_refused(factory: Cli) -> None:
    container_load_payload = factory.refused(
        "purchase-order container-load-plan", key="PO-1", carton_cbm="0.06"
    )
    assert container_load_payload["error"] == "no_cartons"


@pytest.mark.parametrize("pieces_per_carton", [0, -1])
def test_mixed_carton_plan_bad_capacity(factory: Cli, pieces_per_carton: int) -> None:
    mixed_carton_payload = factory.unusable(
        "purchase-order mixed-carton-plan", key="PO-1", pieces_per_carton=pieces_per_carton
    )
    assert isinstance(mixed_carton_payload, dict)
    assert mixed_carton_payload["error"] == "out_of_range"


def test_packing_reports(factory: Cli) -> None:
    make_cartons(factory, 10)
    factory.create("carton", code="CTN-99", colour="navy", size_mix="M", quantity=24)
    progress = factory.ok("report run", name="packing-progress-by-order", as_of="2026-04-01")
    (packing_reports_row,) = progress["rows"]
    assert packing_reports_row["po"] == "PO-1"
    assert packing_reports_row["ordered"] == 1000
    assert packing_reports_row["packed"] == 264
    assert packing_reports_row["cartons"] == 11
    assert packing_reports_row["packed_pct"] == 26.4
    outliers = factory.ok("report run", name="carton-weight-outliers", as_of="2026-04-01")
    assert [item["code"] for item in outliers["rows"]] == ["CTN-99"]
    fill = factory.ok("report run", name="carton-fill-by-colour", as_of="2026-04-01")
    (colour,) = fill["rows"]
    assert colour["colour"] == "navy"
    assert colour["cartons"] == 11
    assert colour["pieces"] == 264
    assert colour["pieces_per_carton"] == 24.0
    assert colour["gross_kg"] == "100.000"
