"""Values accessors: typed parameter reads with stable refusal codes."""

from __future__ import annotations

from decimal import Decimal

import pytest

from stitchledger.engine import Values, run_calc
from stitchledger.errors import StitchError


def test_values_typed_accessors() -> None:
    values = Values(
        metres=Decimal("12.50"), pieces=40, wastage_bp=250, lengths="3.5, 4,0.25", counts="2,3"
    )
    assert values.decimal("metres") == Decimal("12.50")
    assert values.integer("pieces") == 40
    assert values.positive("metres") == Decimal("12.50")
    assert values.positive_int("pieces") == 40
    assert values.bp_frac("wastage_bp") == Decimal("0.025")
    assert values.decimal_list("lengths") == [Decimal("3.5"), Decimal("4"), Decimal("0.25")]
    assert values.int_list("counts") == [2, 3]


def test_values_positive_refuses_zero_with_field_named() -> None:
    values = Values(metres=Decimal(0), pieces=0)
    with pytest.raises(StitchError) as caught:
        values.positive("metres")
    assert caught.value.code == "out_of_range"
    assert caught.value.details["field"] == "metres"
    with pytest.raises(StitchError) as caught_int:
        values.positive_int("pieces")
    assert caught_int.value.code == "out_of_range"


def test_values_list_refuses_blank_and_fractional_entries() -> None:
    with pytest.raises(StitchError) as blank:
        Values(lengths="3.5,,4").decimal_list("lengths")
    assert blank.value.code == "bad_list"
    with pytest.raises(StitchError) as fractional:
        Values(counts="2,3.5").int_list("counts")
    assert fractional.value.code == "bad_list"


def test_run_calc_still_answers_through_values() -> None:
    result = run_calc(
        "carton-weight-check",
        {
            "pieces": "10",
            "garment_weight_kg": "0.25",
            "carton_tare_kg": "0.5",
            "max_carton_kg": "25",
        },
    )
    assert result["verdict"] == "within_limit"
    assert str(result["gross_weight_kg"]) == "3.000"


def test_run_calc_verdict_tuple_envelope() -> None:
    # penalty-cap-headroom returns a (verdict, fields) pair; the
    # engine appends the verdict key exactly once, last.
    result = run_calc(
        "penalty-cap-headroom",
        {"order_value_cents": "100000", "penalty_bp_per_week": "100", "accrued_cents": "0"},
    )
    assert result["verdict"] == "headroom_left"
    assert list(result)[-1] == "verdict"


def test_pair_declared_shape_answers_and_refuses() -> None:
    from stitchledger.engine import grouped

    group = grouped("quality")
    group.pairs(
        "pair-ratio-check|part whole|positive,positive|"
        "pair_held pair_low a>=b/2|part_ratio ratio 0.001|"
        "Part against half the whole for the pair shape.",
        "pair-margin-check|count:i required:i|positive_int,positive_int|"
        "pair_met pair_short a>=b|margin_count diff -|"
        "Count margin against the requirement for the pair shape.",
    )
    ratio_calc, margin_calc = group.calcs
    held = ratio_calc.fn(Values(part=Decimal("30"), whole=Decimal("50")))
    assert held == ("pair_held", {"part_ratio": Decimal("0.600")})
    low = ratio_calc.fn(Values(part=Decimal("20"), whole=Decimal("50")))
    assert low == ("pair_low", {"part_ratio": Decimal("0.400")})
    margin = margin_calc.fn(Values(count=12, required=9))
    assert margin == ("pair_met", {"margin_count": Decimal(3)})
    with pytest.raises(StitchError) as bad_mode:
        grouped("quality").pairs(
            "pair-bad|x y|positive,positive|held low a>=b|field bogus -|Bad mode row."
        )
    assert bad_mode.value.code == "bad_pair_spec"
    with pytest.raises(StitchError) as bad_test:
        grouped("quality").pairs(
            "pair-bad-test|x y|positive,positive|held low a?b|field diff -|Bad test row."
        )
    assert bad_test.value.code == "bad_pair_spec"
