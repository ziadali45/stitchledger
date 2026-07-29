"""Reliability analytics: downtime Pareto, backlog, replacement, forecast.

The machine board reports MTBF/MTTR per machine. This module judges
the fleet: whether downtime concentrates in a vital few machines
worth replacing or rebuilding first, how old the open maintenance
backlog really is, which machines score as replacement candidates
when age, breakdowns, downtime and repair cost are combined with
declared weights instead of argued from anecdote, and what failure
pattern the breakdown history supports when it is fitted rather
than eyeballed: a pooled Weibull model with right-censoring, from
which expected failures, downtime and availability over a stated
horizon are simulated per machine.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import NamedTuple

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_incentives import validate_period
from stitchledger.errors import StitchError, fail, refuse
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int

PARETO_TARGET_PCT = Decimal(80)


def downtime_pareto_board(session: Session, *, period: str) -> BoardResult:
    """Breakdown downtime by machine with cumulative Pareto share."""
    downtime_period = validate_period(period)
    downtime_pareto_rows = session.fetchall(
        "SELECT m.code AS machine, m.kind, COUNT(j.id) AS breakdowns,"
        " COALESCE(SUM(j.downtime_minutes), 0) AS downtime_minutes,"
        " COALESCE(SUM(j.cost_cents), 0) AS cost_cents"
        + rt.MAINTENANCE_MACHINE_FROM
        + " WHERE j.status = 'done' AND j.kind = 'breakdown'"
        "   AND substr(j.completed_date, 1, 7) = ?"
        " GROUP BY m.id ORDER BY downtime_minutes DESC, m.code",
        (downtime_period,),
    )
    downtime_pareto_total = sum(row_int(row, "downtime_minutes") for row in downtime_pareto_rows)
    downtime_pareto_entries: list[Payload] = []
    cumulative = Decimal(0)
    vital_few: list[str] = []
    for row in downtime_pareto_rows:
        downtime = row_int(row, "downtime_minutes")
        downtime_pareto_share = (
            Decimal(downtime) * 100 / downtime_pareto_total if downtime_pareto_total else Decimal(0)
        )
        cumulative += downtime_pareto_share
        in_vital = cumulative - downtime_pareto_share < PARETO_TARGET_PCT
        if in_vital and downtime_pareto_total:
            vital_few.append(str(row["machine"]))
        downtime_pareto_entries.append(
            {
                "machine": row["machine"],
                "kind": row["kind"],
                "breakdowns": row_int(row, "breakdowns"),
                "downtime_minutes": downtime,
                "downtime_hours": str(v.quantize(Decimal(downtime) / 60)),
                "share_pct": str(v.quantize(downtime_pareto_share)),
                "cumulative_pct": str(v.quantize(cumulative)),
                "cost_cents": row_int(row, "cost_cents"),
                "vital_few": in_vital and bool(downtime_pareto_total),
            }
        )
    top_share = (
        Decimal(str(downtime_pareto_entries[0]["share_pct"]))
        if downtime_pareto_entries
        else Decimal(0)
    )
    if not downtime_pareto_total:
        downtime_pareto_verdict = "no_downtime"
    elif top_share >= 50 or len(vital_few) <= 2:
        downtime_pareto_verdict = "concentrated_downtime"
    else:
        downtime_pareto_verdict = "spread_downtime"
    return downtime_pareto_verdict, {
        "period": downtime_period,
        "machines": len(downtime_pareto_entries),
        "total_downtime_minutes": downtime_pareto_total,
        "total_cost_cents": sum(int(str(row["cost_cents"])) for row in downtime_pareto_entries),
        "vital_few": vital_few,
        "rows": downtime_pareto_entries,
    }


maintenance_backlog_board = board_row(
    "maintenance_backlog_board",
    "SELECT j.code, j.kind, j.scheduled_date, j.status, m.code AS machine"
    + rt.MAINTENANCE_MACHINE_FROM
    + " WHERE j.status IN ('scheduled', 'in_progress')"
    " ORDER BY j.scheduled_date, j.code",
    "code; kind; scheduled_date; status; machine;"
    " age_days=days_since(scheduled_date);"
    " bucket='not_due' if age_days <= 0 else '1_7' if age_days <= 7"
    "   else '8_30' if age_days <= 30 else 'over_30'",
    "'backlog_stale' if n_where('bucket', 'over_30')"
    " else 'overdue_present'"
    "   if sum(1 for entry in entries if entry['age_days'] > 0)"
    " else 'scheduled' if entries else 'clear'",
    "open_jobs=len(entries);"
    " overdue_jobs=int(sum(1 for entry in entries if entry['age_days'] > 0));"
    " buckets=counts_where('bucket', ('not_due', '1_7', '8_30', 'over_30'));"
    " by_kind=counts_by('kind');"
    " oldest_job=entries[0]['code'] if entries else None;"
    " oldest_age_days=entries[0]['age_days'] if entries else None",
    sort_by="(-age_days, code)",
    doc="Open maintenance jobs aged from scheduled date, by kind and bucket.",
)


replacement_candidates = board_row(
    "replacement_candidates",
    "SELECT m.code AS machine, m.kind, m.installed_date,"
    " SUM(CASE WHEN j.kind = 'breakdown' AND j.status = 'done'"
    "     THEN 1 ELSE 0 END) AS breakdowns,"
    " COALESCE(SUM(CASE WHEN j.status = 'done'"
    "     THEN j.downtime_minutes ELSE 0 END), 0) AS downtime_minutes,"
    " COALESCE(SUM(CASE WHEN j.status = 'done'"
    "     THEN j.cost_cents ELSE 0 END), 0) AS cost_cents"
    " FROM machines m LEFT JOIN maintenance_jobs j ON j.machine_id = m.id"
    " WHERE m.status = 'active' GROUP BY m.id ORDER BY m.code",
    "machine; kind; installed_date;"
    " _age_years=max(days_since(installed_date), 0) / dec('365.25');"
    " age_years=str(q(_age_years)); breakdowns;"
    " _downtime_hours=downtime_minutes / 60;"
    " downtime_hours=str(q(_downtime_hours));"
    " repair_cost_cents=cost_cents;"
    " _age_points=q(_age_years * 2);"
    " _breakdown_points=dec(breakdowns * 5);"
    " _downtime_points=q(_downtime_hours);"
    " _cost_points=q(cost_cents / 10000);"
    " components=str_map((('age_points', _age_points),"
    "   ('breakdown_points', _breakdown_points),"
    "   ('downtime_points', _downtime_points),"
    "   ('cost_points', _cost_points)));"
    " _score=_age_points + _breakdown_points"
    "   + _downtime_points + _cost_points;"
    " score=str(q(_score));"
    " state='replace_soon' if _score >= 50"
    "   else 'watch' if _score >= 30 else 'keep'",
    "'replacement_due' if n_state('replace_soon')"
    " else 'watch_present' if n_state('watch')"
    " else 'fleet_healthy' if entries else 'no_machines'",
    "machines=len(entries); replace_soon=names_where('state', 'replace_soon', 'machine')",
    sort_by="(-dec(score), machine)",
    doc="""Machines scored for replacement: age, breakdowns, downtime, cost.

    Declared weights: two points per year of age, five per completed
    breakdown, one per downtime hour, one per 100 dollars of repair
    cost. Fifty points is replace-soon, thirty is watch. Components
    are stated per machine so the score can be argued with.
    """,
)


# ---------------------------------------------------------------------------
# Weibull failure analysis and horizon forecast
#
# Failure times are the gaps between completed breakdowns, with the
# install date as the origin of the first gap: a new machine starts
# its first life at install, and each completed breakdown starts the
# next. The still-running gap from the last breakdown (or install)
# to the as-of date is a right-censored observation -- the machine
# is known to have survived at least that long, which is real
# evidence about the tail and must not be dropped or treated as a
# failure. Dates are day-resolution completion dates, so gaps are
# whole days and a same-day repeat breakdown has a zero gap: it
# still counts toward breakdowns, MTBF and downtime, but a zero
# cannot enter a log-likelihood, so it is excluded from the fit and
# counted in the payload rather than silently nudged to one day.
#
# One distribution is pooled across the fleet. Per-machine samples
# in a garment factory are far too small to fit separately, so the
# pooled shape/scale describe the fleet's failure pattern while the
# per-machine rows differ by current age, MTBF and MTTR. Pooling
# assumes machines share a failure mechanism; a fleet mixing very
# different kinds should read the fit as an average, not a property
# of any one machine. Preventive jobs do not reset age: the ledger
# does not record whether a preventive visit renewed the machine,
# so assuming renewal would invent evidence.
# ---------------------------------------------------------------------------

# Declared confidence bands by number of failures actually fitted.
# A Weibull shape from a handful of failures is dominated by the
# largest gap, so below eight failures the forecast is labelled
# low-confidence (and answered negatively) instead of being dressed
# up as a finding; the bands are stated here, not tuned per fleet.
LOW_CONFIDENCE_FAILURES = 8
MODERATE_CONFIDENCE_FAILURES = 20
# Shape bands: beta 1 is the exponential (constant hazard, failures
# unrelated to age). The band around it is declared so a beta of
# 1.05 is not reported as wear-out; above it hazard rises with age,
# below it failures concentrate early in each life.
EARLY_FAILURE_BETA = 0.8
WEAR_OUT_BETA = 1.25
# A machine's own MTTR is used for its downtime forecast only once
# it has this many breakdowns; below that the fleet MTTR is the
# less noisy estimate, and the row states which source was used.
OWN_MTTR_MIN_BREAKDOWNS = 3
MAX_HORIZON_DAYS = 365


class WeibullFit(NamedTuple):
    """Two-parameter Weibull fit: shape beta, scale eta in days.

    Survival is S(t) = exp(-(t/eta)^beta); eta is the characteristic
    life at which about 63% of lives have ended, not the mean.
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

    Estimator: exact two-parameter MLE. For a given shape beta the
    scale has the closed form eta = (sum of t^beta over failures
    and censored lives / number of failures)^(1/beta) -- censored
    lives contribute their exposure to the numerator but no failure
    to the denominator, which is precisely how surviving machines
    pull the scale up. Substituting that profile scale leaves a
    one-dimensional score equation in beta,

        r/beta + sum_failures ln t
            - r * (sum_all t^beta ln t) / (sum_all t^beta) = 0,

    which is strictly decreasing in beta, so bisection on a declared
    bracket finds the unique root when one exists. Weights are
    computed relative to the largest time so t^beta cannot overflow
    at the top of the bracket.

    Refusals are typed, never clamped: no failures at all, a
    non-positive or non-finite time, a degenerate history (every
    failure gap equal and no censored life longer, where the MLE
    shape runs to infinity -- the data say "deterministic lifetime",
    which a finite beta would misrepresent), or a root outside the
    declared beta bracket.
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
    # Bisection: the score's monotonicity makes this exact to float
    # precision in well under the iteration count; no step-size or
    # convergence tuning is hidden in a gradient method.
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

    exp(-(((age+days)/eta)^beta - (age/eta)^beta)). The exponent
    difference is checked in log space first so a machine far past
    its characteristic life returns a clean zero instead of an
    overflow in (t/eta)^beta.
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

    Deterministic renewal simulation at one-day steps, not Monte
    Carlo: there is no sampling noise to seed or average away, the
    same history always forecasts the same number. Let u[t] be the
    expected failures on day t. The first failure follows the
    age-conditioned distribution; every failure restarts the clock,
    so later failures convolve u with the fresh-life day
    probabilities -- the discrete renewal equation

        u[t] = p_first[t] + sum_{s<t} u[s] * p_fresh[t-s].

    Day steps mean two failures on one calendar day are not
    modelled, matching the day-resolution history the fit came
    from; for horizons up to a year the O(horizon^2) convolution is
    trivial and exact at that resolution.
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
    """Exact Decimal text: floats enter via their shortest repr and
    are quantized half-up once, so payloads never carry binary-float
    tails and equal inputs render identically."""
    decimal_value = value if isinstance(value, Decimal) else Decimal(str(value))
    return str(v.quantize(decimal_value, places))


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

    MTBF here is exposure over failures -- calendar days from
    install to the as-of date divided by completed breakdowns -- so
    a machine with one breakdown and a long quiet tail is credited
    with that tail, unlike a mean of completed gaps alone. MTTR is
    recorded breakdown downtime over breakdowns. Availability is
    against calendar minutes (the ledger records no shift pattern),
    observed over exposure and forecast over the horizon as
    1 - expected downtime / horizon minutes; a forecast below zero
    is rendered as computed and verdicted, never clamped, because
    it means expected repair time exceeds the horizon itself.

    The forecast needs a fit: with no breakdowns, or a degenerate
    history the MLE refuses, rows still report MTBF/MTTR and age
    with forecast fields null and the refusal named -- inventing a
    rate from no failures would be worse than saying so. Breakdowns
    completed after the as-of date, before install, or without a
    completion date are excluded and counted, as are same-day
    intervals excluded from the fit; nothing is dropped silently.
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
        # Gaps between successive life starts; the running gap to
        # as_of is censored. Zero gaps are counted, not fitted.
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
            # The board still answers with MTBF/MTTR rows; only the
            # forecast is refused, and the refusal code is named.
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
                    "mtbf_days": (
                        _render(Decimal(history.exposure_days) / history.breakdowns)
                        if history.breakdowns
                        else None
                    ),
                    "mttr_minutes": _render(own_mttr) if own_mttr is not None else None,
                    "mttr_used_minutes": _render(mttr_used) if mttr_used is not None else None,
                    "mttr_source": mttr_source,
                    "observed_availability_pct": (
                        _render(
                            Decimal(100)
                            * (exposure_minutes - history.downtime_minutes)
                            / exposure_minutes
                        )
                        if exposure_minutes
                        else None
                    ),
                    "last_breakdown": (
                        history.last_breakdown.isoformat() if history.last_breakdown else None
                    ),
                    "age_since_last_failure_days": history.age_days,
                    "probability_failure_in_horizon_pct": (
                        _render(
                            Decimal(100)
                            * Decimal(
                                str(
                                    1.0
                                    - _conditional_survival(float(history.age_days), horizon, fit)
                                )
                            )
                        )
                        if fit
                        else None
                    ),
                    "expected_failures": (
                        _render(expected, "0.0001") if expected is not None else None
                    ),
                    "expected_downtime_minutes": (
                        _render(expected_downtime) if expected_downtime is not None else None
                    ),
                    "availability_forecast_pct": (
                        _render(availability_forecast)
                        if availability_forecast is not None
                        else None
                    ),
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
            "mttr_minutes": _render(fleet_mttr) if fleet_mttr is not None else None,
            "expected_failures": (_render(fleet_expected_failures, "0.0001") if fit else None),
            "expected_downtime_minutes": (_render(fleet_expected_downtime) if fit else None),
            "availability_forecast_pct": (
                _render(fleet_availability) if fleet_availability is not None else None
            ),
            "inherent_availability_pct": (
                _render(inherent_availability) if inherent_availability is not None else None
            ),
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
