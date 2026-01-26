"""Exact calculator arithmetic and the declared-model evaluator.

The engine declares calculators; this module owns the arithmetic
they share -- percent, ratio, ceiling and floor over Decimal, the
pair-verdict grammar and the safe expression evaluator behind
declared model rows. Expressions are evaluated by walking a parsed
tree over named Decimal values, never ``eval``; anything outside
arithmetic, comparisons, boolean logic, conditionals and the named
exact helpers refuses loudly with a stable code.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import cast

from stitchledger import validate as v
from stitchledger.errors import StitchError, fail


def _rounding_mode(node: ast.expr) -> str:
    """Declared rounding name (``rounding='ROUND_HALF_UP'``) to its mode."""
    name = node.value if isinstance(node, ast.Constant) else getattr(node, "id", "")
    modes = {
        "ROUND_CEILING": ROUND_CEILING,
        "ROUND_FLOOR": ROUND_FLOOR,
        "ROUND_HALF_UP": ROUND_HALF_UP,
    }
    if name not in modes:
        fail("bad_model_expr", f"unknown rounding mode {name!r}")
    return modes[name]


def pct(part: Decimal, whole: Decimal) -> Decimal:
    if whole == 0:
        fail("division_by_zero", "denominator must not be zero")
    return v.quantize(part * 100 / whole)


def ratio(part: Decimal, whole: Decimal, places: str = "0.0001") -> Decimal:
    if whole == 0:
        fail("division_by_zero", "denominator must not be zero")
    return v.quantize(part / whole, places)


def paired_lengths(
    left: list[Decimal] | list[int], right: list[Decimal] | list[int], names: str
) -> int:
    """Refuse paired lists of different lengths; return the common length."""
    if len(left) != len(right):
        fail(
            "length_mismatch",
            f"{names} must have the same number of entries ({len(left)} != {len(right)})",
        )
    return len(left)


def ceil(value: Decimal) -> int:
    """Smallest whole unit at or above ``value`` (pieces, cents, people)."""
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def floor(value: Decimal) -> int:
    """Largest whole unit at or below ``value``."""
    return int(value.to_integral_value(rounding=ROUND_FLOOR))


# Cotton-count conversion and inch/metre density factors, stated once
# for every yarn and fabric-construction calculator.
TEX_PER_NE = Decimal("590.54")
# Specific heat of water and latent heat of steam: heating one litre
# by one degree takes 4.186 kJ; condensing one kilogram of steam
# releases about 2.257 MJ at atmospheric pressure.
WATER_KJ_PER_LITRE_DEGREE = Decimal("4.186")
STEAM_MJ_PER_KG = Decimal("2.257")
KJ_PER_KWH = Decimal(3600)
PER_METRE = Decimal("39.3701")
PI = Decimal("3.141592653589793")
CM_PER_INCH = Decimal("2.54")
# Grey-scale colourfastness grade to approximate delta-E, the
# conventional paired-comparison equivalents used in lab reports.
GREY_SCALE_DELTA_E = {
    Decimal("5"): Decimal("0.0"),
    Decimal("4.5"): Decimal("0.8"),
    Decimal("4"): Decimal("1.7"),
    Decimal("3.5"): Decimal("2.5"),
    Decimal("3"): Decimal("3.4"),
    Decimal("2.5"): Decimal("4.8"),
    Decimal("2"): Decimal("6.8"),
    Decimal("1.5"): Decimal("9.6"),
    Decimal("1"): Decimal("13.6"),
}

# Named exact constants declared model rows may reference.
MODEL_CONSTANTS = {
    "TEX_PER_NE": TEX_PER_NE,
    "WATER_KJ_PER_LITRE_DEGREE": WATER_KJ_PER_LITRE_DEGREE,
    "STEAM_MJ_PER_KG": STEAM_MJ_PER_KG,
    "KJ_PER_KWH": KJ_PER_KWH,
    "PER_METRE": PER_METRE,
    "PI": PI,
    "CM_PER_INCH": CM_PER_INCH,
    "GREY_SCALE_DELTA_E": GREY_SCALE_DELTA_E,
}


def bath_litres(fabric_kg: Decimal, liquor_ratio: Decimal) -> Decimal:
    """Bath volume for a fabric weight at a stated liquor ratio."""
    return fabric_kg * liquor_ratio


def tex_from_ne(ne: Decimal) -> Decimal:
    """Direct count (grams per kilometre) for an English cotton count."""
    return TEX_PER_NE / ne


def poisson_acceptance(sample_size: int, accept_no: int, defect_rate: Decimal) -> Decimal:
    """Poisson probability of accepting a lot at a true defect rate.

    One home for the approximation the AQL, rectifying and switching
    arithmetic share; ``defect_rate`` is a fraction, not a percent.
    """
    lam = Decimal(sample_size) * defect_rate
    if lam == 0:
        return Decimal(1)
    term = (-lam).exp()
    prob = term
    # Declared rows hand integral Decimals; the count is whole either way.
    for k in range(1, int(accept_no) + 1):
        term = term * lam / k
        prob += term
    return prob


def model_assignments(spec: str) -> list[tuple[str, str]]:
    """Parse ``name=expr;name`` declared model assignments.

    A bare name is the identity assignment: the field takes the
    same-named row column or earlier field, stated once instead of
    ``name=name`` in every declared row.
    """
    if spec == "-":
        return []
    pairs = []
    for chunk in spec.split(";"):
        name, sep, expr = chunk.partition("=")
        name = name.strip()
        pairs.append((name, expr.strip() if sep else name))
    return pairs


MODEL_CALLS = {
    "pct",
    "ceil",
    "floor",
    "ratio",
    "abs",
    "min",
    "max",
    "len",
    "sum",
    "str",
    "int",
    "poisson_acceptance",
    "bath_litres",
    "tex_from_ne",
    "any",
    "all",
    "sorted",
    "float",
    "range",
    "paired_lengths",
    "enumerate",
    "zip",
}


def exact_pair(left: object, right: object, *, divide: bool = False) -> tuple[object, object]:
    """Bring a numeric operand pair onto Decimal before arithmetic.

    Int/int division and float helpers (``math.log`` and friends) in
    declared rows would otherwise drag exact Decimal values through
    binary float. Floats enter through their shortest decimal text,
    so ``0.1`` stays ``Decimal("0.1")``. Pure int arithmetic is
    already exact and keeps its int outcome; non-numeric pairs
    (string or tuple concatenation, membership) pass through.
    """
    numeric = (int, float, Decimal)
    if isinstance(left, bool) or isinstance(right, bool):
        return left, right
    if isinstance(left, numeric) and isinstance(right, numeric):
        if isinstance(left, int) and isinstance(right, int) and not divide:
            return left, right
        return Decimal(str(left)), Decimal(str(right))
    return left, right


def model_expr(expr: str, env: dict[str, object]) -> object:
    """Evaluate one declared model expression over Decimal values.

    Only arithmetic, comparisons, boolean logic, conditional
    expressions and the named exact helpers are allowed; anything
    else refuses loudly instead of evaluating arbitrary code.
    """
    tree = ast.parse(expr, mode="eval").body
    ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
        ast.Gt: operator.gt,
        ast.Lt: operator.lt,
        ast.GtE: operator.ge,
        ast.LtE: operator.le,
        ast.Eq: operator.eq,
        ast.NotEq: operator.ne,
        ast.Is: operator.is_,
        ast.IsNot: operator.is_not,
        ast.In: lambda left, right: left in right,
        ast.NotIn: lambda left, right: left not in right,
        ast.FloorDiv: operator.floordiv,
    }

    # Only the math functions declared rows actually use; the rest of
    # the module (and every other attribute) stays unreachable.
    math_calls = {"atan", "ceil", "comb", "degrees", "exp", "factorial", "gcd", "log", "sqrt"}

    def visit(node: ast.expr) -> object:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or node.value is None:
                return node.value
            if isinstance(node.value, (int, float)):
                return Decimal(str(node.value))
            if isinstance(node.value, str):
                return node.value
            fail("bad_model_expr", f"unsupported constant in model expression {expr!r}")
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            if node.id in MODEL_CONSTANTS:
                return MODEL_CONSTANTS[node.id]
            fail("bad_model_expr", f"unknown model name {node.id!r}")
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            left, right = visit(node.left), visit(node.right)
            left, right = exact_pair(left, right, divide=isinstance(node.op, ast.Div))
            # Declared rows raise to small powers; an unbounded
            # exponent is a resource fault, not arithmetic.
            if (
                isinstance(node.op, ast.Pow)
                and isinstance(right, (int, Decimal))
                and abs(cast(Decimal, right)) > 1000
            ):
                fail("bad_model_expr", f"model exponent out of range in {expr!r}")
            return ops[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            value = visit(node.operand)
            if isinstance(node.op, ast.Not):
                return not value
            number = cast(Decimal, value)
            return -number if isinstance(node.op, ast.USub) else +number
        if isinstance(node, ast.BoolOp):
            # Python operand semantics: ``x or 0`` answers x, not True.
            result: object = None
            for item in node.values:
                result = visit(item)
                if isinstance(node.op, ast.Or) and result:
                    return result
                if isinstance(node.op, ast.And) and not result:
                    return result
            return result
        if isinstance(node, ast.Compare):
            left = visit(node.left)
            for op, comparator in zip(node.ops, node.comparators, strict=True):
                right = visit(comparator)
                if type(op) not in (ast.Is, ast.IsNot, ast.In, ast.NotIn):
                    left, right = exact_pair(left, right)
                if not ops[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return visit(node.body if visit(node.test) else node.orelse)
        if isinstance(node, (ast.Tuple, ast.List)):
            return tuple(visit(item) for item in node.elts)
        if isinstance(node, ast.Subscript):
            container = visit(node.value)
            index = visit(node.slice)
            if isinstance(container, dict):
                return container[index]
            sequence = cast("list[object] | tuple[object, ...] | str", container)
            return sequence[int(cast(Decimal, index))]
        if isinstance(node, (ast.ListComp, ast.GeneratorExp)) and len(node.generators) == 1:
            generator = node.generators[0]
            if isinstance(generator.target, (ast.Name, ast.Tuple)):
                items = cast("list[object]", visit(generator.iter))
                collected: list[object] = []
                # Loop names shadow the environment only for the
                # comprehension; prior bindings are restored after.
                if isinstance(generator.target, ast.Tuple):
                    names = [cast(ast.Name, elt).id for elt in generator.target.elts]
                else:
                    names = [generator.target.id]
                saved: dict[str, object] = {
                    loop_name: env[loop_name] for loop_name in names if loop_name in env
                }
                try:
                    for entry_item in items:
                        if isinstance(generator.target, ast.Tuple):
                            for loop_name, part in zip(
                                names, cast("tuple[object, ...]", entry_item), strict=True
                            ):
                                env[loop_name] = part
                        else:
                            env[names[0]] = entry_item
                        if all(visit(cond) for cond in generator.ifs):
                            collected.append(visit(node.elt))
                finally:
                    for loop_name in names:
                        if loop_name in saved:
                            env[loop_name] = saved[loop_name]
                        else:
                            env.pop(loop_name, None)
                return collected
        if isinstance(node, ast.Call):
            # Keywords are only meaningful for Decimal rounding;
            # anywhere else they would be silently dropped.
            if node.keywords and not (
                isinstance(node.func, ast.Attribute)
                and (
                    (
                        node.func.attr in ("to_integral_value", "quantize")
                        and [keyword.arg for keyword in node.keywords] == ["rounding"]
                    )
                    or (
                        node.func.attr == "decimal_range"
                        and getattr(node.func.value, "id", "") == "v"
                        and [keyword.arg for keyword in node.keywords] == ["allow_zero"]
                    )
                )
            ):
                fail("bad_model_expr", f"unsupported keyword in model expression {expr!r}")
            args = [visit(arg) for arg in node.args]
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "decimal_range"
                and getattr(node.func.value, "id", "") == "v"
            ):
                allow_zero = bool(visit(node.keywords[0].value)) if node.keywords else False
                return v.decimal_range(
                    args[0],
                    cast(str, args[1]),
                    cast(str, args[2]),
                    cast(str, args[3]),
                    allow_zero=allow_zero,
                )
            if isinstance(node.func, ast.Attribute) and node.func.attr == "quantize":
                if getattr(node.func.value, "id", "") == "v":
                    return v.quantize(
                        cast(Decimal, args[0]), cast(str, args[1]) if len(args) > 1 else "0.01"
                    )
                quantum = Decimal(str(args[0])) if args else Decimal("0.01")
                target = cast(Decimal, visit(node.func.value))
                if node.keywords:
                    return target.quantize(quantum, rounding=_rounding_mode(node.keywords[0].value))
                return target.quantize(quantum)
            if (
                isinstance(node.func, ast.Attribute)
                and getattr(node.func.value, "id", "") == "math"
                and node.func.attr in math_calls
            ):
                import math

                return getattr(math, node.func.attr)(*args)
            if isinstance(node.func, ast.Attribute) and node.func.attr == "join":
                separator = visit(node.func.value)
                return cast(str, separator).join(cast("list[str]", args[0]))
            if isinstance(node.func, ast.Attribute) and node.func.attr == "to_integral_value":
                target = cast(Decimal, visit(node.func.value))
                if node.keywords:
                    return target.to_integral_value(rounding=_rounding_mode(node.keywords[0].value))
                return target.to_integral_value(rounding=ROUND_CEILING)
            if isinstance(node.func, ast.Attribute) and node.func.attr in (
                "sqrt",
                "exp",
                "log",
                "format_money",
            ):
                if node.func.attr == "format_money":
                    return v.format_money(cast(int, args[0]))
                decimal_target = cast(Decimal, visit(node.func.value))
                return getattr(decimal_target, node.func.attr)()
            if isinstance(node.func, ast.Name) and callable(env.get(node.func.id)):
                # Code-supplied helpers (declared boards) join the named
                # exact helpers; expressions still cannot reach builtins.
                return cast(Callable[..., object], env[node.func.id])(*args)
            if isinstance(node.func, ast.Name) and node.func.id in MODEL_CALLS:
                helpers = {
                    "pct": pct,
                    "ceil": ceil,
                    "floor": floor,
                    "ratio": ratio,
                    "abs": abs,
                    "poisson_acceptance": poisson_acceptance,
                    "bath_litres": bath_litres,
                    "tex_from_ne": tex_from_ne,
                    "min": min,
                    "max": max,
                    "len": len,
                    "sum": sum,
                    "str": str,
                    "int": int,
                    "any": any,
                    "all": all,
                    "sorted": sorted,
                    "float": float,
                    "range": lambda *args: range(*(int(arg) for arg in args)),
                    "paired_lengths": paired_lengths,
                    "enumerate": enumerate,
                    "zip": zip,
                }
                return cast(Callable[..., object], helpers[node.func.id])(*args)
            if isinstance(node.func, ast.Name) and node.func.id == "Decimal":
                return Decimal(str(args[0]))
        fail("bad_model_expr", f"unsupported model expression {expr!r}")

    try:
        return visit(tree)
    except StitchError:
        raise
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        # A declared row that cannot evaluate (division by zero, a
        # missing subscript, a helper arity slip) refuses with the
        # stable code instead of leaking a bare traceback.
        fail("bad_model_expr", f"model expression {expr!r} cannot evaluate: {exc}")
