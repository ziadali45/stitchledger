"""Weibull failure analysis, MTBF/MTTR and horizon forecast outcomes.

The oracle tests generate failure times from known Weibull
parameters by inverse-CDF quantiles, so recovery tolerances state
estimator accuracy on a deterministic sample, not sampling luck.
CLI tests seed real breakdown history and pin exact rendered
values; the arithmetic behind them (exposure/failures MTBF,
downtime/failures MTTR, calendar availability) is recomputed in
comments so a pinned string is never its own justification.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from stitchledger.domain_reliability_forecast import WeibullFit, expected_failures, fit_weibull
from tests.conftest import Cli, machine, refused_call


def quantile_sample(beta: float, eta: float, n: int) -> list[float]:
    """Deterministic Weibull(beta, eta) sample at plotting positions."""
    return [eta * (-math.log(1 - (i - 0.5) / n)) ** (1 / beta) for i in range(1, n + 1)]


def test_weibull_oracle_recovers_known_parameters() -> None:
    # True beta 1.8 (wear-out), eta 120 days, 200 lives. Tolerances
    # are far wider than the observed recovery (beta within 0.01,
    # eta within 0.1) yet far narrower than confusing this with an
    # exponential (beta 1) or a 90-day scale.
    fit = fit_weibull(quantile_sample(1.8, 120.0, 200))
    assert fit.beta == pytest.approx(1.8, abs=0.05)
    assert fit.eta_days == pytest.approx(120.0, abs=2.0)
    assert fit.pattern == "wear_out"
    assert fit.confidence == "higher"
    # Same lives censored at 150 days: the 45 longest become
    # right-censored exposure. Dropping them would shrink eta
    # badly; the censored likelihood must still recover both.
    lives = quantile_sample(1.8, 120.0, 200)
    censored_fit = fit_weibull(
        [t for t in lives if t <= 150.0], [150.0 for t in lives if t > 150.0]
    )
    assert censored_fit.censored == 45
    assert censored_fit.beta == pytest.approx(1.8, abs=0.05)
    assert censored_fit.eta_days == pytest.approx(120.0, abs=2.0)
    # Early-failure shape below 1 recovers too, not just wear-out.
    early = fit_weibull(quantile_sample(0.7, 60.0, 200))
    assert early.beta == pytest.approx(0.7, abs=0.05)
    assert early.eta_days == pytest.approx(60.0, abs=2.0)
    assert early.pattern == "early_failure"


def test_weibull_fit_typed_refusals() -> None:
    assert refused_call(fit_weibull, [], [30.0, 40.0]).code == ("insufficient_failure_history")
    # Identical gaps with no longer censored life: shape unbounded.
    degenerate = refused_call(fit_weibull, [30.0, 30.0, 30.0], [10.0])
    assert degenerate.code == "degenerate_failure_history"
    assert degenerate.exit_code == 1
    # A zero gap cannot enter the likelihood and refuses loudly
    # here; the board excludes and counts such intervals instead.
    assert refused_call(fit_weibull, [20.0, 0.0]).code == "out_of_range"
    # One failure with a longer censored life does fit, honestly
    # labelled low-confidence rather than refused.
    single = fit_weibull([20.0], [90.0])
    assert single.confidence == "low"
    assert single.failures == 1 and single.censored == 1


def test_expected_failures_renewal_oracles() -> None:
    # Exponential (beta 1) is memoryless: age must not change the
    # expected count, and 90 days at eta 30 is just under the
    # continuous-time 3.0 because day steps forbid same-day repeats.
    exponential = WeibullFit(beta=1.0, eta_days=30.0, failures=100, censored=0)
    fresh = expected_failures(0.0, 90, exponential)
    assert 2.90 < fresh < 3.0
    assert expected_failures(50.0, 90, exponential) == pytest.approx(fresh, abs=1e-9)
    # Near-deterministic life (beta 20, eta 30): a machine aged 29
    # days fails within 10 days with near certainty, a fresh one
    # essentially never does -- the age conditioning is real.
    deterministic = WeibullFit(beta=20.0, eta_days=30.0, failures=100, censored=0)
    assert expected_failures(29.0, 10, deterministic) > 0.99
    assert expected_failures(0.0, 10, deterministic) < 0.01
    # Wear-out: an aged machine expects materially more failures
    # over the same horizon than a fresh one.
    wear_out = WeibullFit(beta=2.5, eta_days=60.0, failures=100, censored=0)
    assert expected_failures(60.0, 90, wear_out) > expected_failures(0.0, 90, wear_out) + 0.5


def breakdown(factory: Cli, code: str, machine_code: str, completed: date, downtime: int) -> None:
    factory.maintenance_job(
        code, machine_id=machine_code, kind="breakdown", scheduled_date=completed.isoformat()
    )
    factory.ok(
        "maintenance-job complete",
        key=code,
        completed_date=completed.isoformat(),
        downtime_minutes=downtime,
        cost="100.00",
    )


def seed_gaps(
    factory: Cli, machine_code: str, installed: date, gaps: list[int], downtime: int
) -> date:
    """Breakdowns at the stated day gaps from install; returns last date."""
    day = installed
    for index, gap in enumerate(gaps):
        day += timedelta(days=gap)
        breakdown(factory, f"JOB-{machine_code}-{index}", machine_code, day, downtime)
    return day


def test_reliability_forecast_cli_exact_outcomes(factory: Cli) -> None:
    machine(factory, "M-A", installed="2025-01-01")
    machine(factory, "M-B", installed="2025-01-01")
    machine(factory, "M-C", installed="2025-06-01")
    # M-A gaps sum to 245 days (last breakdown 2025-09-03), M-C gaps
    # 25+40 from 2025-06-01; M-B never breaks down. As of
    # 2025-09-28 exposures are 270/270/119 days, ages 25/270/54.
    seed_gaps(factory, "M-A", date(2025, 1, 1), [30, 45, 20, 60, 38, 52], 120)
    seed_gaps(factory, "M-C", date(2025, 6, 1), [25, 40], 60)
    payload = factory.ok("machine reliability-forecast", as_of="2025-09-28", horizon_days=90)
    assert payload["verdict"] == "random_failure_pattern"
    assert payload["horizon_end"] == "2025-12-27"
    assert payload["estimator"] == ("weibull_two_parameter_mle_right_censored_profile_likelihood")
    # Eight fitted failures (moderate confidence), three censored
    # running gaps; beta near 1 says age barely matters here.
    assert payload["fit"] == {
        "shape_beta": "1.0593",
        "scale_eta_days": "82.86",
        "mean_life_days": "81.00",
        "b10_life_days": "9.90",
        "failures_used": 8,
        "censored_used": 3,
        "confidence": "moderate",
        "pattern": "random",
    }
    assert payload["fit_refusal"] is None
    assert payload["excluded"] == {
        "zero_day_intervals": 0,
        "future_breakdowns": 0,
        "before_install_breakdowns": 0,
        "undated_breakdowns": 0,
        "machines_not_yet_installed": 0,
    }
    # Fleet MTBF = 659 exposure days / 8 breakdowns; MTTR = 840/8.
    assert payload["fleet"]["mtbf_days"] == "82.38"
    assert payload["fleet"]["mttr_minutes"] == "105.00"
    assert payload["fleet"]["expected_failures"] == "3.3431"
    assert payload["fleet"]["expected_downtime_minutes"] == "367.33"
    assert payload["fleet"]["availability_forecast_pct"] == "99.91"
    # Rows sort by expected failures: oldest age first under beta>1.
    rows = {row["machine"]: row for row in payload["rows"]}
    assert [row["machine"] for row in payload["rows"]] == ["M-B", "M-C", "M-A"]
    # M-A: MTBF 270/6, own MTTR 720/6 (six breakdowns, own source).
    assert rows["M-A"]["mtbf_days"] == "45.00"
    assert rows["M-A"]["mttr_minutes"] == "120.00"
    assert rows["M-A"]["mttr_source"] == "machine"
    assert rows["M-A"]["age_since_last_failure_days"] == 25
    assert rows["M-A"]["expected_failures"] == "1.0871"
    assert rows["M-A"]["expected_downtime_minutes"] == "130.46"
    assert rows["M-A"]["probability_failure_in_horizon_pct"] == "67.83"
    assert rows["M-A"]["availability_forecast_pct"] == "99.90"
    # M-B: no breakdowns, so no MTBF/MTTR of its own; the forecast
    # still applies the pooled fit at its 270-day censored age and
    # the fleet MTTR, both stated in the row.
    assert rows["M-B"]["mtbf_days"] is None
    assert rows["M-B"]["mttr_minutes"] is None
    assert rows["M-B"]["mttr_source"] == "fleet"
    assert rows["M-B"]["mttr_used_minutes"] == "105.00"
    assert rows["M-B"]["expected_failures"] == "1.1522"
    # M-C: MTBF 119/2; two breakdowns is below the own-MTTR floor.
    assert rows["M-C"]["mtbf_days"] == "59.50"
    assert rows["M-C"]["mttr_minutes"] == "60.00"
    assert rows["M-C"]["mttr_source"] == "fleet"
    assert rows["M-C"]["expected_failures"] == "1.1038"


def test_reliability_forecast_low_confidence_and_zero_day(factory: Cli) -> None:
    machine(factory, "M-1", installed="2025-01-01")
    # Gaps 20, 0 (same-day repeat), 35; as of 15 days after the last.
    last = seed_gaps(factory, "M-1", date(2025, 1, 1), [20, 0, 35], 90)
    payload = factory.negative(
        "machine reliability-forecast",
        as_of=(last + timedelta(days=15)).isoformat(),
        horizon_days=30,
    )
    # Two fitted failures is a stated low-confidence forecast, and
    # the same-day repeat is excluded from the fit but counted --
    # it still counts toward breakdowns, MTBF (70 exposure/3) and
    # MTTR (270/3).
    assert payload["verdict"] == "low_confidence_forecast"
    assert payload["fit"]["confidence"] == "low"
    assert payload["fit"]["failures_used"] == 2
    assert payload["excluded"]["zero_day_intervals"] == 1
    (row,) = payload["rows"]
    assert row["breakdowns"] == 3
    assert row["mtbf_days"] == "23.33"
    assert row["mttr_minutes"] == "90.00"
    assert row["expected_failures"] is not None


def test_reliability_forecast_no_failures(factory: Cli) -> None:
    machine(factory, "M-QUIET", installed="2025-01-01")
    payload = factory.ok("machine reliability-forecast", as_of="2025-03-01", horizon_days=30)
    # No failures observed: no rate is invented, forecast is null.
    assert payload["verdict"] == "no_failures_observed"
    assert payload["fit"] is None
    assert payload["fleet"]["expected_failures"] is None
    (row,) = payload["rows"]
    assert row["mtbf_days"] is None
    assert row["expected_failures"] is None
    assert row["age_since_last_failure_days"] == 59


def test_reliability_forecast_degenerate_history(factory: Cli) -> None:
    machine(factory, "M-CLOCK", installed="2025-01-01")
    last = seed_gaps(factory, "M-CLOCK", date(2025, 1, 1), [30, 30, 30], 60)
    payload = factory.negative(
        "machine reliability-forecast",
        as_of=(last + timedelta(days=10)).isoformat(),
        horizon_days=30,
    )
    # Perfectly regular 30-day gaps: the MLE shape is unbounded, so
    # the forecast is refused by name while MTBF/MTTR still answer
    # (exposure 100 days / 3 breakdowns; MTTR 180/3).
    assert payload["verdict"] == "degenerate_failure_history"
    assert payload["fit"] is None
    assert payload["fit_refusal"] == "degenerate_failure_history"
    rows = {row["machine"]: row for row in payload["rows"]}
    assert rows["M-CLOCK"]["mtbf_days"] == "33.33"
    assert rows["M-CLOCK"]["mttr_minutes"] == "60.00"
    assert rows["M-CLOCK"]["expected_failures"] is None


def test_reliability_forecast_horizon_refusals(factory: Cli) -> None:
    for horizon in (0, 366):
        payload = factory.unusable(
            "machine reliability-forecast", as_of="2025-03-01", horizon_days=horizon
        )
        assert isinstance(payload, dict)
        assert payload["error"] == "out_of_range"
