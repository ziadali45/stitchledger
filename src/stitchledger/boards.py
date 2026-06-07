"""Declared domain boards: one SQL query, declared entry fields.

A dated board is a set-based query plus three declarations -- the
entry fields shaped from each row, the verdict rule over the entries
and the board counts. This module owns that mechanics once: boards
declare SQL and expressions, never copy the fetch/shape/count loop.
Expressions run through the shared exact evaluator
(:mod:`stitchledger.calc_expr`) over row columns and named helpers;
anything outside its grammar refuses loudly. Row values arriving as
binary floats refuse: exact quantities are integers, text or Decimal
aggregates, never REAL.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from inspect import Parameter, Signature, signature
from typing import cast

from stitchledger import validate as v
from stitchledger.calc_model_expr import (
    MODEL_HELPERS,
    model_assignments,
    model_expr,
    validate_model_expr,
)
from stitchledger.dates import add_business_days, business_days_between
from stitchledger.errors import fail
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session


def _pct_of(part: object, whole: object) -> Decimal:
    """Exact accept-style percentage, zero when nothing was decided."""
    denominator = Decimal(str(whole))
    if denominator == 0:
        return Decimal(0)
    return v.quantize(Decimal(str(part)) * 100 / denominator)


def ageing_bucket(days_overdue: int) -> str:
    """Ageing bucket for an overdue-day count (not due, then widening)."""
    for limit, name in ((0, "not_due"), (7, "1_7"), (30, "8_30"), (90, "31_90")):
        if days_overdue <= limit:
            return name
    return "over_90"


def peak_deviation(values: list[Decimal], baseline: Decimal) -> Decimal:
    """Largest cumulative deviation from baseline, floored at zero."""
    running = Decimal(0)
    peak = Decimal(0)
    for value in values:
        running += value - baseline
        peak = max(peak, running)
    return peak


def _row_helpers() -> dict[str, object]:
    """Named exact helpers every declared row expression may call."""
    return {"q": v.quantize,
        "dec": lambda value: Decimal(str(value)),
        "pct_of": _pct_of,
        "pct_text": v.percent_text,
        "ageing_bucket": ageing_bucket,
        "peak_deviation": peak_deviation,
        "str_map": lambda pairs: {name: str(value) for name, value in pairs},
        "text_list": lambda value: value.split("\x1f") if value else [],
        "take": lambda values, count: values[: int(count)],
    }


def _helpers(as_of: date) -> dict[str, object]:
    """Named exact helpers every declared board expression may call."""
    return { **_row_helpers(),
        "date_of": lambda value: v.parse_date(value, "date"),
        "days_to": lambda value: (v.parse_date(value, "date") - as_of).days,
        "days_since": lambda value: (as_of - v.parse_date(value, "date")).days,
        "between": lambda start, end: (
            (v.parse_date(end, "date") - v.parse_date(start, "date")).days
        ),
        "as_of_text": as_of.isoformat(),
        "date_plus": lambda days: (as_of + timedelta(days=int(days))).isoformat(),
        "business_date_plus": lambda days: add_business_days(
            as_of, int(days)
        ).isoformat(),
        "business_days_between": lambda start, end: business_days_between(
            v.parse_date(start, "date"), v.parse_date(end, "date")
        ),
        "business_days_to": lambda value: business_days_between(
            as_of, v.parse_date(value, "date")
        ),
        "business_days_until": lambda value: business_days_between(
            as_of - timedelta(days=1), v.parse_date(value, "date")
        ),
        "shift_date": lambda value, days: (
            v.parse_date(value, "date") + timedelta(days=int(days))
        ).isoformat(),
    }


def _total(entries: list[Payload]) -> Callable[[str], int | Decimal]:
    """Sum one entry field, staying integer when every value is."""

    def total(field: str) -> int | Decimal:
        values = [entry[field] for entry in entries if entry.get(field) is not None]
        if all(isinstance(value, int) and not isinstance(value, bool) for value in values):
            return sum(cast("list[int]", values))
        return sum((Decimal(str(value)) for value in values), Decimal(0))

    return total


def _entry_helpers(entries: list[Payload]) -> dict[str, object]:
    """Aggregates over shaped entries for verdict and count rules."""
    return {"entries": entries,
        "n_state": lambda state: sum(1 for entry in entries if entry.get("state") == state),
        "total": _total(entries),
        "vals": lambda field: [entry[field] for entry in entries],
        "state_vals": lambda state, field: [
            entry[field] for entry in entries if entry.get("state") == state
        ],
        "n_where": lambda field, value: sum(
            1 for entry in entries if entry.get(field) == value
        ),
        "total_where": lambda field, value, summed: _total(
            [entry for entry in entries if entry.get(field) == value]
        )(summed),
        "counts_where": lambda field, values: {
            value: sum(1 for entry in entries if entry.get(field) == value)
            for value in values
        },
        "names_where": lambda field, value, name: [
            entry[name] for entry in entries if entry.get(field) == value
        ],
        "sorted_unique": lambda values: sorted(set(values)),
        "first_where": lambda field, value: next(
            (entry for entry in entries if entry.get(field) == value), None
        ),
        "counts_by": lambda field: { value: sum(1 for entry in entries if entry.get(field) == value)
            for value in dict.fromkeys(entry[field] for entry in entries)
        },
        # Sum one field grouped by another: cross-currency money
        # totals state per-currency sums, never one mixed total.
        "totals_by": lambda field, summed: {
            value: _total([e for e in entries if e.get(field) == value])(summed)
            for value in sorted({str(e[field]) for e in entries})
        },
    }


def _column_totals(rows: list[dict[str, object]]) -> dict[str, object]:
    """Integer column totals, so a field can state its share of the board."""
    totals: dict[str, object] = {}
    for row in rows:
        for column, value in row.items():
            if isinstance(value, int) and not isinstance(value, bool):
                totals[f"total_{column}"] = cast(int, totals.get(f"total_{column}", 0)) + value
    return totals


def _shape_entries(
    rows: list[dict[str, object]],
    field_specs: list[tuple[str, str]],
    helpers: dict[str, object],
    extra: dict[str, object] | None,
    totals: dict[str, object],
) -> tuple[list[Payload], list[Payload]]:
    """Shape each row through the declared fields, in row order.

    Underscore fields are intermediates later fields may use, never
    emitted; ``prior`` carries intermediates of rows already shaped
    so a board can state cumulative quantities without a Python loop.
    """
    entries: list[Payload] = []
    intermediates: list[Payload] = []
    for row in rows:
        env: dict[str, object] = {
            **helpers,
            **(extra or {}),
            **totals,
            **row,
            "prior": list(intermediates),
        }
        entry: Payload = {}
        intermediate: Payload = {}
        for name, expr in field_specs:
            value = model_expr(expr, env)
            env[name] = value
            if name.startswith("_"):
                intermediate[name] = value
            else:
                entry[name] = value
        entries.append(entry)
        intermediates.append(intermediate)
    return entries, intermediates


def _validate_board_row(fields: str, verdict: str, counts: str, sort_by: str, keep: str) -> None:
    """Refuse a board expression typo at declaration, not first run.

    Row columns are only known at query time, so free names stay
    open; call targets do not -- a mistyped helper or an expression
    outside the evaluator grammar fails where the board is declared.
    Field names must be unique identifiers (underscore intermediates
    included), as later fields and counts address them by name.
    """
    callables = (
        set(MODEL_HELPERS) | set(_helpers(date.min)) | set(_entry_helpers([]))
    )
    seen: set[str] = set()
    for name, expr in model_assignments(fields):
        if not name.replace("_", "a").isalnum() or name in seen:
            fail("bad_board_row", f"board field {name!r} is malformed or repeated")
        seen.add(name)
        validate_model_expr( expr, seen, open_names=True, callables=callables, code="bad_board_row"
        )
    for expr in (verdict, sort_by, keep):
        if expr:
            validate_model_expr(
                expr, seen, open_names=True, callables=callables, code="bad_board_row"
            )
    for name, expr in model_assignments(counts):
        if not name.replace("_", "a").isalnum():
            fail("bad_board_row", f"board count {name!r} is not a name")
        validate_model_expr( expr, seen, open_names=True, callables=callables, code="bad_board_row"
        )


def declared_board(session: Session, as_of: date,
    sql: str,
    params: tuple[object, ...],
    fields: str,
    verdict: str,
    counts: str = "", *,
    sort_by: str = "",
    keep: str = "",
    extra: dict[str, object] | None = None) -> Payload:
    """Run one declared board: query, shape entries, verdict, counts.

    ``fields`` and ``counts`` are ``name=expr;...`` assignments (a
    bare name takes the same-named column; an underscore-prefixed
    field is an intermediate later fields may use, never emitted);
    ``verdict`` is one expression answering the verdict string. Field
    expressions see the row columns, ``as_of`` and the exact helpers;
    verdict and count expressions see ``entries`` and its aggregates.
    ``extra`` carries board parameters (thresholds, horizons) into
    every expression. ``sort_by`` is an entry expression for boards
    whose order is not the query order. ``keep`` is an entry
    expression filtering the emitted rows; verdict and counts still
    see every entry, so a board can report only its exceptions
    while counting the whole book.
    """
    _validate_board_row(fields, verdict, counts, sort_by, keep)
    field_specs = model_assignments(fields)
    rows = session.fetchall(sql, params)  # type: ignore[arg-type]
    for row in rows:
        for column, value in row.items():
            if isinstance(value, float):
                fail("bad_row_value", f"column {column} is not exact", column=column)
    totals = _column_totals(rows)

    def shape(shape_rows: list[dict[str, object]]) -> tuple[list[Payload], list[Payload]]:
        return _shape_entries(
            shape_rows, field_specs, {**_helpers(as_of), "as_of": as_of}, extra, totals
        )

    entries, intermediates = shape(rows)
    if sort_by:
        # Field expressions are pure, so shaping again in sorted
        # order keeps `prior` cumulative over the emitted order.
        paired = sorted(
            zip(rows, entries, intermediates, strict=True),
            key=lambda triple: model_expr(
                sort_by, {**_helpers(as_of), **(extra or {}), **triple[1], **triple[2]}
            ),  # type: ignore[arg-type,return-value]
        )
        entries, intermediates = shape([row for row, _, _ in paired])
    board_env: dict[str, object] = { **_helpers(as_of), **(extra or {}),
        **_entry_helpers(entries),
        "intermediates": intermediates,
        "as_of": as_of,
    }
    verdict_value = model_expr(verdict, board_env)
    if not isinstance(verdict_value, str):
        fail("bad_board_verdict", "board verdict expression must answer text")
    count_values = {name: model_expr(expr, board_env) for name, expr in model_assignments(counts)}
    shown = (
        [
            entry
            for entry in entries
            if model_expr(keep, {**_helpers(as_of), **(extra or {}), **entry})
        ]
        if keep
        else entries
    )
    return board_payload(as_of, shown, verdict_value, **count_values)


def declared_rows(session: Session, sql: str,
    bound: tuple[object, ...],
    fields: str,
    verdict: str,
    counts: str = "", *,
    extra: dict[str, object] | None = None) -> BoardResult:
    """Run one undated declared board: query, shape entries, verdict.

    The tuple-board counterpart of :func:`declared_board` for domain
    boards that answer ``(verdict, fields)`` without an as-of date:
    fields shape each row, verdict and counts see the shaped entries
    and their aggregates, ``extra`` carries stated parameters (a
    target, a period) into every expression; counts state which of
    them the answer repeats. The
    fetch/shape/count loop lives here once instead of being copied
    into every hand board.
    """
    _validate_board_row(fields, verdict, counts, "", "")
    rows = session.fetchall(sql, bound)  # type: ignore[arg-type]
    for row in rows:
        for column, value in row.items():
            if isinstance(value, float):
                fail("bad_row_value", f"column {column} is not exact", column=column)
    entries, intermediates = _shape_entries(
        rows, model_assignments(fields), _row_helpers(), extra, _column_totals(rows)
    )
    board_env: dict[str, object] = { **_row_helpers(), **(extra or {}),
        **_entry_helpers(entries),
        "intermediates": intermediates,
    }
    verdict_value = model_expr(verdict, board_env)
    if not isinstance(verdict_value, str):
        fail("bad_board_verdict", "board verdict expression must answer text")
    count_values = {
        name: model_expr(expr, board_env) for name, expr in model_assignments(counts)
    }
    return verdict_value, {"rows": entries, **count_values}


def board( sql: str, fields: str,
    verdict: str,
    counts: str = "", *,
    params: tuple[object, ...] | None = None,
    sort_by: str = "",
    keep: str = "",
) -> Callable[[Callable[..., object]], Callable[..., Payload]]:
    """Declare one board on its function: SQL, fields, verdict, counts.

    The decorated function keeps the board's signature and docstring;
    its body validates board parameters (thresholds, horizons) and
    nothing else. ``params`` names bind from ``as_of`` or those
    parameters; literal values pass through. When ``params`` is
    omitted every SQL placeholder binds ``as_of`` -- the dated-board
    convention -- so a board states params only when a placeholder
    binds a derived parameter or literal instead. The mechanics --
    session, fetch, shaping, payload -- live here once instead of
    scaffolding repeated at every board call site.
    """

    _validate_board_row(fields, verdict, counts, sort_by, keep)
    declared_params = ("as_of",) * sql.count("?") if params is None else params

    def decorate(fn: Callable[..., object]) -> Callable[..., Payload]:
        def run(session: Session, *, as_of: date, **kwargs: object) -> Payload:
            for name, param in signature(fn).parameters.items():
                if ( name not in ("session", "as_of")
                    and name not in kwargs
                    and param.default is not param.empty ):
                    kwargs[name] = param.default
            derived = fn(session, as_of=as_of, **kwargs)
            if isinstance(derived, dict):
                kwargs.update(derived)
            bound = tuple(
                as_of.isoformat()
                if param == "as_of"
                else kwargs[param]
                if isinstance(param, str) and param in kwargs
                else param
                for param in declared_params
            )
            return declared_board(
                session, as_of, sql, bound, fields, verdict, counts,
                sort_by=sort_by, keep=keep, extra=dict(kwargs),
            )

        run.__wrapped__ = fn  # type: ignore[attr-defined]
        run.__name__ = fn.__name__
        run.__doc__ = fn.__doc__
        return run

    return decorate


def _day_modifier(days: int, sign: str) -> str:
    """SQLite date modifier for a stated day count, sign included."""
    if sign not in ("+", "-"):
        fail("bad_board_row", f"day modifier sign {sign!r} is not + or -")
    return f"{sign}{int(days)} days"


def _date_shift(as_of: date, days: int) -> str:
    """ISO date a stated number of days from the board date."""
    return (as_of + timedelta(days=int(days))).isoformat()


def _month_start(as_of: date, months: int) -> str:
    """ISO first-of-month starting a stated month window ending now."""
    return (as_of.replace(day=1) - timedelta(days=31 * (int(months) - 1))).replace(
        day=1
    ).isoformat()


_DERIVE_HELPERS: dict[str, object] = {
    **MODEL_HELPERS,
    "day_modifier": _day_modifier,
    "date_shift": _date_shift,
    "month_start": _month_start,
}


def _parse_board_params(spec: str) -> list[tuple[str, str, str | None, str, str]]:
    """Parse ``name:kind[=default][:low..high];...`` board parameters.

    Kinds are ``int``, ``decimal`` and ``str``; a range bounds an int
    or decimal parameter. A malformed declaration refuses at
    registration with ``bad_board_row``, like every board typo.
    """
    parsed: list[tuple[str, str, str | None, str, str]] = []
    seen: set[str] = set()
    for item in spec.split(";"):
        item = item.strip()
        if not item:
            continue
        name, sep, rest = item.partition(":")
        kind_default, range_sep, bounds = rest.partition(":")
        kind, default_sep, default = kind_default.partition("=")
        low, dots, high = bounds.partition("..")
        if ( not sep
            or not name.isidentifier()
            or name in seen
            or name in ("session", "as_of")
            or kind not in ("int", "decimal", "str")
            or (range_sep and (kind == "str" or not dots or not low or not high)) ):
            fail("bad_board_row", f"board parameter {item!r} is malformed or repeated")
        seen.add(name)
        parsed.append((name, kind, default if default_sep else None, low, high))
    return parsed


def board_row( name: str,
    query: str,
    entry_fields: str,
    verdict_rule: str,
    count_rules: str = "", *,
    params: tuple[object, ...] | None = None,
    sort_by: str = "",
    keep: str = "",
    doc: str = "",
    board_params: str = "",
    derive: str = "",
    derive_fn: Callable[..., dict[str, object]] | None = None,
) -> Callable[..., Payload]:
    """Declare one dated board as a row, with no scaffolding function.

    A board whose parameters only need stated validation -- a kind,
    a default, a range -- and stated derived values states that
    declaration here instead of repeating a decorated function whose
    body is the same validate-and-derive shape per board. The row
    carries the board name and its help text; the signature the
    command adapter derives arguments from is built from the stated
    parameters. ``derive`` is ``name=expr;...`` over the validated
    parameters and ``as_of``, validated at registration like every
    board expression. Boards whose parameters need a query or a
    bespoke rule keep the :func:`board` decorator and its function.
    """
    declared_params = _parse_board_params(board_params)
    derive_specs = model_assignments(derive) if derive else []
    known = {"as_of", *(param[0] for param in declared_params)}
    for derive_name, derive_expr in derive_specs:
        if not derive_name.isidentifier():
            fail("bad_board_row", f"board derive {derive_name!r} is not a name")
        validate_model_expr(
            derive_expr, known, callables=set(_DERIVE_HELPERS), code="bad_board_row"
        )
        known.add(derive_name)

    def declared(session: Session, *, as_of: date, **kwargs: object) -> dict[str, object]:
        """Validate stated parameters and derive stated values."""
        values: dict[str, object] = {}
        for param_name, kind, _default, low, high in declared_params:
            raw = kwargs[param_name]
            if kind == "int":
                number = v.parse_int(raw, param_name)
                values[param_name] = (
                    v.require_range(number, param_name, int(low), int(high)) if low else number
                )
            elif kind == "decimal":
                values[param_name] = ( v.decimal_range(raw, param_name, low, high)
                    if low
                    else v.parse_decimal(raw, param_name)
                )
            else:
                values[param_name] = v.require_text(raw, param_name)
        env: dict[str, object] = {**_DERIVE_HELPERS, **values, "as_of": as_of}
        for derive_name, derive_expr in derive_specs:
            values[derive_name] = model_expr(derive_expr, env)
            env[derive_name] = values[derive_name]
        if derive_fn is not None:
            # Bespoke derivation (a query, a capacity model) stays a
            # named function; the row still owns signature and board.
            values.update(derive_fn(session, as_of=as_of, **values))
        return values

    signature_params = [
        Parameter("session", Parameter.POSITIONAL_OR_KEYWORD, annotation=Session),
        Parameter("as_of", Parameter.KEYWORD_ONLY, annotation=date),
    ]
    for param_name, kind, default, _low, _high in declared_params:
        annotation = "int" if kind == "int" else "str"
        stated_default: object = Parameter.empty
        if default is not None:
            stated_default = int(default) if kind == "int" else default
        signature_params.append(
            Parameter(
                param_name,
                Parameter.KEYWORD_ONLY,
                annotation=annotation,
                default=stated_default,
            )
        )
    declared.__signature__ = Signature(  # type: ignore[attr-defined]
        signature_params, return_annotation=Payload
    )
    decorate = board(
        query, entry_fields, verdict_rule, count_rules,
        params=params, sort_by=sort_by, keep=keep,
    )
    run = decorate(declared)
    run.__name__ = name
    run.__doc__ = doc
    run.__signature__ = declared.__signature__  # type: ignore[attr-defined]
    return run
