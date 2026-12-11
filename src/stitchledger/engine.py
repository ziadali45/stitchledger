"""Declared calculator engine: a decorator row over one distinct function.

New planning arithmetic is a ``@C("params")`` declaration plus the
function under it, never a copied command module. The calculator name
derives from the function name (``demurrage_cost`` -> ``demurrage-cost``)
unless declared, and the summary is the docstring's first line.
Parameters are validated exactly (Decimal/int/basis-points/money/text)
before the function runs; unknown or missing inputs fail loudly.
"""

from __future__ import annotations

import re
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
    paired_lengths,
    pct,
    poisson_acceptance,
    ratio,
    tex_from_ne,
)
from stitchledger.calc_model_expr import model_assignments, model_expr, validate_model_expr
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

    def text(self, name: str) -> str:
        return str(self[name])

    def text_list(self, name: str) -> list[str]:
        """Comma-separated text parameter, blanks dropped."""
        return [part.strip() for part in str(self[name]).split(",") if part.strip()]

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

    def positive_list(self, name: str) -> list[Decimal]:
        """Decimal list whose every entry must be a real quantity."""
        entries = self.decimal_list(name)
        if any(entry <= 0 for entry in entries):
            raise out_of_range(f"{name} entries must be positive", field=name)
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
    module: str = ""


# Every function calculator registers here as its module loads, tagged
# with that module, so a family export states calcs_from(__name__)
# instead of each module binding its own registrar object.
_REGISTERED: list[Calc] = []


def calcs_from(module: str) -> tuple[Calc, ...]:
    """Function calculators declared in one module, in order."""
    return tuple(calc for calc in _REGISTERED if calc.module == module)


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


_CALC_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# Values accessors a declared read may name, with optional +dec wrap.
_READ_ACCESSORS = frozenset({
    "decimal", "integer", "positive", "positive_int", "nonnegative_int",
    "bp_frac", "text", "text_list", "decimal_list", "int_list",
})


def _declared_params(params: str, owner: str) -> tuple[Param, ...]:
    declared = tuple(_param(spec) for spec in params.split())
    names = [param.name for param in declared]
    if len(set(names)) != len(names):
        fail("bad_model_row", f"{owner} declares a parameter twice")
    for param in declared:
        if not _IDENT.match(param.name):
            fail("bad_model_row", f"{owner} parameter {param.name!r} is not a name")
    return declared


def _read_specs(
    reads: str, declared: tuple[Param, ...], owner: str
) -> list[tuple[str, str, str]]:
    """Parse declared reads: ``var:accessor:param`` or positional.

    The positional form ``var:accessor`` reads the parameter declared
    at the same position in the params segment, so a row whose reads
    follow declaration order states each parameter name once (in
    params) instead of twice; the accessor stays explicit because it
    carries the validation rule. Rows reading out of order keep the
    full form naming their parameter.
    """
    param_names = {param.name for param in declared}
    specs: list[tuple[str, str, str]] = []
    for index, token in enumerate(reads.split(",")):
        parts = token.split(":")
        if len(parts) == 2:
            var, accessor = parts
            if index >= len(declared):
                fail("bad_model_row", f"{owner} positional read {token!r} has no parameter")
            param = declared[index].name
        elif len(parts) == 3:
            var, accessor, param = parts
        else:
            fail("bad_model_row", f"{owner} read {token!r} is not var:accessor[:param]")
        if not _IDENT.match(var):
            fail("bad_model_row", f"{owner} read variable {var!r} is not a name")
        if accessor.removesuffix("+dec") not in _READ_ACCESSORS:
            fail("bad_model_row", f"{owner} read accessor {accessor!r} does not exist")
        if param not in param_names:
            fail("bad_model_row", f"{owner} reads undeclared parameter {param!r}")
        specs.append((var, accessor, param))
    return specs


# Quantized field shorthand: ``name~`` / ``name~0.0001`` quantizes the
# same-named derived value, ``name~=expr`` / ``name~0.0001=expr``
# quantizes an expression, at the stated quantum or the default.
_QUANTIZED_FIELD = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)~(\d+(?:\.\d+)?)?(?:=(.*))?$", re.S)


def _expand_fields(fields: str) -> str:
    """Expand quantized-field shorthand to ``v.quantize`` assignments."""
    expanded = []
    for chunk in fields.split(";"):
        match = _QUANTIZED_FIELD.match(chunk)
        if match is None:
            expanded.append(chunk)
            continue
        name, quantum, expr = match.groups()
        call = f"v.quantize({expr if expr is not None else name}"
        if quantum:
            call += f", '{quantum}'"
        expanded.append(f"{name}={call})")
    return ";".join(expanded)


def _validate_model_row(
    name: str, params: str, reads: str, derived: str, verdict: str, fields: str, summary: str
) -> tuple[Param, ...]:
    """Refuse a declared row typo at registration, not first call.

    Reads must name a declared parameter through a real accessor,
    derived and field expressions may only use names bound before
    them, guards carry a real exit/code, and the summary states what
    the calculator answers. The grammar itself is validated by the
    evaluator's registration mirror.
    """
    if not _CALC_NAME.match(name):
        fail("bad_model_row", f"calculator name {name!r} is not kebab-case")
    if not summary.strip():
        fail("bad_model_row", f"{name} declares no summary")
    declared = _declared_params(params, name)
    env: set[str] = set()
    for var, _accessor, _param in _read_specs(reads, declared, name):
        env.add(var)
    for chunk in [] if derived == "-" else derived.split(";"):
        if chunk.startswith("!"):
            parts = chunk[1:].split(":", 4)
            if len(parts) == 4:
                parts.insert(3, "")
            if len(parts) != 5 or parts[0] not in ("1", "2") or not _IDENT.match(parts[1]):
                fail("bad_model_row", f"{name} guard {chunk!r} is malformed")
            validate_model_expr(parts[4], env)
        else:
            var, sep, expr = chunk.partition("=")
            if not sep or not _IDENT.match(var.strip()):
                fail("bad_model_row", f"{name} derived {chunk!r} is not name=expr")
            validate_model_expr(expr.strip(), env)
            env.add(var.strip())
    if verdict.startswith("="):
        validate_model_expr(verdict[1:], env)
    elif verdict != "-":
        verdict_parts = verdict.split(" ", 2)
        if len(verdict_parts) != 3 or not all(
            _IDENT.match(part) for part in verdict_parts[:2]
        ):
            fail("bad_model_row", f"{name} verdict {verdict!r} is malformed")
        validate_model_expr(verdict_parts[2], env)
    field_names: set[str] = set()
    for field, expr in model_assignments(_expand_fields(fields)):
        if not _IDENT.match(field) or field in field_names:
            fail("bad_model_row", f"{name} field {field!r} is malformed or repeated")
        field_names.add(field)
        validate_model_expr(expr, env)
        env.add(field)
    return declared


class CalcGroup:
    """A calculator group registrar: ``@C("params")`` over each function."""

    def __init__(self, group: str) -> None:
        self.group = group
        self._rows: list[Calc] = []

    def _register(
        self,
        name: str,
        params: str,
        summary: str,
        fn: CalcFn,
        module: str = "",
    ) -> Calc:
        """The one registration path: function and model rows alike."""
        calc = Calc(
            name=name,
            group=self.group,
            params=_declared_params(params, name),
            fn=fn,
            summary=summary,
            module=module,
        )
        self._rows.append(calc)
        return calc

    def __call__(self, params: str, *, name: str = "") -> Callable[[CalcFn], CalcFn]:
        def register(fn: CalcFn) -> CalcFn:
            # Summary is the function docstring: one home per text.
            doc = (fn.__doc__ or "").strip()
            summary = doc.splitlines()[0] if doc else ""
            calc = self._register(
                name or fn.__name__.replace("_", "-"), params, summary, fn, fn.__module__
            )
            _REGISTERED.append(calc)
            return fn

        return register

    def models(self, *rows: str) -> None:
        """Declare pure-arithmetic calculators from expression rows.

        Row grammar: ``name|params|reads|derived|verdict|fields|
        summary`` where reads are ``var:accessor`` entries in params
        order (or ``var:accessor:param`` when reading out of order),
        derived and fields are ``name=expr`` entries separated by
        semicolons (a derived entry ``!exit:code:message:field:test`` is a guard
        refusing with that code when its test holds; a field
        ``name~quantum=expr`` is the quantized assignment
        ``name=v.quantize(expr, 'quantum')``, quantum and ``=expr``
        each optional), and verdict is
        ``held low test``, ``=expr`` for a computed verdict, or ``-``.
        Expressions are evaluated by the safe Decimal evaluator
        below, never ``eval``; the arithmetic shape lives here once
        and each family states only its distinct model as data.
        """
        for row in rows:
            segments = row.split("|", 6)
            if len(segments) != 7:
                fail("bad_model_row", f"declared row {row[:60]!r} has no seven segments")
            name, params, reads, derived, verdict, fields, summary = segments
            declared = _validate_model_row(
                name, params, reads, derived, verdict, fields, summary
            )
            read_specs = _read_specs(reads, declared, name)
            derived_specs = [
                ("guard", chunk[1:]) if chunk.startswith("!") else ("assign", chunk)
                for chunk in ([] if derived == "-" else derived.split(";"))
            ]
            field_specs = model_assignments(_expand_fields(fields))
            if verdict == "-" or verdict.startswith("="):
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

            self._register(name, params, first_line, fn)

    @property
    def calcs(self) -> tuple[Calc, ...]:
        """Registered calculators in declaration order."""
        return tuple(self._rows)


def grouped(group: str) -> CalcGroup:
    """Bind a calculator group once so declared rows carry no repetition."""
    return CalcGroup(group)


# The four group binders live here once; family modules import the
# binder for their group instead of spelling the binding per module.
production = grouped("production")
quality = grouped("quality")
finance = grouped("finance")
planning = grouped("planning")


def model_rows(group: str, *rows: str) -> tuple[Calc, ...]:
    """Register one family's declared model rows under its group.

    A pure model family states only its rows; the registrar binding
    lives here once instead of being spelled in every family module.
    """
    registrar = CalcGroup(group)
    registrar.models(*rows)
    return registrar.calcs


@dataclass(frozen=True, kw_only=True)
class Comparison:
    """One two-parameter a/b comparison calculator, keyword-declared.

    ``params`` is the usual parameter spec for the two inputs, read
    as ``a`` and ``b`` in order; ``held`` and ``low`` are the
    verdicts when ``test`` holds or not, and ``field`` is the single
    result assignment over ``a``/``b``. Reads derive from the
    parameter kinds (decimal -> positive, bp -> integer+dec, int ->
    positive_int+dec) unless ``reads`` names both accessors, for
    the rows where zero is a real reading.
    """

    name: str
    params: str
    held: str
    low: str
    test: str
    field: str
    summary: str
    reads: str = ""


# Default a/b read accessor per parameter-spec kind suffix.
_COMPARISON_READS = {"": "positive", "bp": "integer+dec", "i": "positive_int+dec"}


def _comparison_row(entry: Comparison) -> str:
    specs = entry.params.split()
    if len(specs) != 2:
        fail("bad_model_row", f"{entry.name} comparison needs two parameters, not {len(specs)}")
    names = []
    accessors = entry.reads.split()
    if accessors and len(accessors) != 2:
        fail("bad_model_row", f"{entry.name} reads names {len(accessors)} accessor(s), not two")
    for spec in specs:
        name, _, kind = spec.partition("=")[0].partition(":")
        names.append(name)
        if not entry.reads:
            if kind not in _COMPARISON_READS:
                fail("bad_model_row", f"{entry.name} parameter {spec!r} needs explicit reads")
            accessors.append(_COMPARISON_READS[kind])
    return (
        f"{entry.name}|{entry.params}|a:{accessors[0]}:{names[0]},b:{accessors[1]}:{names[1]}|-|"
        f"{entry.held} {entry.low} {entry.test}|{entry.field}|{entry.summary}"
    )


def comparison_rows(group: str, *rows: str | Comparison) -> tuple[Calc, ...]:
    """Register a family mixing a/b comparisons with plain model rows.

    A comparison states only what differs between calculators --
    name, parameters, verdicts, test, field and summary -- instead
    of repeating the reads/derived row shape per calculator. Plain
    rows pass through unchanged, so registration order is exactly
    declaration order either way.
    """
    return model_rows(
        group, *(_comparison_row(row) if isinstance(row, Comparison) else row for row in rows)
    )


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
