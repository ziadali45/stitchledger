"""Weibull failure analysis and horizon forecast.

Failure times are gaps between completed breakdowns, with install as the origin of the
first gap; the still-running gap to the as-of date is right-censored -- the machine
survived at least that long, real evidence about the tail that must not be dropped or
treated as a failure. Dates are day-resolution, so a same-day repeat has a zero gap: it
counts toward breakdowns, MTBF and downtime, but a zero cannot enter a log-likelihood,
so it is excluded from the fit and counted in the payload rather than nudged to one day.
One distribution is pooled across the fleet (per-machine samples are too small to fit
separately), so rows differ by current age, MTBF and MTTR; a fleet mixing very different
kinds should read the fit as an average. Preventive jobs do not reset age: the ledger
does not record whether a visit renewed the machine.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import NamedTuple

from stitchledger import validate as v
from stitchledger.errors import StitchError, fail, refuse
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int

# Confidence bands by failures fitted: below eight, the shape is dominated by the
# largest gap, so the forecast is labelled low-confidence, not dressed up as a finding.
LOW_CONFIDENCE_FAILURES = 8
MODERATE_CONFIDENCE_FAILURES = 20
# Shape bands around beta 1 (exponential, constant hazard), so 1.05 is not wear-out.
EARLY_FAILURE_BETA = 0.8
WEAR_OUT_BETA = 1.25
# Own MTTR is used only from this many breakdowns; below that fleet MTTR is less noisy
# and the row states which source was used.
OWN_MTTR_MIN_BREAKDOWNS = 3
MAX_HORIZON_DAYS = 365


class WeibullFit(NamedTuple):
    """Two-parameter Weibull fit: shape beta, scale eta in days.

    S(t) = exp(-(t/eta)^beta); eta is the characteristic life at which about 63% of
    lives have ended, not the mean.
    """

    beta: float
    eta_days: float
    failures: int
    censored: int

    @property
    def confidence(self) -> str:
        if self.failures < LOW_CONFIDENCE_FAILURES:
            return "low"
        if self.failures < MODERATE_CONFIDENCE_FAILURES:
            return "moderate"
        return "higher"

    @property
    def pattern(self) -> str:
        if self.beta < EARLY_FAILURE_BETA:
            return "early_failure"
        if self.beta > WEAR_OUT_BETA:
            return "wear_out"
        return "random"

    @property
    def mean_life_days(self) -> float:
        # E[T] = eta * Gamma(1 + 1/beta); only beta 1 makes it eta.
        return self.eta_days * math.gamma(1.0 + 1.0 / self.beta)

    @property
    def b10_life_days(self) -> float:
        # Age by which 10% of lives have failed: eta * (-ln 0.9)^(1/beta).
        return float(self.eta_days * (-math.log(0.9)) ** (1.0 / self.beta))


def fit_weibull(failure_days: Sequence[float], censored_days: Sequence[float] = ()) -> WeibullFit:
    """Maximum-likelihood Weibull fit with right-censoring.

    Exact two-parameter MLE: for a given shape beta the scale has the closed form
    eta = (sum of t^beta over failures and censored lives / failures)^(1/beta) --
    censored lives add exposure but no failure, which is how surviving machines pull
    the scale up. Substituting that profile scale leaves a one-dimensional score
    equation in beta, strictly decreasing, so bisection on the declared bracket finds
    the unique root; weights are relative to the largest time so t^beta cannot
    overflow. Refusals are typed, never clamped: no failures, a non-positive or
    non-finite time, a degenerate history (every gap equal and no censored life
    longer, where the MLE shape runs to infinity), or a root outside the bracket.
    """
    failures = [float(t) for t in failure_days]
    censored = [float(t) for t in censored_days]
    for t in failures + censored:
        if not math.isfinite(t) or t <= 0:
            fail(
                "out_of_range",
                f"failure and censored times must be positive days, got {t}",
                field="failure_days",
            )
    r = len(failures)
    if r == 0:
        refuse(
            "insufficient_failure_history",
            "no completed breakdown intervals to fit a failure distribution",
            failures=0,
            censored=len(censored),
        )
    if min(failures) == max(failures) and all(t <= failures[0] for t in censored):
        refuse(
            "degenerate_failure_history",
            "every failure interval is identical and no censored life is "
            "longer; the Weibull shape is unbounded for this history",
            failures=r,
            censored=len(censored),
            interval_days=failures[0],
        )
    all_times = failures + censored
    largest = max(all_times)
    log_failure_sum = sum(math.log(t) for t in failures)

    def score(beta: float) -> float:
        weights = [(t / largest) ** beta for t in all_times]
        weighted_log = sum(w * math.log(t) for w, t in zip(weights, all_times, strict=True)) / sum(
            weights
        )
        return r / beta + log_failure_sum - r * weighted_log

    low, high = 0.01, 100.0
    if score(low) <= 0 or score(high) >= 0:
        refuse(
            "weibull_fit_unbounded",
            "Weibull shape root lies outside the declared 0.01..100 bracket",
            failures=r,
            censored=len(censored),
        )
    # Bisection on the monotone score: exact to float precision.
    for _ in range(200):
        mid = (low + high) / 2
        if score(mid) > 0:
            low = mid
        else:
            high = mid
    beta = (low + high) / 2
    eta = largest * (sum((t / largest) ** beta for t in all_times) / r) ** (1.0 / beta)
    return WeibullFit(beta=beta, eta_days=eta, failures=r, censored=len(censored))


def _conditional_survival(age_days: float, days: float, fit: WeibullFit) -> float:
    """P(no failure in the next ``days`` | survived to ``age_days``).

    The exponent difference is checked in log space first so a machine far past its
    characteristic life returns a clean zero instead of overflowing in (t/eta)^beta.
    """
    if days <= 0:
        return 1.0
    end = age_days + days
    if fit.beta * math.log(end / fit.eta_days) > 60:
        # (end/eta)^beta exceeds e^60; unless the machine is already
        # deep in that regime at its current age with a negligible
        # increment, survival over the window is zero at float
        # precision. The increment check keeps that corner honest.
        if age_days <= 0 or fit.beta * math.log(age_days / fit.eta_days) <= 60:
            return 0.0
        increment = math.expm1(fit.beta * math.log1p(days / age_days))
        if increment > 1e-12:
            return 0.0
        return 1.0
    exponent = (end / fit.eta_days) ** fit.beta
    if age_days > 0:
        exponent -= (age_days / fit.eta_days) ** fit.beta
    return math.exp(-exponent) if exponent < 745 else 0.0


def expected_failures(age_days: float, horizon_days: int, fit: WeibullFit) -> float:
    """Expected breakdown count in the horizon for one machine.

    Deterministic renewal simulation at one-day steps, not Monte Carlo: no sampling
    noise, the same history always forecasts the same number. With u[t] the expected
    failures on day t, u[t] = p_first[t] + sum_{s<t} u[s] * p_fresh[t-s], where the
    first failure is age-conditioned and every failure restarts the clock. Day steps
    do not model two failures on one day, matching the day-resolution fit history.
    """
    if horizon_days < 1:
        fail("out_of_range", "horizon_days must be at least 1", field="horizon_days")
    if age_days < 0:
        fail("out_of_range", "age_days cannot be negative", field="age_days")
    fresh = [
        _conditional_survival(0.0, day - 1, fit) - _conditional_survival(0.0, day, fit)
        for day in range(1, horizon_days + 1)
    ]
    first = [
        _conditional_survival(age_days, day - 1, fit) - _conditional_survival(age_days, day, fit)
        for day in range(1, horizon_days + 1)
    ]
    per_day = [0.0] * horizon_days
    for t in range(horizon_days):
        renewed = sum(per_day[s] * fresh[t - s - 1] for s in range(t))
        per_day[t] = first[t] + renewed
    return sum(per_day)


def _render(value: float | Decimal, places: str = "0.01") -> str:
    """Exact Decimal text via shortest repr, quantized half-up once (no float tails)."""
    decimal_value = value if isinstance(value, Decimal) else Decimal(str(value))
    return str(v.quantize(decimal_value, places))


def _render_or_none(value: float | Decimal | None, places: str = "0.01") -> str | None:
    return _render(value, places) if value is not None else None


class _MachineHistory(NamedTuple):
    code: str
    kind: str
    installed: date
    exposure_days: int
    breakdowns: int
    downtime_minutes: int
    last_breakdown: date | None
    age_days: int


def reliability_forecast_board(
    session: Session, *, as_of: date, horizon_days: int = 30
) -> BoardResult:
    """MTBF/MTTR by machine plus a Weibull horizon forecast.

    MTBF is exposure over failures (install to as-of over completed breakdowns,
    crediting a long quiet tail); MTTR is breakdown downtime over breakdowns.
    Availability is against calendar minutes (no shift pattern is recorded), observed
    over exposure and forecast as 1 - expected downtime / horizon minutes; a forecast
    below zero is rendered as computed and verdicted, never clamped. With no
    breakdowns, or a history the MLE refuses, rows still report MTBF/MTTR and age
    with forecast fields null and the refusal named. Breakdowns after the as-of date,
    before install, or undated are excluded and counted, as are same-day intervals.
    """
    horizon = v.require_range(
        v.parse_int(horizon_days, "horizon_days"), "horizon_days", 1, MAX_HORIZON_DAYS
    )
    machine_rows = session.fetchall(
        "SELECT id, code, kind, installed_date FROM machines WHERE status = 'active' ORDER BY code",
        (),
    )
    job_rows = session.fetchall(
        "SELECT machine_id, completed_date, downtime_minutes FROM maintenance_jobs"
        " WHERE kind = 'breakdown' AND status = 'done'"
        " ORDER BY machine_id, completed_date, id",
        (),
    )
    jobs_by_machine: dict[int, list[Payload]] = {}
    for row in job_rows:
        jobs_by_machine.setdefault(row_int(row, "machine_id"), []).append(dict(row))

    excluded = {
        "zero_day_intervals": 0,
        "future_breakdowns": 0,
        "before_install_breakdowns": 0,
        "undated_breakdowns": 0,
        "machines_not_yet_installed": 0,
    }
    histories: list[_MachineHistory] = []
    failure_intervals: list[float] = []
    censored_intervals: list[float] = []
    for machine in machine_rows:
        installed = v.parse_date(str(machine["installed_date"]), "installed_date")
        if installed > as_of:
            excluded["machines_not_yet_installed"] += 1
            continue
        breakdown_dates: list[date] = []
        downtime = 0
        for job in jobs_by_machine.get(row_int(machine, "id"), []):
            completed_text = str(job["completed_date"] or "")
            if not completed_text:
                excluded["undated_breakdowns"] += 1
                continue
            completed = v.parse_date(completed_text, "completed_date")
            if completed > as_of:
                excluded["future_breakdowns"] += 1
                continue
            if completed < installed:
                excluded["before_install_breakdowns"] += 1
                continue
            job_downtime = row_int(job, "downtime_minutes")
            if job_downtime < 0:
                fail(
                    "out_of_range",
                    f"breakdown downtime cannot be negative, got {job_downtime}",
                    field="downtime_minutes",
                )
            breakdown_dates.append(completed)
            downtime += job_downtime
        # Gaps between life starts; running gap censored, zero gaps counted.
        origin = installed
        for completed in breakdown_dates:
            gap = (completed - origin).days
            if gap > 0:
                failure_intervals.append(float(gap))
            else:
                excluded["zero_day_intervals"] += 1
            origin = completed
        age = (as_of - origin).days
        if age > 0:
            censored_intervals.append(float(age))
        else:
            excluded["zero_day_intervals"] += 1
        histories.append(
            _MachineHistory(
                code=str(machine["code"]),
                kind=str(machine["kind"]),
                installed=installed,
                exposure_days=(as_of - installed).days,
                breakdowns=len(breakdown_dates),
                downtime_minutes=downtime,
                last_breakdown=breakdown_dates[-1] if breakdown_dates else None,
                age_days=age,
            )
        )

    total_breakdowns = sum(h.breakdowns for h in histories)
    total_downtime = sum(h.downtime_minutes for h in histories)
    total_exposure = sum(h.exposure_days for h in histories)
    fleet_mttr = Decimal(total_downtime) / total_breakdowns if total_breakdowns else None

    fit: WeibullFit | None = None
    fit_refusal: str | None = None
    if failure_intervals:
        try:
            fit = fit_weibull(failure_intervals, censored_intervals)
        except StitchError as error:
            # Board still answers; only the forecast is refused, by name.
            if error.code not in (
                "degenerate_failure_history",
                "weibull_fit_unbounded",
                "insufficient_failure_history",
            ):
                raise
            fit_refusal = error.code
    elif total_breakdowns:
        fit_refusal = "insufficient_failure_history"

    horizon_minutes = Decimal(horizon * 1440)
    rows: list[tuple[float, str, Payload]] = []
    fleet_expected_failures = 0.0
    fleet_expected_downtime = Decimal(0)
    downtime_exceeds = False
    for history in histories:
        own_mttr = (
            Decimal(history.downtime_minutes) / history.breakdowns if history.breakdowns else None
        )
        if history.breakdowns >= OWN_MTTR_MIN_BREAKDOWNS:
            mttr_used, mttr_source = own_mttr, "machine"
        elif fleet_mttr is not None:
            mttr_used, mttr_source = fleet_mttr, "fleet"
        else:
            mttr_used, mttr_source = None, None
        expected = expected_failures(float(history.age_days), horizon, fit) if fit else None
        expected_downtime = (
            Decimal(str(expected)) * mttr_used
            if expected is not None and mttr_used is not None
            else None
        )
        availability_forecast = (
            Decimal(100) * (1 - expected_downtime / horizon_minutes)
            if expected_downtime is not None
            else None
        )
        if availability_forecast is not None and availability_forecast < 0:
            downtime_exceeds = True
        if expected is not None and expected_downtime is not None:
            fleet_expected_failures += expected
            fleet_expected_downtime += expected_downtime
        exposure_minutes = Decimal(history.exposure_days * 1440)
        mtbf = Decimal(history.exposure_days) / history.breakdowns if history.breakdowns else None
        observed = (
            Decimal(100) * (exposure_minutes - history.downtime_minutes) / exposure_minutes
            if exposure_minutes
            else None
        )
        probability = (
            Decimal(100)
            * Decimal(str(1.0 - _conditional_survival(float(history.age_days), horizon, fit)))
            if fit
            else None
        )
        rows.append(
            (
                -(expected or 0.0),
                history.code,
                {
                    "machine": history.code,
                    "kind": history.kind,
                    "installed_date": history.installed.isoformat(),
                    "exposure_days": history.exposure_days,
                    "breakdowns": history.breakdowns,
                    "downtime_minutes": history.downtime_minutes,
                    "mtbf_days": _render_or_none(mtbf),
                    "mttr_minutes": _render_or_none(own_mttr),
                    "mttr_used_minutes": _render_or_none(mttr_used),
                    "mttr_source": mttr_source,
                    "observed_availability_pct": _render_or_none(observed),
                    "last_breakdown": (
                        history.last_breakdown.isoformat() if history.last_breakdown else None
                    ),
                    "age_since_last_failure_days": history.age_days,
                    "probability_failure_in_horizon_pct": _render_or_none(probability),
                    "expected_failures": _render_or_none(expected, "0.0001"),
                    "expected_downtime_minutes": _render_or_none(expected_downtime),
                    "availability_forecast_pct": _render_or_none(availability_forecast),
                },
            )
        )
    rows.sort(key=lambda item: (item[0], item[1]))

    if not histories:
        verdict = "no_machines"
    elif total_breakdowns == 0:
        verdict = "no_failures_observed"
    elif fit is None:
        verdict = fit_refusal or "insufficient_failure_history"
    elif downtime_exceeds:
        verdict = "downtime_exceeds_horizon"
    elif fit.confidence == "low":
        verdict = "low_confidence_forecast"
    elif fit.pattern == "wear_out":
        verdict = "wear_out_pattern"
    elif fit.pattern == "early_failure":
        verdict = "early_failure_pattern"
    else:
        verdict = "random_failure_pattern"

    fleet_availability = (
        Decimal(100) * (1 - fleet_expected_downtime / (horizon_minutes * len(histories)))
        if fit and histories
        else None
    )
    inherent_availability = None
    if fit and fleet_mttr is not None:
        mean_life_minutes = Decimal(str(fit.mean_life_days)) * 1440
        inherent_availability = Decimal(100) * mean_life_minutes / (mean_life_minutes + fleet_mttr)
    return verdict, {
        "as_of": as_of.isoformat(),
        "horizon_days": horizon,
        "horizon_end": (as_of + timedelta(days=horizon)).isoformat(),
        "estimator": (
            "weibull_two_parameter_mle_right_censored_profile_likelihood" if fit else None
        ),
        "fit": {
            "shape_beta": _render(fit.beta, "0.0001"),
            "scale_eta_days": _render(fit.eta_days),
            "mean_life_days": _render(fit.mean_life_days),
            "b10_life_days": _render(fit.b10_life_days),
            "failures_used": fit.failures,
            "censored_used": fit.censored,
            "confidence": fit.confidence,
            "pattern": fit.pattern,
        }
        if fit
        else None,
        "fit_refusal": fit_refusal,
        "machines": len(histories),
        "breakdowns": total_breakdowns,
        "excluded": excluded,
        "fleet": {
            "mtbf_days": (
                _render(Decimal(total_exposure) / total_breakdowns) if total_breakdowns else None
            ),
            "mttr_minutes": _render_or_none(fleet_mttr),
            "expected_failures": (_render(fleet_expected_failures, "0.0001") if fit else None),
            "expected_downtime_minutes": (_render(fleet_expected_downtime) if fit else None),
            "availability_forecast_pct": _render_or_none(fleet_availability),
            "inherent_availability_pct": _render_or_none(inherent_availability),
        },
        "limits": [
            "failure time is the breakdown completion date at day resolution; "
            "same-day repeats count toward MTBF/MTTR but are excluded from the fit",
            "one pooled Weibull distribution for the fleet; rows differ by "
            "current age and MTTR, not by a per-machine fit",
            "preventive jobs do not reset machine age; availability is "
            "against calendar minutes, not shift minutes",
            "expected failures are a deterministic one-day-step renewal "
            "simulation, not Monte Carlo sampling",
        ],
        "rows": [row for _, _, row in rows],
    }
