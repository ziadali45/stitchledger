"""Declared calculator engine: a decorator row over one distinct function.

New planning arithmetic is a ``@C("params")`` declaration plus the
function under it, never a copied command module. The calculator name
derives from the function name (``demurrage_cost`` -> ``demurrage-cost``)
unless declared, and the summary is the docstring's first line.
Parameters are validated exactly (Decimal/int/basis-points/money/text)
before the function runs; unknown or missing inputs fail loudly.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from stitchledger import validate as v
from stitchledger.errors import out_of_range, unusable


class Values(dict[str, Decimal | int | str]):
    """Validated calculator parameters with typed accessors.

    The engine converts every declared parameter exactly once; the
    accessors travel with the values so a calculator body states only
    which parameter it reads and what shape it needs, never a copied
    conversion. Refusals keep the stable ``out_of_range``/``bad_list``
    codes with the parameter named.
    """

    def decimal(self, name: str) -> Decimal:
        return Decimal(str(self[name]))

    def integer(self, name: str) -> int:
        return int(Decimal(str(self[name])))

    def positive(self, name: str) -> Decimal:
        """Decimal parameter that must be strictly positive."""
        value = self.decimal(name)
        if value <= 0:
            raise out_of_range(f"{name} must be positive", field=name)
        return value

    def positive_int(self, name: str) -> int:
        """Integer parameter that must be strictly positive."""
        value = self.integer(name)
        if value <= 0:
            raise out_of_range(f"{name} must be positive", field=name)
        return value

    def nonnegative_int(self, name: str) -> int:
        """Integer count parameter; zero is a real answer here."""
        value = self.integer(name)
        if value < 0:
            raise out_of_range(f"{name} must not be negative", field=name)
        return value

    def bp_frac(self, name: str) -> Decimal:
        """Basis-point parameter as an exact fraction of one."""
        return Decimal(self.integer(name)) / 10_000

    def decimal_list(self, name: str) -> list[Decimal]:
        """Comma-separated decimal parameter, each entry exact.

        Optimisation calculators take a stated list (roll lengths,
        task minutes, shade deltas) instead of pretending one average
        describes the set. Blank entries and non-numeric text refuse
        loudly with the parameter named, never a silent skip.
        """
        entries: list[Decimal] = []
        for piece in str(self[name]).split(","):
            text = piece.strip()
            if not text:
                raise unusable("bad_list", f"{name} has a blank entry", field=name)
            entries.append(v.decimal_range(text, name, "0", "100000000", allow_zero=True))
        if not entries:
            raise unusable("bad_list", f"{name} must name at least one value", field=name)
        return entries

    def int_list(self, name: str) -> list[int]:
        """Comma-separated whole-number parameter for counts and minutes."""
        counts: list[int] = []
        for entry in self.decimal_list(name):
            if entry != entry.to_integral_value():
                raise unusable("bad_list", f"{name} entries must be whole numbers", field=name)
            counts.append(int(entry))
        return counts


# A calculator answers either a plain field dict or a
# ``(verdict, fields)`` pair; the engine owns the verdict envelope
# so calculator bodies declare only their verdict rule and fields,
# never a copied envelope constructor call.
CalcResult = dict[str, object] | tuple[str, dict[str, object]]
CalcFn = Callable[[Values], CalcResult]


@dataclass(frozen=True)
class Param:
    name: str
    kind: str = "decimal"  # decimal | signed | int | bp | money | text
    required: bool = True
    default: str = ""


@dataclass(frozen=True)
class Calc:
    name: str
    group: str
    params: tuple[Param, ...]
    fn: CalcFn
    summary: str = ""


# Declared parameter shorthand: one string of space-separated tokens,
# "name" (decimal), "name:s" (signed decimal, e.g. CIELAB axes),
# "name:i" (int), "name:bp", "name:m" (money), "name:t" (text),
# each optionally "name:kind=default" or "name=default".
ParamSpec = str

_KINDS = {"": "decimal", "s": "signed", "i": "int", "bp": "bp", "m": "money", "t": "text"}


def _param(spec: ParamSpec) -> Param:
    head, _, default = spec.partition("=")
    name, _, kind = head.partition(":")
    if not name or kind not in _KINDS:
        raise unusable("bad_param_spec", f"cannot parse calculator parameter {spec!r}")
    return Param(name, _KINDS[kind], required=not default, default=default)


class CalcGroup:
    """A calculator group registrar: ``@C("params")`` over each function."""

    def __init__(self, group: str) -> None:
        self.group = group
        self._rows: list[Calc] = []

    def __call__(self, params: str, *, name: str = "") -> Callable[[CalcFn], CalcFn]:
        def register(fn: CalcFn) -> CalcFn:
            declared = tuple(_param(spec) for spec in params.split())
            # Summary is the function docstring: one home per text.
            doc = (fn.__doc__ or "").strip()
            summary = doc.splitlines()[0] if doc else ""
            self._rows.append(
                Calc(
                    name=name or fn.__name__.replace("_", "-"),
                    group=self.group,
                    params=declared,
                    fn=fn,
                    summary=summary,
                )
            )
            return fn

        return register

    def _spec(self, name: str, params: str, summary: str, fn: CalcFn) -> None:
        declared = tuple(_param(spec) for spec in params.split())
        self._rows.append(
            Calc(name=name, group=self.group, params=declared, fn=fn, summary=summary)
        )

    def shares(self, *rows: str) -> None:
        """Declare part-of-whole percentage calculators from data rows."""
        for row in rows:
            name, params, threshold, held, low, field, summary = row.split("|")
            part, whole = params.split()

            def fn(
                values: Values,
                part: str = part,
                whole: str = whole,
                threshold: str = threshold,
                held: str = held,
                low: str = low,
                field: str = field,
            ) -> CalcResult:
                part_value = values.positive(part)
                whole_value = values.positive(whole)
                verdict = held if part_value >= whole_value * Decimal(threshold) else low
                return verdict, {field: pct(part_value, whole_value)}

            self._spec(name, params, summary, fn)

    def margins(self, *rows: str) -> None:
        """Declare value-against-requirement margin calculators from rows."""
        for row in rows:
            name, params, held, low, field, quantum, summary = row.split("|")
            value, required = params.split()

            def fn(
                values: Values,
                value: str = value,
                required: str = required,
                held: str = held,
                low: str = low,
                field: str = field,
                quantum: str = quantum,
            ) -> CalcResult:
                amount = values.positive(value)
                requirement = values.positive(required)
                verdict = held if amount >= requirement else low
                return verdict, {field: v.quantize(amount - requirement, quantum)}

            self._spec(name, params, summary, fn)

    def bps(self, *rows: str) -> None:
        """Declare basis-point coverage calculators from data rows."""
        for row in rows:
            name, params, held, low, summary = row.split("|")
            coverage, required = (spec.partition(":")[0] for spec in params.split())

            def fn(
                values: Values,
                coverage: str = coverage,
                required: str = required,
                held: str = held,
                low: str = low,
            ) -> CalcResult:
                covered = values.integer(coverage)
                requirement = values.integer(required)
                verdict = held if covered >= requirement else low
                return verdict, {"margin_bp": covered - requirement}

            self._spec(name, params, summary, fn)

    def per_kgs(self, *rows: str) -> None:
        """Declare grams-per-kilogram calculators from data rows."""
        for row in rows:
            name, params, limit, held, low, summary = row.split("|")
            grams, body = params.split()

            def fn(
                values: Values,
                grams: str = grams,
                body: str = body,
                limit: str = limit,
                held: str = held,
                low: str = low,
            ) -> CalcResult:
                rate = values.positive(grams) / values.positive(body)
                verdict = held if rate <= Decimal(limit) else low
                return verdict, {"g_per_kg": v.quantize(rate, "0.01")}

            self._spec(name, params, summary, fn)

    def pairs(self, *rows: str) -> None:
        """Declare two-parameter verdict calculators from data rows.

        Row grammar: ``name|params|acc_a,acc_b|held low test|field
        mode quantum|summary`` where the test compares ``a``/``b``
        (optionally scaled by a stated factor) and the mode is one of
        pct, ratio, diff, sum, prod, first or second. The shape lives
        here once; each family states only its distinct rule as data.
        """
        accessors = {"decimal", "integer", "positive", "positive_int", "nonnegative_int", "bp_frac"}
        modes = {"pct", "ratio", "diff", "sum", "prod", "first", "second"}
        for row in rows:
            name, params, accs, rule, field_spec, summary = row.split("|")
            first, second = (spec.partition(":")[0] for spec in params.split())
            acc_a, acc_b = accs.split(",")
            held, low, test = rule.split()
            field, mode, quantum = field_spec.split()
            if acc_a not in accessors or acc_b not in accessors or mode not in modes:
                raise unusable("bad_pair_spec", f"cannot parse pair row {row!r}")
            _pair_test(test, Decimal(1), Decimal(1))

            def fn(
                values: Values,
                first: str = first,
                second: str = second,
                acc_a: str = acc_a,
                acc_b: str = acc_b,
                held: str = held,
                low: str = low,
                test: str = test,
                field: str = field,
                mode: str = mode,
                quantum: str = quantum,
            ) -> CalcResult:
                a = Decimal(getattr(values, acc_a)(first))
                b = Decimal(getattr(values, acc_b)(second))
                verdict = held if _pair_test(test, a, b) else low
                return verdict, {field: _pair_value(mode, quantum, a, b)}

            self._spec(name, params, summary, fn)

    def models(self, *rows: str) -> None:
        """Declare pure-arithmetic calculators from expression rows.

        Row grammar: ``name|params|reads|derived|verdict|fields|
        summary`` where reads are ``var:accessor:param`` entries,
        derived and fields are ``name=expr`` entries separated by
        semicolons, and verdict is ``held low test`` or ``-``.
        Expressions are evaluated by the safe Decimal evaluator
        below, never ``eval``; the arithmetic shape lives here once
        and each family states only its distinct model as data.
        """
        for row in rows:
            name, params, reads, derived, verdict, fields, summary = row.split("|", 6)
            read_specs = []
            for token in reads.split(","):
                var, accessor, param = token.split(":")
                read_specs.append((var, accessor, param))
            derived_specs = _model_assignments(derived)
            field_specs = _model_assignments(fields)
            if verdict == "-":
                held = low = test = ""
            else:
                held, low, test = verdict.split(" ", 2)
            first_line = summary.split("~")[0].strip()

            def fn(
                values: Values,
                read_specs: list[tuple[str, str, str]] = read_specs,
                derived_specs: list[tuple[str, str]] = derived_specs,
                field_specs: list[tuple[str, str]] = field_specs,
                held: str = held,
                low: str = low,
                test: str = test,
            ) -> CalcResult:
                env: dict[str, object] = {}
                for var, accessor, param in read_specs:
                    env[var] = getattr(values, accessor)(param)
                for var, expr in derived_specs:
                    env[var] = _model_expr(expr, env)
                result = {field: _model_expr(expr, env) for field, expr in field_specs}
                if not held:
                    return result
                return (held if _model_expr(test, env) else low), result

            self._spec(name, params, first_line, fn)

    @property
    def calcs(self) -> tuple[Calc, ...]:
        """Registered calculators in declaration order."""
        return tuple(self._rows)


def _pair_operand(token: str, a: Decimal, b: Decimal) -> Decimal:
    """One side of a pair verdict test: a, b, a number, or a scaled a/b."""
    if token[0] in "ab" and (len(token) == 1 or token[1] in "*/+-"):
        base = a if token[0] == "a" else b
        if len(token) == 1:
            return base
        factor = Decimal(token[2:])
        if token[1] == "*":
            return base * factor
        if token[1] == "/":
            return base / factor
        if token[1] == "+":
            return base + factor
        return base - factor
    return Decimal(token)


def _pair_test(test: str, a: Decimal, b: Decimal) -> bool:
    """Evaluate a declared pair verdict test such as ``a>=b/2``."""
    for op in (">=", "<=", "==", "!=", ">", "<"):
        if op in test:
            left, right = test.split(op)
            lhs = _pair_operand(left, a, b)
            rhs = _pair_operand(right, a, b)
            if op == ">=":
                return lhs >= rhs
            if op == "<=":
                return lhs <= rhs
            if op == "==":
                return lhs == rhs
            if op == "!=":
                return lhs != rhs
            if op == ">":
                return lhs > rhs
            return lhs < rhs
    raise unusable("bad_pair_spec", f"cannot parse pair test {test!r}")


def _pair_value(mode: str, quantum: str, a: Decimal, b: Decimal) -> Decimal:
    """The single stated field of a pair calculator, exact Decimal."""
    if mode == "pct":
        return pct(a, b)
    if mode == "ratio":
        raw = a / b
    elif mode == "diff":
        raw = a - b
    elif mode == "sum":
        raw = a + b
    elif mode == "prod":
        raw = a * b
    elif mode == "first":
        raw = a
    else:
        raw = b
    return raw if quantum == "-" else v.quantize(raw, quantum)


def _model_assignments(spec: str) -> list[tuple[str, str]]:
    """Parse ``name=expr;name=expr`` declared model assignments."""
    if spec == "-":
        return []
    pairs = []
    for chunk in spec.split(";"):
        name, _, expr = chunk.partition("=")
        pairs.append((name.strip(), expr.strip()))
    return pairs


_MODEL_CALLS = {"pct", "ceil", "floor", "ratio", "abs", "min", "max", "len", "sum", "str", "int"}


def _model_expr(expr: str, env: dict[str, object]) -> object:
    """Evaluate one declared model expression over Decimal values.

    Only arithmetic, comparisons, boolean logic, conditional
    expressions and the named exact helpers are allowed; anything
    else refuses loudly instead of evaluating arbitrary code.
    """
    import ast
    import operator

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
    }

    def visit(node: ast.expr) -> object:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return Decimal(str(node.value))
            return node.value
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            raise unusable("bad_model_expr", f"unknown model name {node.id!r}")
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            return ops[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            value = visit(node.operand)
            if isinstance(node.op, ast.Not):
                return not value
            number = cast(Decimal, value)
            return -number if isinstance(node.op, ast.USub) else +number
        if isinstance(node, ast.BoolOp):
            values = [visit(item) for item in node.values]
            return all(values) if isinstance(node.op, ast.And) else any(values)
        if isinstance(node, ast.Compare):
            left = visit(node.left)
            for op, comparator in zip(node.ops, node.comparators, strict=True):
                right = visit(comparator)
                if not ops[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return visit(node.body if visit(node.test) else node.orelse)
        if isinstance(node, ast.Call):
            args = [visit(arg) for arg in node.args]
            if isinstance(node.func, ast.Attribute) and node.func.attr == "quantize":
                return v.quantize(
                    cast(Decimal, args[0]), cast(str, args[1]) if len(args) > 1 else "0.01"
                )
            if isinstance(node.func, ast.Name) and node.func.id in _MODEL_CALLS:
                helpers = {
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
                }
                return cast(Callable[..., object], helpers[node.func.id])(*args)
            if isinstance(node.func, ast.Name) and node.func.id == "Decimal":
                return Decimal(str(args[0]))
        raise unusable("bad_model_expr", f"unsupported model expression {expr!r}")

    return visit(tree)


def grouped(group: str) -> CalcGroup:
    """Bind a calculator group once so declared rows carry no repetition."""
    return CalcGroup(group)


def pct(part: Decimal, whole: Decimal) -> Decimal:
    if whole == 0:
        raise unusable("division_by_zero", "denominator must not be zero")
    return v.quantize(part * 100 / whole)


def ratio(part: Decimal, whole: Decimal, places: str = "0.0001") -> Decimal:
    if whole == 0:
        raise unusable("division_by_zero", "denominator must not be zero")
    return v.quantize(part / whole, places)


def paired_lengths(
    left: list[Decimal] | list[int], right: list[Decimal] | list[int], names: str
) -> int:
    """Refuse paired lists of different lengths; return the common length."""
    if len(left) != len(right):
        raise unusable(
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
    for k in range(1, accept_no + 1):
        term = term * lam / k
        prob += term
    return prob


def _convert(param: Param, raw: object) -> Decimal | int | str:
    if param.kind == "decimal":
        return v.decimal_range(raw, param.name, "0", "100000000", allow_zero=True)
    if param.kind == "signed":
        return v.decimal_range(raw, param.name, "-100000000", "100000000", allow_zero=True)
    if param.kind == "int":
        return v.nonnegative_int(raw, param.name, high=100_000_000)
    if param.kind == "bp":
        return v.bp_range(raw, param.name)
    if param.kind == "money":
        return v.money_range(raw, param.name, allow_zero=True)
    if param.kind == "text":
        return v.require_text(raw, param.name, max_len=100)
    raise unusable("bad_param_kind", f"unknown parameter kind {param.kind!r}")


def registry() -> dict[str, Calc]:
    from stitchledger.calc_finance import FINANCE_CALCS
    from stitchledger.calc_planning import PLANNING_CALCS
    from stitchledger.calc_production import PRODUCTION_CALCS
    from stitchledger.calc_quality import QUALITY_CALCS

    calcs = PRODUCTION_CALCS + QUALITY_CALCS + FINANCE_CALCS + PLANNING_CALCS
    by_name = {calc.name: calc for calc in calcs}
    if len(by_name) != len(calcs):
        raise unusable("duplicate_calc", "calculator registry has duplicate names")
    return by_name


def list_calcs(group: str = "") -> dict[str, object]:
    list_calcs_rows = [
        {
            "name": calc.name,
            "group": calc.group,
            "params": [param.name for param in calc.params],
            "summary": calc.summary,
        }
        for calc in sorted(registry().values(), key=lambda item: (item.group, item.name))
        if not group or calc.group == group
    ]
    return {"total": len(list_calcs_rows), "rows": list_calcs_rows}


def calc_payload(result: CalcResult, name: str = "calculator") -> dict[str, object]:
    """Wrap a calculator result in its verdict envelope, once.

    Direct callers of a calculator function (fabric inspection
    scoring through four_point) share this home with run_calc so a
    (verdict, fields) pair renders identically on both paths.
    """
    if isinstance(result, tuple):
        verdict, fields = result
        if not verdict:
            raise unusable("empty_verdict", f"{name} returned an empty verdict", calc=name)
        return {**fields, "verdict": verdict}
    return result


def run_calc(name: str, raw: dict[str, object]) -> dict[str, object]:
    calc = registry().get(name)
    if calc is None:
        raise unusable("unknown_calc", f"unknown calculator {name!r}", calc=name)
    declared = {param.name for param in calc.params}
    unknown = sorted(set(raw) - declared)
    if unknown:
        raise unusable(
            "unknown_param", f"{name} has no parameter(s): {', '.join(unknown)}", calc=name
        )
    values = Values()
    for param in calc.params:
        if param.name in raw and raw[param.name] not in (None, ""):
            values[param.name] = _convert(param, raw[param.name])
        elif param.default:
            values[param.name] = _convert(param, param.default)
        elif param.required:
            raise unusable("blank_field", f"{param.name} is required for {name}", field=param.name)
    return {"calc": name, "group": calc.group, **calc_payload(calc.fn(values), name)}
