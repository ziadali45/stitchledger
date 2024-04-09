"""Grade chart, matrix allocation and consumption scaling outcomes."""

from __future__ import annotations

import pytest
from tests.conftest import Cli

from stitchledger.domain_grading import allocate_ratio, parse_ratio_spec
from stitchledger.errors import StitchError


def seed_rules(factory: Cli, *, drift_l: bool = False) -> None:
    # Chest 96/100/104 across S/M/L, step 4cm, base M; length flat 70.
    for size, chest in (("S", "96"), ("M", "100"), ("L", "108" if drift_l else "104")):
        factory.ok(
            "grade-rule create",
            style_id="ST-100",
            size=size,
            measurement="chest",
            base_value=chest,
            grade_step="4",
            tolerance="0.5",
        )
        factory.ok(
            "grade-rule create",
            style_id="ST-100",
            size=size,
            measurement="length",
            base_value="70",
            grade_step="1",
            tolerance="2",
        )


def test_grade_chart_consistent(factory: Cli) -> None:
    seed_rules(factory)
    chart = factory.ok("style grade-chart", key="ST-100", base_size="M")
    assert chart["verdict"] == "consistent"
    assert chart["drifted"] == 0
    chest = {row["size"]: row["value"] for row in chart["rows"] if row["measurement"] == "chest"}
    assert chest == {"S": "96.00", "M": "100.00", "L": "104.00"}
    length = {row["size"]: row["value"] for row in chart["rows"] if row["measurement"] == "length"}
    # Stored length is flat 70 but grading derives 69/70/71; tolerance 2 absorbs it.
    assert length == {"S": "69.00", "M": "70.00", "L": "71.00"}


def test_grade_chart_drift_is_negative_answer(factory: Cli) -> None:
    seed_rules(factory, drift_l=True)
    code, payload, _ = factory.run("style grade-chart", key="ST-100", base_size="M")
    assert code == 1
    assert payload["verdict"] == "drift"
    assert payload["drifted"] == 1
    drifted = [row for row in payload["rows"] if not row["within_tolerance"]]
    assert drifted[0]["size"] == "L"
    assert drifted[0]["drift"] == "4.00"


def test_grade_chart_refusals(factory: Cli) -> None:
    refused = factory.refused("style grade-chart", key="ST-100")
    assert refused["error"] == "no_grade_rules"
    seed_rules(factory)
    refused = factory.refused("style grade-chart", key="ST-100", base_size="XXL")
    assert refused["error"] == "base_size_missing"
    assert refused["details"]["sizes"] == ["S", "M", "L"]


def test_consumption_scales_with_chest(factory: Cli) -> None:
    seed_rules(factory)
    result = factory.ok(
        "style consumption-by-size", key="ST-100", base_size="M", base_consumption="1.20"
    )
    rows = {row["size"]: row for row in result["rows"]}
    assert rows["M"]["consumption"] == "1.2000"
    assert rows["S"]["factor"] == "0.9600"
    assert rows["S"]["consumption"] == "1.1520"
    assert rows["L"]["consumption"] == "1.2480"


def test_consumption_without_chest_rule_refused(factory: Cli) -> None:
    factory.ok(
        "grade-rule create",
        style_id="ST-100",
        size="M",
        measurement="length",
        base_value="70",
        grade_step="1",
    )
    refused = factory.refused(
        "style consumption-by-size", key="ST-100", base_size="M", base_consumption="1.20"
    )
    assert refused["error"] == "no_chest_rule"


@pytest.mark.parametrize(
    ("total", "ratios", "expected"),
    [
        (1000, [1, 2, 1], [250, 500, 250]),
        (100, [1, 1, 1], [34, 33, 33]),
        (10, [2, 3, 5], [2, 3, 5]),
        (7, [1, 1], [4, 3]),
        (5, [0, 1], [0, 5]),
        (0, [1, 2], [0, 0]),
        (999, [3, 5, 7, 11], [115, 192, 269, 423]),
    ],
)
def test_allocate_ratio_exact(total: int, ratios: list[int], expected: list[int]) -> None:
    allocated = allocate_ratio(total, ratios)
    assert allocated == expected
    assert sum(allocated) == total


@pytest.mark.parametrize("ratios", [[], [0, 0], [1, -1]])
def test_allocate_ratio_refusals(ratios: list[int]) -> None:
    with pytest.raises(StitchError) as caught:
        allocate_ratio(10, ratios)
    assert caught.value.code == "bad_ratio"


def test_parse_ratio_spec_refusals() -> None:
    assert parse_ratio_spec("S:1, M:2") == [("S", 1), ("M", 2)]
    for spec in ("S:1,S:2", ":1", "S:x"):
        with pytest.raises(StitchError):
            parse_ratio_spec(spec)


def test_matrix_allocate_new_colour_exact(factory: Cli) -> None:
    # Seeded PO-1 already allocates 1000 to navy; a second colour gets 0
    # available and allocates nothing rather than over-allocating.
    result = factory.ok(
        "purchase-order matrix-allocate", key="PO-1", colour="white", ratios="S:1,M:2,L:1"
    )
    assert result["available"] == 0
    assert result["allocated"] == 0
    assert result["rows"] == []
    check = factory.ok("purchase-order matrix-check", key="PO-1")
    assert check["balanced"] is True


def test_matrix_allocate_replace_resplits_exactly(factory: Cli) -> None:
    refused = factory.refused(
        "purchase-order matrix-allocate", key="PO-1", colour="navy", ratios="S:1,M:1,L:1"
    )
    assert refused["error"] == "matrix_exists"
    result = factory.ok(
        "purchase-order matrix-allocate",
        key="PO-1",
        colour="navy",
        ratios="S:1,M:1,L:1",
        replace=True,
    )
    quantities = {row["size"]: row["quantity"] for row in result["rows"]}
    assert quantities == {"S": 334, "M": 333, "L": 333}
    assert result["replaced"] == 3
    check = factory.ok("purchase-order matrix-check", key="PO-1")
    assert check["matrix_total"] == 1000
    assert check["balanced"] is True
    audit = factory.ok("audit list", entity="po_lines")
    actions = [row["action"] for row in audit["rows"]]
    assert "po-line.replace" in actions
