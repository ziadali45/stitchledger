"""Shared skeleton for the read-only analysis modes.

Buyer lifetime, machine health, style profit and the carbon plan
each shape rows from exact legs, total those legs, band a score
and answer a verdict by precedence.  That skeleton lives here
once; what a leg means, which thresholds apply and which verdict
wins stay stated in each caller.  Rendering is half-up at stated
places, and an absent leg renders as ``None``, never as zero.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import TypeVar

from stitchledger import validate as v

T = TypeVar("T")
R = TypeVar("R")


def maybe(value: T | None, render: Callable[[T], R]) -> R | None:
    """Render a leg that may be absent; absence stays ``None``."""
    return None if value is None else render(value)


def money_text(cents: int | None) -> str | None:
    return maybe(cents, v.format_money)


def date_text(value: date | None) -> str | None:
    return maybe(value, date.isoformat)


def decimal_text(value: Decimal | None, places: str = "0.01") -> str | None:
    """Exact Decimal as display text, half-up at stated places."""
    return maybe(value, lambda amount: str(v.quantize(amount, places)))


def fraction_text(value: Fraction | None, places: str) -> str | None:
    """Exact rational as display text, half-up at stated places.

    Rounding the magnitude and re-signing keeps half-up meaning
    away from zero for a negative leg, as Decimal half-up does.
    """
    if value is None:
        return None
    units = value / Fraction(Decimal(places))
    magnitude = abs(units)
    whole = magnitude.numerator // magnitude.denominator
    if magnitude - whole >= Fraction(1, 2):
        whole += 1
    rounded = Decimal(whole) * Decimal(places)
    return str(-rounded if units < 0 else rounded)


def percent_text(part: int | None, whole: int) -> str | None:
    """Percentage text for a leg that may be absent."""
    return maybe(part, lambda amount: v.percent_text(amount, whole))


def quotient_text(numerator: int | Decimal | None,
                  denominator: int | Decimal | None, places: str = "0.01") -> str | None:
    """Per-unit text; an absent leg or empty base states ``None``."""
    if numerator is None or not denominator:
        return None
    return decimal_text(Decimal(numerator) / Decimal(denominator), places)


def cents(value: Decimal) -> int:
    """Exact cents, half-up (away from zero on a negative leg)."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fx_cents(amount_cents: int, rate: Decimal) -> int:
    """Cents converted at a stated rate, half-up once on the leg."""
    return cents(Decimal(amount_cents) * rate)


def total(items: Iterable[object], field: str) -> int:
    """Sum one integer leg over shaped rows or accumulators.

    The leg must be present on every item: a total over an absent
    leg is the caller's stated ``None``, never a silent zero here.
    """
    result = 0
    for item in items:
        value = item[field] if isinstance(item, Mapping) else getattr(item, field)
        assert isinstance(value, int) and not isinstance(value, bool)
        result += value
    return result


def count_where(items: Iterable[T], predicate: Callable[[T], bool]) -> int:
    return sum(1 for item in items if predicate(item))


def pluck(items: Iterable[object], field: str) -> list[object]:
    """One field from every row or accumulator, in order."""
    return [item[field] if isinstance(item, Mapping) else getattr(item, field)
            for item in items]


def band_of(value: int | Decimal, thresholds: Sequence[tuple[int | Decimal, str]],
            default: str) -> str:
    """First band whose floor the value reaches, else the default."""
    for floor, band in thresholds:
        if value >= floor:
            return band
    return default


def verdict_of(*checks: tuple[bool, str], default: str) -> str:
    """Verdict by stated precedence: first true check wins."""
    for applies, verdict in checks:
        if applies:
            return verdict
    return default

