"""Safe declared-model expression evaluator.

Expressions are evaluated by walking a parsed tree over named
Decimal values, never ``eval``; anything outside arithmetic,
comparisons, boolean logic, conditionals and the named exact
helpers refuses loudly with a stable code. The arithmetic helpers
themselves live in :mod:`stitchledger.calc_expr`.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import NoReturn, cast

from stitchledger import validate as v
from stitchledger.calc_expr import (
    MODEL_CONSTANTS,
    atan_degrees,
    bath_litres,
    ceil,
    floor,
    normal_quantile,
    paired_lengths,
    pct,
    poisson_acceptance,
    ratio,
    tex_from_ne,
)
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


def _int_range(*args: object) -> range:
    """``range`` over declared-row values, which arrive as Decimal."""
    return range(*(int(cast(Decimal, arg)) for arg in args))


# Named exact helpers declared model rows may call; the evaluator
# resolves no other name, so builtins stay unreachable.
MODEL_HELPERS: dict[str, Callable[..., object]] = {
    "pct": pct,
    "ceil": ceil,
    "floor": floor,
    "ratio": ratio,
    "abs": abs,
    "min": min,
    "max": max,
    "len": len,
    "sum": sum,
    "str": str,
    "int": int,
    "poisson_acceptance": poisson_acceptance,
    "normal_quantile": normal_quantile,
    "atan_degrees": atan_degrees,
    "bath_litres": bath_litres,
    "tex_from_ne": tex_from_ne,
    "any": any,
    "bool": bool,
    "all": all,
    "sorted": sorted,
    "range": _int_range,
    "paired_lengths": paired_lengths,
    "enumerate": enumerate,
    "zip": zip,
}

_BINARY_OPS: dict[type[ast.operator], Callable[..., object]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
}
_COMPARE_OPS: dict[type[ast.cmpop], Callable[..., object]] = {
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
}


def exact_pair(left: object, right: object, *, divide: bool = False) -> tuple[object, object]:
    """Bring a numeric operand pair onto Decimal before arithmetic.

    Int/int division in declared rows would otherwise drag exact
    Decimal values through binary float. Floats enter through their
    shortest decimal text,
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


class _Evaluator:
    """Tree-walking evaluator for one declared model expression.

    Each node kind has one method; anything outside arithmetic,
    comparisons, boolean logic, conditionals and the named exact
    helpers refuses loudly instead of evaluating arbitrary code.
    """

    def __init__(self, expr: str, env: dict[str, object]) -> None:
        self.expr = expr
        self.env = env

    def refuse(self, detail: str) -> NoReturn:
        fail("bad_model_expr", f"{detail} in model expression {self.expr!r}")

    def visit(self, node: ast.expr) -> object:
        if isinstance(node, ast.Constant):
            return self._constant(node)
        if isinstance(node, ast.Name):
            return self._name(node)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
            return self._binop(node)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            return self._unary(node)
        if isinstance(node, ast.BoolOp):
            return self._boolop(node)
        if isinstance(node, ast.Compare):
            return self._compare(node)
        if isinstance(node, ast.IfExp):
            return self.visit(node.body if self.visit(node.test) else node.orelse)
        if isinstance(node, (ast.Tuple, ast.List)):
            return tuple(self.visit(item) for item in node.elts)
        if isinstance(node, ast.Dict):
            return {
                self.visit(key): self.visit(value)
                for key, value in zip(node.keys, node.values, strict=True)
                if key is not None
            }
        if isinstance(node, ast.Subscript):
            return self._subscript(node)
        if isinstance(node, (ast.ListComp, ast.GeneratorExp)) and len(node.generators) == 1:
            return self._comprehension(node)
        if isinstance(node, ast.Call):
            return self._call(node)
        self.refuse("unsupported")

    def _constant(self, node: ast.Constant) -> object:
        if isinstance(node.value, bool) or node.value is None:
            return node.value
        if isinstance(node.value, (int, float)):
            return Decimal(str(node.value))
        if isinstance(node.value, str):
            return node.value
        self.refuse("unsupported constant")

    def _name(self, node: ast.Name) -> object:
        if node.id in self.env:
            return self.env[node.id]
        if node.id in MODEL_CONSTANTS:
            return MODEL_CONSTANTS[node.id]
        self.refuse(f"unknown model name {node.id!r}")

    def _binop(self, node: ast.BinOp) -> object:
        left, right = self.visit(node.left), self.visit(node.right)
        left, right = exact_pair(left, right, divide=isinstance(node.op, ast.Div))
        # Declared rows raise to small powers; an unbounded
        # exponent is a resource fault, not arithmetic.
        if (
            isinstance(node.op, ast.Pow)
            and isinstance(right, (int, Decimal))
            and abs(cast(Decimal, right)) > 1000
        ):
            self.refuse("model exponent out of range")
        return _BINARY_OPS[type(node.op)](left, right)

    def _unary(self, node: ast.UnaryOp) -> object:
        value = self.visit(node.operand)
        if isinstance(node.op, ast.Not):
            return not value
        number = cast(Decimal, value)
        return -number if isinstance(node.op, ast.USub) else +number

    def _boolop(self, node: ast.BoolOp) -> object:
        # Python operand semantics: ``x or 0`` answers x, not True.
        result: object = None
        for item in node.values:
            result = self.visit(item)
            if isinstance(node.op, ast.Or) and result:
                return result
            if isinstance(node.op, ast.And) and not result:
                return result
        return result

    def _compare(self, node: ast.Compare) -> object:
        left = self.visit(node.left)
        for op, comparator in zip(node.ops, node.comparators, strict=True):
            right = self.visit(comparator)
            if type(op) not in (ast.Is, ast.IsNot, ast.In, ast.NotIn):
                left, right = exact_pair(left, right)
            if not _COMPARE_OPS[type(op)](left, right):
                return False
            left = right
        return True

    def _subscript(self, node: ast.Subscript) -> object:
        container = self.visit(node.value)
        index = self.visit(node.slice)
        if isinstance(container, dict):
            return container[index]
        sequence = cast("list[object] | tuple[object, ...] | str", container)
        return sequence[int(cast(Decimal, index))]

    def _comprehension(self, node: ast.ListComp | ast.GeneratorExp) -> object:
        generator = node.generators[0]
        if not isinstance(generator.target, (ast.Name, ast.Tuple)):
            self.refuse("unsupported comprehension target")
        items: list[object] = cast("list[object]", self.visit(generator.iter))
        if isinstance(generator.target, ast.Tuple):
            names = [cast(ast.Name, elt).id for elt in generator.target.elts]
        else:
            names = [generator.target.id]
        # Loop names shadow the environment only for the
        # comprehension; prior bindings are restored after.
        saved = {name: self.env[name] for name in names if name in self.env}
        collected: list[object] = []
        try:
            for item in items:
                if isinstance(generator.target, ast.Tuple):
                    for name, part in zip(names, cast("tuple[object, ...]", item), strict=True):
                        self.env[name] = part
                else:
                    self.env[names[0]] = item
                if all(self.visit(cond) for cond in generator.ifs):
                    collected.append(self.visit(node.elt))
        finally:
            for name in names:
                if name in saved:
                    self.env[name] = saved[name]
                else:
                    self.env.pop(name, None)
        return collected

    def _call(self, node: ast.Call) -> object:
        self._check_keywords(node)
        args = [self.visit(arg) for arg in node.args]
        if isinstance(node.func, ast.Attribute):
            return self._call_attribute(node, args)
        if isinstance(node.func, ast.Name):
            if callable(self.env.get(node.func.id)):
                # Code-supplied helpers (declared boards) join the named
                # exact helpers; expressions still cannot reach builtins.
                return cast(Callable[..., object], self.env[node.func.id])(*args)
            if node.func.id in MODEL_HELPERS:
                return MODEL_HELPERS[node.func.id](*args)
            if node.func.id == "Decimal":
                return Decimal(str(args[0]))
        self.refuse("unsupported call")

    def _check_keywords(self, node: ast.Call) -> None:
        # Keywords are only meaningful for Decimal rounding and the
        # range validator; anywhere else they would be silently dropped.
        if not node.keywords:
            return
        allowed = isinstance(node.func, ast.Attribute) and (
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
        if not allowed:
            self.refuse("unsupported keyword")

    def _call_attribute(self, node: ast.Call, args: list[object]) -> object:
        func = cast(ast.Attribute, node.func)
        owner = getattr(func.value, "id", "")
        if func.attr == "decimal_range" and owner == "v":
            allow_zero = bool(self.visit(node.keywords[0].value)) if node.keywords else False
            return v.decimal_range(
                args[0],
                cast(str, args[1]),
                cast(str, args[2]),
                cast(str, args[3]),
                allow_zero=allow_zero,
            )
        if func.attr == "quantize":
            if owner == "v":
                return v.quantize(
                    cast(Decimal, args[0]), cast(str, args[1]) if len(args) > 1 else "0.01"
                )
            quantum = Decimal(str(args[0])) if args else Decimal("0.01")
            target = cast(Decimal, self.visit(func.value))
            if node.keywords:
                return target.quantize(quantum, rounding=_rounding_mode(node.keywords[0].value))
            return target.quantize(quantum)
        if func.attr == "join":
            separator = self.visit(func.value)
            return cast(str, separator).join(cast("list[str]", args[0]))
        if func.attr == "to_integral_value":
            target = cast(Decimal, self.visit(func.value))
            if node.keywords:
                return target.to_integral_value(rounding=_rounding_mode(node.keywords[0].value))
            return target.to_integral_value(rounding=ROUND_CEILING)
        if func.attr in ("sqrt", "exp", "ln", "log10", "format_money"):
            if func.attr == "format_money":
                return v.format_money(cast(int, args[0]))
            decimal_target = cast(Decimal, self.visit(func.value))
            return getattr(decimal_target, func.attr)()
        self.refuse("unsupported call")


def model_expr(expr: str, env: dict[str, object]) -> object:
    """Evaluate one declared model expression over Decimal values."""
    tree = ast.parse(expr, mode="eval").body
    try:
        return _Evaluator(expr, env).visit(tree)
    except StitchError:
        raise
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        # A declared row that cannot evaluate (division by zero, a
        # missing subscript, a helper arity slip) refuses with the
        # stable code instead of leaking a bare traceback.
        fail("bad_model_expr", f"model expression {expr!r} cannot evaluate: {exc}")


# Attribute calls the evaluator resolves; anything else in a declared
# row is a typo that must fail at registration, not at call time.
_MODEL_ATTRIBUTES = frozenset(
    {
        "quantize",
        "to_integral_value",
        "join",
        "sqrt",
        "exp",
        "ln",
        "log10",
        "format_money",
        "decimal_range",
    }
)


def validate_model_expr(
    expr: str,
    known: set[str],
    *,
    open_names: bool = False,
    callables: set[str] | None = None,
    code: str = "bad_model_row",
) -> None:
    """Refuse a declared expression outside the evaluator grammar.

    Registration-time mirror of ``_Evaluator``: unknown names,
    helpers and attributes fail where the row is declared, with the
    row named by the caller, instead of surfacing as a runtime
    ``bad_model_expr`` on first use. Board expressions pass
    ``open_names`` because row columns are only known at query time;
    call targets stay strict there too, so a mistyped helper still
    fails at declaration.
    """
    allowed_calls = set(MODEL_HELPERS) if callables is None else callables

    def refuse(detail: str) -> NoReturn:
        fail(code, f"{detail} in declared expression {expr!r}")

    def visit(node: ast.expr, scope: set[str]) -> None:
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (bool, int, float, str, type(None))):
                refuse("unsupported constant")
            return
        if isinstance(node, ast.Name):
            if not open_names and node.id not in scope and node.id not in MODEL_CONSTANTS:
                refuse(f"unknown model name {node.id!r}")
            return
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
            visit(node.left, scope)
            visit(node.right, scope)
            return
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            visit(node.operand, scope)
            return
        if isinstance(node, ast.BoolOp):
            for item in node.values:
                visit(item, scope)
            return
        if isinstance(node, ast.Compare):
            visit(node.left, scope)
            for comparator in node.comparators:
                visit(comparator, scope)
            return
        if isinstance(node, ast.IfExp):
            visit(node.test, scope)
            visit(node.body, scope)
            visit(node.orelse, scope)
            return
        if isinstance(node, (ast.Tuple, ast.List)):
            for item in node.elts:
                visit(item, scope)
            return
        if isinstance(node, ast.Dict):
            for key in node.keys:
                if key is None:
                    refuse("unsupported dict unpacking")
                visit(key, scope)
            for value in node.values:
                visit(value, scope)
            return
        if isinstance(node, ast.Subscript):
            visit(node.value, scope)
            visit(node.slice, scope)
            return
        if isinstance(node, (ast.ListComp, ast.GeneratorExp)) and len(node.generators) == 1:
            generator = node.generators[0]
            if not isinstance(generator.target, (ast.Name, ast.Tuple)):
                refuse("unsupported comprehension target")
            visit(generator.iter, scope)
            inner = set(scope)
            targets = (
                generator.target.elts
                if isinstance(generator.target, ast.Tuple)
                else [generator.target]
            )
            for target in targets:
                if not isinstance(target, ast.Name):
                    refuse("unsupported comprehension target")
                inner.add(target.id)
            for cond in generator.ifs:
                visit(cond, inner)
            visit(node.elt, inner)
            return
        if isinstance(node, ast.Call):
            visit_call(node, scope)
            return
        refuse("unsupported")

    def visit_call(node: ast.Call, scope: set[str]) -> None:
        if isinstance(node.func, ast.Name):
            if node.func.id not in allowed_calls and node.func.id != "Decimal":
                refuse(f"unknown model helper {node.func.id!r}")
        elif isinstance(node.func, ast.Attribute):
            if node.func.attr not in _MODEL_ATTRIBUTES:
                refuse(f"unsupported call {node.func.attr!r}")
            owner = node.func.value
            if node.func.attr == "decimal_range" and getattr(owner, "id", "") != "v":
                refuse("decimal_range is a validate helper")
            if getattr(owner, "id", "") != "v":
                visit(owner, scope)
        else:
            refuse("unsupported call")
        for keyword in node.keywords:
            if keyword.arg not in ("rounding", "allow_zero"):
                refuse("unsupported keyword")
            visit(keyword.value, scope)
        for arg in node.args:
            visit(arg, scope)

    try:
        tree = ast.parse(expr, mode="eval").body
    except SyntaxError:
        refuse("unparseable")
    visit(tree, set(known) | {"v"})
