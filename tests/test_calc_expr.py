"""Declared-model evaluator: arithmetic stays exact Decimal."""

from __future__ import annotations

from decimal import Decimal

import pytest

from stitchledger.calc_expr import atan_degrees, normal_quantile
from stitchledger.calc_model_expr import model_expr
from stitchledger.errors import StitchError

EXACT_CASES = [
    # Int/int division is Decimal, never binary float.
    ("pieces / cartons", {"pieces": 7, "cartons": 2}, Decimal("3.5")),
    # 0.1 has no exact binary form; through float this sum would be
    # 0.30000000000000004 instead of the exact decimal outcome.
    ("rate + 0.1", {"rate": Decimal("0.2")}, Decimal("0.3")),
    # Decimal transcendental helpers stay in Decimal.
    ("base.ln() + base", {"base": Decimal(1)}, Decimal(1)),
    # Money cents divided by units stay exact.
    ("cost_cents / units", {"cost_cents": 100, "units": 3}, Decimal(100) / Decimal(3)),
]


@pytest.mark.parametrize(("expr", "env", "expected"), EXACT_CASES)
def test_numeric_arithmetic_is_exact_decimal(
    expr: str, env: dict[str, object], expected: Decimal) -> None:
    result = model_expr(expr, env)
    assert result == expected
    assert isinstance(result, Decimal)


def test_comparison_and_non_numeric_pairs() -> None:
    assert model_expr("rate + 0.1 == 0.3", {"rate": Decimal("0.2")}) is True
    assert model_expr("left + right", {"left": "cut", "right": "ting"}) == "cutting"
    assert model_expr("grade in grades", {"grade": "A", "grades": ("A", "B")}) is True
    pieces = model_expr("pieces * cartons", {"pieces": 7, "cartons": 2})
    assert pieces == 14 and isinstance(pieces, int)


@pytest.mark.parametrize( "expr",
    [
        "math.e",  # attribute access is not a call helper
        "math.log(1)",  # binary-float helpers are outside the grammar
        "float(base)",  # declared rows cannot leave Decimal
        "unknown_helper(1)",
        "value.__class__",
        "pieces / 0",
        "pieces ** 10000",
        "len(pieces, extra=1)",  # keywords would be silently dropped
        "rows[9]",
    ],
)
def test_evaluator_refuses_outside_grammar(expr: str) -> None:
    with pytest.raises(StitchError) as caught:
        model_expr(expr, {"pieces": 7, "value": Decimal(1), "rows": (1, 2)})
    assert caught.value.code == "bad_model_expr"
    assert caught.value.exit_code == 2


def test_comprehension_names_restore_environment() -> None:
    env: dict[str, object] = {"row": "outer", "rows": [(1, 2), (3, 4)]}
    assert model_expr("[a + b for a, b in rows]", env) == [Decimal(3), Decimal(7)]
    assert env == {"row": "outer", "rows": [(1, 2), (3, 4)]}
    env["a"] = "kept"
    model_expr("[a for a, b in rows]", env)
    assert env["a"] == "kept" and "b" not in env


def test_boolean_operators_keep_operand_values() -> None:
    assert model_expr("value or 0", {"value": None}) == Decimal(0)
    assert model_expr("value or 0", {"value": Decimal("2.5")}) == Decimal("2.5")
    assert model_expr("value and 7", {"value": Decimal(1)}) == Decimal(7)


def test_subscript_indexes_sequences_and_mappings() -> None:
    assert model_expr("rows[0]", {"rows": [{"a": 1}]}) == {"a": 1}
    assert ( model_expr("table[grade]", {"table": {Decimal("4.5"): "0.8"}, "grade": Decimal("4.5")})
        == "0.8"
    )


@pytest.mark.parametrize( ("probability", "expected"),
    [
        ("0.5", "0"),
        ("0.8", "0.8416212336"),
        ("0.95", "1.6448536270"),
        ("0.975", "1.9599639845"),
        ("0.99", "2.3263478740"),
        ("0.999", "3.0902323062"),
        ("0.001", "-3.0902323062"),
        ("0.000001", "-4.7534243088"),
    ],
)
def test_normal_quantile_matches_published_values(probability: str, expected: str) -> None:
    # Published standard-normal quantiles; the stated approximation
    # bound is 1e-8 absolute, pinned here at ten decimal places.
    result = normal_quantile(Decimal(probability))
    assert abs(result - Decimal(expected)) < Decimal("0.00000001")
    assert isinstance(result, Decimal)


@pytest.mark.parametrize("probability", ["0", "1", "-0.5", "1.5"])
def test_normal_quantile_refuses_outside_unit_interval(probability: str) -> None:
    with pytest.raises(StitchError) as caught:
        normal_quantile(Decimal(probability))
    assert caught.value.code == "bad_probability"
    assert caught.value.exit_code == 2


@pytest.mark.parametrize( ("ratio", "expected"),
    [("0", "0"), ("1", "45"), ("-1", "-45"), ("0.5", "26.565051"), ("2", "63.434949")],
)
def test_atan_degrees_matches_known_angles(ratio: str, expected: str) -> None:
    result = atan_degrees(Decimal(ratio))
    assert abs(result - Decimal(expected)) < Decimal("0.000001")
