"""Exact Decimal SQL functions and aggregates for SQLite.

Decimal quantities are stored as text so no binary float ever
enters a sum; these functions keep arithmetic, rounding and
comparison in Decimal end to end and answer exact text.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol, cast


def _dec(value: object) -> Decimal | None:
    """One SQL value as an exact Decimal; NULL stays NULL.

    Decimal quantities are stored as text so no binary float ever
    enters a sum. A stored value that is not a decimal is a corrupt
    ledger: the conversion raises and the CLI boundary renders the
    typed database envelope instead of silently treating it as zero
    the way ``CAST(... AS REAL)`` would.
    """
    if value is None:
        return None
    return Decimal(str(value))


def _dec_text(value: Decimal) -> str:
    """Exact decimal as plain text, trailing zeros trimmed, never exponent."""
    if value == 0:
        return "0"
    return format(value.normalize(), "f")


class _DecimalAggregate(Protocol):
    """SQLite aggregate returning exact decimal text (or NULL).

    The typeshed aggregate protocol narrows ``finalize`` to ``int``;
    SQLite itself accepts text, which is the whole point here --
    exact decimals travel as text, never as binary floats. The cast
    at registration states the runtime contract honestly.
    """

    def step(self, value: object) -> None: ...

    def finalize(self) -> str | None: ...


class _DecSum:
    """``dec_sum(x)``: exact SUM over text decimals, NULL when no rows."""

    def __init__(self) -> None:
        self.total: Decimal | None = None

    def step(self, value: object) -> None:
        number = _dec(value)
        if number is not None:
            self.total = number if self.total is None else self.total + number

    def finalize(self) -> str | None:
        return None if self.total is None else _dec_text(self.total)


class _DecAvg(_DecSum):
    """``dec_avg(x[, places])``: exact mean, NULL when no rows.

    AVG() answers a binary float and CAST(... AS INTEGER) truncates
    the mean; this aggregate keeps the mean in Decimal end to end,
    skipping NULLs the way AVG does. Places defaults to two; a
    stated places rounds the exact mean once, never through a
    two-place intermediate.
    """

    def __init__(self) -> None:
        super().__init__()
        self.count = 0
        self.places = 2

    def step(self, value: object, places: object = 2) -> None:
        self.places = int(str(places))
        if _dec(value) is not None:
            self.count += 1
        super().step(value)

    def finalize(self) -> str | None:
        if not self.count or self.total is None:
            return None
        mean = self.total / self.count
        quantum = Decimal(1).scaleb(-self.places)
        return format(mean.quantize(quantum, rounding=ROUND_HALF_UP), "f")


class _DecExtreme:
    """``dec_max(x)`` / ``dec_min(x)``: exact extreme, NULL when no rows."""

    def __init__(self, *, largest: bool) -> None:
        self.largest = largest
        self.best: Decimal | None = None

    def step(self, value: object) -> None:
        number = _dec(value)
        if number is None:
            return
        if self.best is None or (number > self.best if self.largest else number < self.best):
            self.best = number

    def finalize(self) -> str | None:
        return None if self.best is None else _dec_text(self.best)


def _dec_mul(*values: object) -> str | None:
    """``dec_mul(a, b, ...)``: exact product, NULL if any factor is NULL."""
    product = Decimal(1)
    for value in values:
        number = _dec(value)
        if number is None:
            return None
        product *= number
    return _dec_text(product)


def _dec_div(numerator: object, denominator: object) -> str | None:
    """``dec_div(a, b)``: exact quotient; NULL for NULL or zero divisor."""
    top, bottom = _dec(numerator), _dec(denominator)
    if top is None or bottom is None or bottom == 0:
        return None
    return _dec_text(top / bottom)


def _dec_sub(left: object, right: object) -> str | None:
    """``dec_sub(a, b)``: exact difference, NULL if either side is NULL."""
    first, second = _dec(left), _dec(right)
    if first is None or second is None:
        return None
    return _dec_text(first - second)


def _dec_round(value: object, places: object) -> str | None:
    """``dec_round(x, n)``: half-up quantize keeping the stated scale."""
    number = _dec(value)
    if number is None or places is None:
        return None
    quantum = Decimal(1).scaleb(-int(str(places)))
    return format(number.quantize(quantum, rounding=ROUND_HALF_UP), "f")


def _dec_collate(left: object, right: object) -> int:
    """``COLLATE DEC``: order text decimals by value, not lexicographically."""
    first, second = Decimal(str(left)), Decimal(str(right))
    return (first > second) - (first < second)


def register_decimal_sql(conn: sqlite3.Connection) -> None:
    """Install the exact-decimal SQL surface on one connection.

    Boards and reports aggregate metres, kilograms, minutes and
    consumption with ``dec_sum``/``dec_avg``/``dec_max``/``dec_mul``/``dec_div``/
    ``dec_sub``/``dec_round`` and compare or order with
    ``COLLATE DEC``; ``CAST(... AS REAL)`` is banned because binary
    floats silently round the ledger's exact quantities.
    """
    create_aggregate = cast(
        Callable[[str, int, Callable[[], _DecimalAggregate]], None], conn.create_aggregate
    )
    create_aggregate("dec_sum", 1, _DecSum)
    create_aggregate("dec_avg", -1, _DecAvg)
    create_aggregate("dec_max", 1, lambda: _DecExtreme(largest=True))
    create_aggregate("dec_min", 1, lambda: _DecExtreme(largest=False))
    conn.create_function("dec_mul", -1, _dec_mul)
    conn.create_function("dec_div", 2, _dec_div)
    conn.create_function("dec_sub", 2, _dec_sub)
    conn.create_function("dec_round", 2, _dec_round)
    conn.create_collation("DEC", _dec_collate)
