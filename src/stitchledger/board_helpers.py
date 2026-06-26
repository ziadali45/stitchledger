"""Named exact helpers declared board expressions may call.

Entry shaping, column totals and registration-time validation for
declared boards live here; :mod:`stitchledger.boards` owns the
fetch/shape/count mechanics that use them.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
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
from stitchledger.render import Payload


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


def _totals_by(
    entries: list[Payload],
    field: str,
    summed: str,
    where_field: str | None = None,
    where_values: tuple[object, ...] = (),
) -> dict[str, int | Decimal]:
    """Sum one field grouped by another, optionally over a subset.

    Cross-currency money totals state per-currency sums, never one
    mixed total. A filtered total still names every group present on
    the board, zero-filled, so a stage or horizon with no money in a
    currency reads as zero there rather than vanishing.
    """
    chosen = [
        entry
        for entry in entries
        if where_field is None or entry.get(where_field) in where_values
    ]
    return {
        value: _total([e for e in chosen if str(e[field]) == value])(summed)
        for value in sorted({str(e[field]) for e in entries})
    }


def _amounts_by(totals: dict[str, int]) -> dict[str, str]:
    """Formatted amount per group for a per-currency cents total."""
    return {value: v.format_money(cents) for value, cents in totals.items()}


def _share_pct_by(part: dict[str, int], extra: dict[str, int]) -> dict[str, str]:
    """Share of part in part plus extra, per group, exact percent text.

    A group with nothing in either side is fully inside by default,
    matching the single-total share this replaces.
    """
    return {
        value: v.percent_text(
            part.get(value, 0), part.get(value, 0) + extra.get(value, 0), zero="100.00"
        )
        for value in sorted(set(part) | set(extra))
    }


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
        "totals_by": lambda field, summed: _totals_by(entries, field, summed),
        "totals_by_where": lambda field, summed, where_field, where_values: _totals_by(
            entries, field, summed, where_field, tuple(where_values)
        ),
        # Presence, not magnitude: a verdict over mixed-currency
        # amounts may ask whether any is positive, never how much
        # they add to across currencies.
        "any_positive": lambda field: any(
            Decimal(str(entry.get(field) or 0)) > 0 for entry in entries
        ),
        "amounts_by": _amounts_by,
        "share_pct_by": _share_pct_by,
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
