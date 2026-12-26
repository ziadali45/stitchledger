"""Declared domain boards: one SQL query, declared entry fields.

A dated board is a set-based query plus three declarations -- the
entry fields shaped from each row, the verdict rule over the entries
and the board counts. This module owns that mechanics once: boards
declare SQL and expressions, never copy the fetch/shape/count loop.
Expressions run through the shared exact evaluator
(:mod:`stitchledger.calc_model_expr`) over row columns and named helpers;
anything outside its grammar refuses loudly. Row values arriving as
binary floats refuse: exact quantities are integers, text or Decimal
aggregates, never REAL.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from functools import wraps
from inspect import Parameter, Signature, signature
from typing import Protocol, cast

from stitchledger import validate as v
from stitchledger.board_helpers import (
    _cap_rows,
    _column_totals,
    _entry_helpers,
    _helpers,
    _is_int,
    _row_helpers,
    _shape_entries,
    _validate_board_row,
)
from stitchledger.calc_model_expr import (
    MODEL_HELPERS,
    model_assignments,
    model_expr,
    validate_model_expr,
)
from stitchledger.errors import fail
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, Value


class _SortKey(Protocol):
    """A board sort expression answers a comparable key tuple."""

    def __lt__(self, other: _SortKey) -> bool: ...


def _exact_rows(session: Session, sql: str, params: tuple[Value, ...]) -> list[dict[str, object]]:
    """Fetch board rows, refusing binary floats: exact or nothing."""
    fetched_rows = session.fetchall(sql, params)
    for fetched_row in fetched_rows:
        for column, value in fetched_row.items():
            if isinstance(value, float):
                fail("bad_row_value", f"column {column} is not exact", column=column)
    return fetched_rows


def _verdict_text(value: object) -> str:
    """A board verdict expression must answer the verdict string."""
    if not isinstance(value, str):
        fail("bad_board_verdict", "board verdict expression must answer text")
    return value


def _bound_value(value: object) -> Value:
    """One SQL placeholder value: text, integer or null, never float."""
    if value is None or isinstance(value, str):
        return value
    if _is_int(value):
        return value
    fail("bad_board_row", f"board parameter {value!r} cannot bind exactly")


def _board_env(
    helpers: dict[str, object],
    extra: dict[str, object] | None,
    entries: list[Payload],
    intermediates: list[Payload],
    **named: object,
) -> dict[str, object]:
    """Expression environment verdict and count rules share."""
    return {
        **helpers,
        **(extra or {}),
        **_entry_helpers(entries),
        "intermediates": intermediates,
        **named,
    }


def _verdict_and_counts(
    verdict: str, counts: str, board_env: dict[str, object]
) -> tuple[str, dict[str, object]]:
    """Evaluate the verdict rule and every count rule over entries."""
    return _verdict_text(model_expr(verdict, board_env)), {
        name: model_expr(expr, board_env) for name, expr in model_assignments(counts)
    }


def _run_board(
    session: Session,
    sql: str,
    params: tuple[Value, ...],
    fields: str,
    verdict: str,
    counts: str,
    *,
    shape_helpers: dict[str, object],
    expr_helpers: dict[str, object],
    extra: dict[str, object] | None,
    limit: int | None,
    sort_by: str = "",
    keep: str = "",
    named: dict[str, object] | None = None,
) -> tuple[str, list[Payload], dict[str, object], Payload]:
    """The fetch/shape/verdict/count/cap loop both board kinds share.

    ``shape_helpers`` shape each row (dated boards add ``as_of``);
    ``expr_helpers`` serve sort, keep, verdict and count expressions.
    Returns verdict, emitted page, count values and cap values; the
    caller states them in its own payload shape. The page is cut
    last: verdict and counts see the whole book, so capping emitted
    rows cannot change them.
    """
    _validate_board_row(fields, verdict, counts, sort_by, keep)
    field_specs = model_assignments(fields)
    rows = _exact_rows(session, sql, params)
    totals = _column_totals(rows)

    def shape(shape_rows: list[dict[str, object]]) -> tuple[list[Payload], list[Payload]]:
        return _shape_entries(shape_rows, field_specs, shape_helpers, extra, totals)

    entries, intermediates = shape(rows)
    if sort_by:
        # Field expressions are pure, so shaping again in sorted
        # order keeps `prior` cumulative over the emitted order.
        paired = sorted(
            zip(rows, entries, intermediates, strict=True),
            key=lambda triple: cast(
                _SortKey,
                model_expr(sort_by, {**expr_helpers, **(extra or {}), **triple[1], **triple[2]}),
            ),
        )
        entries, intermediates = shape([row for row, _, _ in paired])
    board_env = _board_env(expr_helpers, extra, entries, intermediates, **(named or {}))
    verdict_value, count_values = _verdict_and_counts(verdict, counts, board_env)
    shown = (
        [entry for entry in entries if model_expr(keep, {**expr_helpers, **(extra or {}), **entry})]
        if keep
        else entries
    )
    page, cap_values = _cap_rows(shown, limit)
    return verdict_value, page, count_values, cap_values


def declared_board(
    session: Session,
    as_of: date,
    sql: str,
    params: tuple[Value, ...],
    fields: str,
    verdict: str,
    counts: str = "",
    *,
    sort_by: str = "",
    keep: str = "",
    extra: dict[str, object] | None = None,
    limit: int | None = None,
) -> Payload:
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
    while counting the whole book. Emitted rows are capped (see
    :func:`stitchledger.board_helpers._cap_rows`): ``limit`` below
    the cap is honoured, above it clamped with ``truncated``
    stated, and the payload states ``total``/``returned``/
    ``truncated`` over the rows eligible to emit. The cap bounds
    emitted output, not fetch memory -- the query still fetches
    the whole book, and verdict and counts are computed over it
    before the page is cut.
    """
    helpers = _helpers(as_of)
    verdict_value, page, count_values, cap_values = _run_board(
        session,
        sql,
        params,
        fields,
        verdict,
        counts,
        shape_helpers={**helpers, "as_of": as_of},
        expr_helpers=helpers,
        extra=extra,
        limit=limit,
        sort_by=sort_by,
        keep=keep,
        named={"as_of": as_of},
    )
    return board_payload(as_of, page, verdict_value, **count_values, **cap_values)


def declared_rows(
    session: Session,
    sql: str,
    bound: tuple[Value, ...],
    fields: str,
    verdict: str,
    counts: str = "",
    *,
    extra: dict[str, object] | None = None,
    limit: int | None = None,
) -> BoardResult:
    """Run one undated declared board: query, shape entries, verdict.

    The tuple-board counterpart of :func:`declared_board` for domain
    boards that answer ``(verdict, fields)`` without an as-of date:
    fields shape each row, verdict and counts see the shaped entries
    and their aggregates, ``extra`` carries stated parameters (a
    target, a period) into every expression; counts state which of
    them the answer repeats. The
    fetch/shape/count loop lives here once instead of being copied
    into every hand board. Emitted rows are capped exactly as in
    :func:`declared_board`: ``limit`` below the cap honoured,
    above it clamped with ``truncated`` stated, verdict and counts
    whole-book, and the cap bounds emitted output, not fetch
    memory.
    """
    helpers = _row_helpers()
    verdict_value, page, count_values, cap_values = _run_board(
        session,
        sql,
        bound,
        fields,
        verdict,
        counts,
        shape_helpers=helpers,
        expr_helpers=helpers,
        extra=extra,
        limit=limit,
    )
    return verdict_value, {"rows": page, **count_values, **cap_values}


def board(
    sql: str,
    fields: str,
    verdict: str,
    counts: str = "",
    *,
    params: tuple[Value, ...] | None = None,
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
    scaffolding repeated at every board call site. A board
    parameter named ``limit`` is the emitted-row limit: honoured
    below the central cap, clamped to it above, with the payload
    stating ``total``/``returned``/``truncated`` either way. A
    board whose query also binds that limit fetches only that
    many rows -- fetch semantics are the board's declaration and
    stay unchanged; the cap bounds what is emitted from what was
    fetched and shaped.
    """

    _validate_board_row(fields, verdict, counts, sort_by, keep)
    declared_params = ("as_of",) * sql.count("?") if params is None else params

    def decorate(fn: Callable[..., object]) -> Callable[..., Payload]:
        def run(session: Session, *, as_of: date, **kwargs: object) -> Payload:
            for name, param in signature(fn).parameters.items():
                if (
                    name not in ("session", "as_of")
                    and name not in kwargs
                    and param.default is not param.empty
                ):
                    kwargs[name] = param.default
            derived = fn(session, as_of=as_of, **kwargs)
            if isinstance(derived, dict):
                kwargs.update(derived)
            bound = tuple(
                _bound_value(
                    as_of.isoformat()
                    if param == "as_of"
                    else kwargs[param]
                    if isinstance(param, str) and param in kwargs
                    else param
                )
                for param in declared_params
            )
            return declared_board(
                session,
                as_of,
                sql,
                bound,
                fields,
                verdict,
                counts,
                sort_by=sort_by,
                keep=keep,
                extra=dict(kwargs),
                limit=cast("int | None", kwargs.get("limit")),
            )

        wraps(fn)(run)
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
    """ISO first-of-month starting a stated month window ending now.

    Calendar arithmetic, not 31-day steps: a six-month window ending
    in March starts in October, however short February was.
    """
    window = int(months)
    if window < 1:
        fail("bad_board_row", f"month window {months!r} is not positive")
    month_index = as_of.year * 12 + (as_of.month - 1) - (window - 1)
    return date(month_index // 12, month_index % 12 + 1, 1).isoformat()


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
        if (
            not sep
            or not name.isidentifier()
            or name in seen
            or name in ("session", "as_of")
            or kind not in ("int", "decimal", "str")
            or (range_sep and (kind == "str" or not dots or not low or not high))
        ):
            fail("bad_board_row", f"board parameter {item!r} is malformed or repeated")
        seen.add(name)
        parsed.append((name, kind, default if default_sep else None, low, high))
    return parsed


def board_row(
    name: str,
    query: str,
    entry_fields: str,
    verdict_rule: str,
    count_rules: str = "",
    *,
    params: tuple[Value, ...] | None = None,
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
                # A stated limit above the emitted-row cap is
                # clamped by the cap, with truncation stated in
                # the payload, not refused here; its lower bound
                # still refuses with the stated range, unchanged.
                if low and not (param_name == "limit" and number >= int(low)):
                    number = v.require_range(number, param_name, int(low), int(high))
                values[param_name] = number
            elif kind == "decimal":
                values[param_name] = (
                    v.decimal_range(raw, param_name, low, high)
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
                param_name, Parameter.KEYWORD_ONLY, annotation=annotation, default=stated_default
            )
        )
    vars(declared)["__signature__"] = Signature(signature_params, return_annotation=Payload)
    decorate = board(
        query, entry_fields, verdict_rule, count_rules, params=params, sort_by=sort_by, keep=keep
    )
    run = decorate(declared)
    run.__name__ = name
    run.__doc__ = doc
    vars(run)["__signature__"] = signature(declared)
    return run
