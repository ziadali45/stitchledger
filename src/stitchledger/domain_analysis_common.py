"""Shared skeleton for the read-only analysis modes.

Buyer lifetime, machine health, style profit and the carbon plan
each shape rows from exact legs, total those legs, band a score
and answer a verdict by precedence.  That skeleton lives here
once; what a leg means, which thresholds apply and which verdict
wins stay stated in each caller.  Rendering is half-up at stated
places, and an absent leg renders as ``None``, never as zero.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from typing import TypeVar

from stitchledger import validate as v
from stitchledger.errors import fail, refuse

T = TypeVar("T")
R = TypeVar("R")
K = TypeVar("K")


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


def _field(item: object, field: str) -> object:
    return item[field] if isinstance(item, Mapping) else getattr(item, field)


def total(items: Iterable[object], field: str) -> int:
    """Sum one integer leg over shaped rows or accumulators.

    The leg must be present on every item: a total over an absent
    leg is the caller's stated ``None``, never a silent zero here.
    """
    result = 0
    for item in items:
        value = _field(item, field)
        if not isinstance(value, int) or isinstance(value, bool):
            raise TypeError(f"total leg {field!r} must be an integer, got {value!r}")
        result += value
    return result


def count_where(items: Iterable[T], predicate: Callable[[T], bool]) -> int:
    return sum(1 for item in items if predicate(item))


def pluck(items: Iterable[object], field: str) -> list[object]:
    """One field from every row or accumulator, in order."""
    return [_field(item, field) for item in items]


def field_totals(items: Sequence[object], *fields: str,
                 prefix: str = "total_") -> dict[str, int]:
    """Declared integer totals over shaped rows, in stated order.

    Boards foot several legs the same way; naming the legs once
    keeps each total the sum of the rows above it, under the
    ``total_<leg>`` key the payload has always used (or the bare
    leg name when ``prefix`` is empty).
    """
    return {f"{prefix}{field}": total(items, field) for field in fields}


def decimal_total(items: Iterable[object], field: str) -> Decimal:
    """Sum one exact leg stated as Decimal or display text.

    Shaped rows carry some legs as rendered text; totalling the
    rendered legs (not the unrounded sources) is what makes the
    stated total foot from the rows a reader can see.
    """
    return sum((Decimal(str(_field(item, field))) for item in items), Decimal(0))


def has_value(items: Iterable[object], field: str, value: object) -> bool:
    """Whether any shaped row states ``value`` for ``field``."""
    return any(_field(item, field) == value for item in items)


def names_where(items: Iterable[object], field: str, value: object,
                name_field: str) -> list[object]:
    """Names of the rows stating ``value`` for ``field``, in order."""
    return [_field(item, name_field) for item in items if _field(item, field) == value]


def grouped(items: Iterable[T], key: Callable[[T], K]) -> dict[K, list[T]]:
    """Rows grouped by a stated key, first-seen key order kept."""
    groups: dict[K, list[T]] = {}
    for item in items:
        groups.setdefault(key(item), []).append(item)
    return groups


def band_of(value: int | Decimal, thresholds: Sequence[tuple[int | Decimal, str]],
            default: str) -> str:
    """First band whose floor the value reaches, else the default."""
    for floor, band in thresholds:
        if value >= floor:
            return band
    return default


def band_at_most(value: int | Decimal, thresholds: Sequence[tuple[int | Decimal, str]],
                 default: str) -> str:
    """First band whose ceiling the value stays within, else default.

    Ageing buckets are ceilings (at most 30 days, at most 60),
    where score bands are floors; stating the table either way
    keeps the boundary comparisons in one home.
    """
    for ceiling, band in thresholds:
        if value <= ceiling:
            return band
    return default


def verdict_of(*checks: tuple[bool, str], default: str) -> str:
    """Verdict by stated precedence: first true check wins."""
    for applies, verdict in checks:
        if applies:
            return verdict
    return default


def q2(value: Decimal) -> str:
    """Exact Decimal as display text at two places, half-up."""
    return str(v.quantize(value))


def q3(value: Decimal) -> str:
    """Exact Decimal as display text at three places, half-up."""
    return str(v.quantize(value, "0.001"))


def q4(value: Decimal) -> str:
    """Exact Decimal as display text at four places, half-up."""
    return str(v.quantize(value, "0.0001"))


def number_text(value: float | Decimal | None, places: str = "0.01") -> str | None:
    """A fitted float or exact Decimal as display text, half-up.

    Floats enter through their shortest repr, so a fit's stated
    figure carries no binary tail; an absent leg stays ``None``.
    """
    if value is None:
        return None
    exact = value if isinstance(value, Decimal) else Decimal(str(value))
    return str(v.quantize(exact, places))


def decimal_fields(places: str = "0.01",
                   **values: float | Decimal | None) -> dict[str, str | None]:
    """Declared display legs at one precision, in stated order.

    A row stating several quantities at the same places names
    each leg once; absence stays ``None`` per leg, never zero.
    """
    return {name: number_text(value, places) for name, value in values.items()}


@contextmanager
def precise(precision: int = 50) -> Iterator[None]:
    """Exact Decimal arithmetic at a stated precision.

    Fits and logarithms state fifty digits so display rounding,
    never the working precision, decides the last stated place.
    """
    with localcontext() as context:
        context.prec = precision
        yield


# Normal-approximation multiplier for the prediction interval. It is
# stated, not hidden: with few periods the interval is indicative,
# and the residual scale beside it shows how noisy the fit was.
_INTERVAL_Z = Decimal("1.96")


@dataclass(frozen=True)
class Fit:
    """One series' least-squares trend and horizon projection."""

    slope: Decimal
    intercept: Decimal
    r_squared: Decimal
    residual_rmse: Decimal
    max_abs_residual: Decimal
    forecasts: tuple[tuple[Decimal, Decimal, Decimal], ...]

    @property
    def direction(self) -> str:
        return verdict_of((self.slope > 0, "rising"), (self.slope < 0, "falling"),
                          default="flat")

    def summary(self) -> dict[str, object]:
        return {
            "slope_per_bucket": q4(self.slope),
            "intercept": q4(self.intercept),
            "r_squared": q4(self.r_squared),
            "residual_rmse": q4(self.residual_rmse),
            "max_abs_residual": q4(self.max_abs_residual),
            "direction": self.direction,
        }


def least_squares(xs: list[int], ys: list[Decimal], future_xs: list[int]) -> Fit:
    """Least-squares trend over stated x positions, exact Decimal.

    ``xs`` need not be contiguous: an absent bucket keeps its
    neighbours at their true distance. A constant series is fitted
    perfectly; R-squared is declared 1 there rather than dividing
    by a zero total variance. Residual standard error with n-2
    degrees of freedom drives the prediction interval; RMSE (over
    n) is the plainer typical miss reported beside it.
    """
    n = len(xs)
    with precise():
        x_mean = Decimal(sum(xs)) / n
        y_mean = sum(ys, Decimal(0)) / n
        sxx = sum(((Decimal(x) - x_mean) ** 2 for x in xs), Decimal(0))
        sxy = sum(
            ((Decimal(x) - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True)),
            Decimal(0),
        )
        slope = sxy / sxx
        intercept = y_mean - slope * x_mean
        residuals = [y - (intercept + slope * x) for x, y in zip(xs, ys, strict=True)]
        ss_res = sum((residual**2 for residual in residuals), Decimal(0))
        ss_tot = sum(((y - y_mean) ** 2 for y in ys), Decimal(0))
        r_squared = Decimal(1) - ss_res / ss_tot if ss_tot else Decimal(1)
        std_error = (ss_res / (n - 2)).sqrt() if n > 2 else Decimal(0)
        forecasts: list[tuple[Decimal, Decimal, Decimal]] = []
        for x in future_xs:
            point = intercept + slope * x
            leverage = (Decimal(1) + Decimal(1) / n + (Decimal(x) - x_mean) ** 2 / sxx).sqrt()
            half = _INTERVAL_Z * std_error * leverage
            forecasts.append((point, point - half, point + half))
        return Fit(
            slope=slope,
            intercept=intercept,
            r_squared=r_squared,
            residual_rmse=(ss_res / n).sqrt(),
            max_abs_residual=max(abs(residual) for residual in residuals),
            forecasts=tuple(forecasts),
        )


def refuse_bad_requirement(message: str, **details: object) -> None:
    """Refuse an unusable requirement, the analysis modes' refusal."""
    refuse("bad_requirement", message, **details)


def spec_entries(spec: str) -> list[str]:
    """Comma-separated spec entries; an unstated spec has none."""
    return spec.split(",") if spec.strip() else []


def refuse_mode_parameters(
    stated: Mapping[str, object], defaults: Mapping[str, object], mode: str
) -> None:
    """Refuse parameters stated for the other mode, never ignore them.

    A mistyped mode must not answer the wrong question: any stated
    value differing from its declared default names the mode it
    needs, in stated order.
    """
    ignored = [name for name, value in stated.items() if value != defaults[name]]
    if ignored:
        refuse_bad_requirement(f"{', '.join(ignored)} need mode={mode}", parameters=ignored)


def require_mode(mode: str, default: str, other: str) -> None:
    """Refuse a mode that is neither the default nor the other mode."""
    if mode not in (default, other):
        refuse_bad_requirement(f"mode must be {default} or {other}, got {mode!r}")


def mode_result(mode: str, *, default: str, other: str, stated: Mapping[str, object],
                defaults: Mapping[str, object], run_default: Callable[[], R],
                run_other: Callable[[], R]) -> R:
    """Dispatch a two-mode wrapper, refusing other-mode parameters.

    The default mode answers its board unchanged and refuses any
    stated other-mode parameter rather than silently ignoring it;
    an unknown mode refuses before either board runs.
    """
    if mode == default:
        refuse_mode_parameters(stated, defaults, other)
        return run_default()
    require_mode(mode, default, other)
    return run_other()


def supplied_value(raw: object, default: object) -> bool:
    """Whether a caller stated a value differing from its default.

    Text stating the default (``"7"`` for ``7``) is not supplied:
    the CLI hands some parameters through as text either way.
    """
    return raw != default and str(raw).strip() != str(default)


def fail_if_supplied(
    checks: Iterable[tuple[str, bool]], code: str, message: str, *, also: bool = False
) -> None:
    """Fail when other-mode parameters are stated in the default mode.

    ``checks`` names each parameter and whether it was supplied;
    ``also`` is an unlisted trigger (a horizon or grace stated
    beside the named series) that refuses without naming itself
    in ``fields``, as those boards have always reported it.
    """
    supplied = [name for name, is_supplied in checks if is_supplied]
    if supplied or also:
        fail(code, message, fields=supplied)
