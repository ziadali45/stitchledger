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
from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_expr import (
    KJ_PER_KWH,
    PER_METRE,
    PI,
    STEAM_MJ_PER_KG,
    TEX_PER_NE,
    WATER_KJ_PER_LITRE_DEGREE,
    bath_litres,
    ceil,
    floor,
    model_assignments,
    model_expr,
    pair_test,
    pair_value,
    paired_lengths,
    pct,
    poisson_acceptance,
    ratio,
    tex_from_ne,
)
from stitchledger.errors import fail, out_of_range, refuse

# Declared calculator arithmetic lives in calc_expr and is
# re-exported here: calculator modules import one engine home.
__all__ = [
    "KJ_PER_KWH",
    "PER_METRE",
    "PI",
    "STEAM_MJ_PER_KG",
    "TEX_PER_NE",
    "WATER_KJ_PER_LITRE_DEGREE",
    "bath_litres",
    "ceil",
    "floor",
    "paired_lengths",
    "pct",
    "poisson_acceptance",
    "ratio",
    "tex_from_ne",
]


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
                fail("bad_list", f"{name} has a blank entry", field=name)
            entries.append(v.decimal_range(text, name, "0", "100000000", allow_zero=True))
        if not entries:
            fail("bad_list", f"{name} must name at least one value", field=name)
        return entries

    def int_list(self, name: str) -> list[int]:
        """Comma-separated whole-number parameter for counts and minutes."""
        counts: list[int] = []
        for entry in self.decimal_list(name):
            if entry != entry.to_integral_value():
                fail("bad_list", f"{name} entries must be whole numbers", field=name)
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
        fail("bad_param_spec", f"cannot parse calculator parameter {spec!r}")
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
                fail("bad_pair_spec", f"cannot parse pair row {row!r}")
            pair_test(test, Decimal(1), Decimal(1))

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
                verdict = held if pair_test(test, a, b) else low
                return verdict, {field: pair_value(mode, quantum, a, b)}

            self._spec(name, params, summary, fn)

    def models(self, *rows: str) -> None:
        """Declare pure-arithmetic calculators from expression rows.

        Row grammar: ``name|params|reads|derived|verdict|fields|
        summary`` where reads are ``var:accessor:param`` entries,
        derived and fields are ``name=expr`` entries separated by
        semicolons (a derived entry ``!exit:code:message:field:test`` is a guard
        refusing with that code when its test holds), and verdict is
        ``held low test``, ``=expr`` for a computed verdict, or ``-``.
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
            derived_specs = [
                ("guard", chunk[1:]) if chunk.startswith("!") else ("assign", chunk)
                for chunk in ([] if derived == "-" else derived.split(";"))
            ]
            field_specs = model_assignments(fields)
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
                verdict: str = verdict,
            ) -> CalcResult:
                env: dict[str, object] = {}
                for var, accessor, param in read_specs:
                    if accessor.endswith("+dec"):
                        env[var] = Decimal(getattr(values, accessor[:-4])(param))
                    else:
                        env[var] = getattr(values, accessor)(param)
                for kind, chunk in derived_specs:
                    if kind == "guard":
                        parts = chunk.split(":", 4)
                        if len(parts) == 4:  # guard rows declared before the field segment
                            parts.insert(3, "")
                        exit_code, code, message, field, guard_test = parts
                        if model_expr(guard_test, env):
                            details = {"field": field} if field else {}
                            if exit_code == "1":
                                refuse(code, message, **details)
                            fail(code, message, **details)
                    else:
                        var, _, expr = chunk.partition("=")
                        env[var.strip()] = model_expr(expr.strip(), env)
                result = {field: model_expr(expr, env) for field, expr in field_specs}
                if verdict.startswith("="):
                    return str(model_expr(verdict[1:], env)), result
                if not held:
                    return result
                return (held if model_expr(test, env) else low), result

            self._spec(name, params, first_line, fn)

    @property
    def calcs(self) -> tuple[Calc, ...]:
        """Registered calculators in declaration order."""
        return tuple(self._rows)


def grouped(group: str) -> CalcGroup:
    """Bind a calculator group once so declared rows carry no repetition."""
    return CalcGroup(group)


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
    fail("bad_param_kind", f"unknown parameter kind {param.kind!r}")


def registry() -> dict[str, Calc]:
    from stitchledger.calc_finance import FINANCE_CALCS
    from stitchledger.calc_planning import PLANNING_CALCS
    from stitchledger.calc_production import PRODUCTION_CALCS
    from stitchledger.calc_quality import QUALITY_CALCS

    calcs = PRODUCTION_CALCS + QUALITY_CALCS + FINANCE_CALCS + PLANNING_CALCS
    by_name = {calc.name: calc for calc in calcs}
    if len(by_name) != len(calcs):
        fail("duplicate_calc", "calculator registry has duplicate names")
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
            fail("empty_verdict", f"{name} returned an empty verdict", calc=name)
        return {**fields, "verdict": verdict}
    return result


def run_calc(name: str, raw: dict[str, object]) -> dict[str, object]:
    calc = registry().get(name)
    if calc is None:
        fail("unknown_calc", f"unknown calculator {name!r}", calc=name)
    declared = {param.name for param in calc.params}
    unknown = sorted(set(raw) - declared)
    if unknown:
        fail("unknown_param", f"{name} has no parameter(s): {', '.join(unknown)}", calc=name)
    values = Values()
    for param in calc.params:
        if param.name in raw and raw[param.name] not in (None, ""):
            values[param.name] = _convert(param, raw[param.name])
        elif param.default:
            values[param.name] = _convert(param, param.default)
        elif param.required:
            fail("blank_field", f"{param.name} is required for {name}", field=param.name)
    return {"calc": name, "group": calc.group, **calc_payload(calc.fn(values), name)}
