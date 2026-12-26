"""Machine health mode: exact-Decimal score oracle and forecast."""

from __future__ import annotations

from fractions import Fraction

from tests.conftest import (
    Cli,
    assert_fields,
    column,
    half_up_fraction,
    index_by,
    machine,
    machine_board,
    machine_job,
)

AS_OF = "2026-03-31"


def oracle(
    *,
    recent: int,
    prior: int,
    recent_downtime: int,
    days_until_due: int,
    open_overdue: int,
    open_due: int,
    horizon: int = 30,
    interval: int = 90,
) -> tuple[dict[str, str], str]:
    """Independent exact-rational recomputation of the declared weights."""
    if days_until_due > horizon:
        preventive = Fraction(0)
    elif days_until_due >= 0:
        preventive = Fraction(5 * (horizon - days_until_due), horizon)
    else:
        preventive = min(Fraction(20), 5 + Fraction(-days_until_due * 15, interval))
    penalties = {
        "failure": min(Fraction(30), Fraction(6 * recent)),
        "downtime": min(Fraction(20), Fraction(recent_downtime, 30)),
        "preventive": preventive,
        "trend": min(Fraction(15), Fraction(5 * max(0, recent - prior))),
        "backlog": min(Fraction(15), Fraction(5 * open_overdue + open_due)),
    }
    score = Fraction(100) - sum(penalties.values(), Fraction(0))
    rendered = {name: half_up_fraction(value) for name, value in penalties.items()}
    return rendered, half_up_fraction(score)


def seed_fleet(factory: Cli) -> None:
    machine(factory, "M-BAD", installed="2025-01-01")
    machine(factory, "M-OK", installed="2025-01-01")
    machine(factory, "M-MID", installed="2026-01-15")
    machine(factory, "M-OLD", installed="2024-01-01")
    factory.ok("machine transition", key="M-OLD", to="retired")
    machine(factory, "M-FUTURE", installed="2026-05-01")
    # M-BAD: one prior breakdown, four recent, preventive long overdue.
    machine_job(factory, "B-PREV", "M-BAD", "preventive", "2025-09-01", completed="2025-09-01")
    machine_job(
        factory, "B-0", "M-BAD", "breakdown", "2025-12-01", completed="2025-12-01", downtime=60
    )
    for index, (day, downtime) in enumerate(
        (("2026-01-10", 120), ("2026-02-09", 180), ("2026-03-01", 90), ("2026-03-20", 210))
    ):
        machine_job(
            factory,
            f"B-{index + 1}",
            "M-BAD",
            "breakdown",
            day,
            completed=day,
            downtime=downtime,
            cost="20.00",
        )
    machine_job(factory, "B-OPEN-1", "M-BAD", "inspection", "2026-03-01")
    machine_job(factory, "B-OPEN-2", "M-BAD", "preventive", "2026-03-15")
    # Completed after as_of: excluded, never scored.
    machine_job(
        factory,
        "B-FUTURE",
        "M-BAD",
        "breakdown",
        "2026-04-10",
        completed="2026-04-10",
        downtime=999,
    )
    # Retired machine's breakdown stays out of fleet MTTR.
    machine_job(
        factory, "OLD-1", "M-OLD", "breakdown", "2026-03-01", completed="2026-03-01", downtime=999
    )
    # M-OK: fresh preventive, no breakdowns.
    machine_job(factory, "OK-PREV", "M-OK", "preventive", "2026-03-01", completed="2026-03-01")
    # M-MID: young machine, one recent breakdown, preventive due soon,
    # one job due today, and a completion before install (excluded).
    machine_job(
        factory,
        "MID-EARLY",
        "M-MID",
        "breakdown",
        "2026-01-01",
        completed="2026-01-01",
        downtime=500,
    )
    machine_job(
        factory, "MID-1", "M-MID", "breakdown", "2026-03-10", completed="2026-03-10", downtime=45
    )
    machine_job(factory, "MID-OPEN", "M-MID", "inspection", AS_OF)
    machine_job(factory, "MID-LATER", "M-MID", "preventive", "2026-04-15")


def test_health_score_matches_oracle_and_forecast(factory: Cli) -> None:
    seed_fleet(factory)
    result = machine_board(factory, AS_OF, outcome="negative", mode="health")
    assert_fields(
        result,
        verdict="critical_present",
        mode="health",
        machines=3,
        bands={"healthy": 1, "watch": 1, "at_risk": 0, "critical": 1},
        critical=["M-BAD"],
        watch=["M-MID"],
    )
    assert result["excluded"] == {
        "machines_not_active": 1,
        "machines_not_yet_installed": 1,
        "future_completed_jobs": 1,
        "before_install_jobs": 1,
        "undated_completed_jobs": 0,
    }
    assert column(result["rows"], "machine") == ["M-BAD", "M-MID", "M-OK"]

    rows = index_by(result["rows"], "machine")
    expected = {
        "M-BAD": oracle(
            recent=4, prior=1, recent_downtime=600, days_until_due=-121, open_overdue=2, open_due=0
        ),
        "M-MID": oracle(
            recent=1, prior=0, recent_downtime=45, days_until_due=15, open_overdue=0, open_due=1
        ),
        "M-OK": oracle(
            recent=0, prior=0, recent_downtime=0, days_until_due=60, open_overdue=0, open_due=0
        ),
    }
    for code, (penalties, score) in expected.items():
        assert rows[code]["penalties"] == penalties, code
        assert rows[code]["health_score"] == score, code
    assert rows["M-BAD"]["health_score"] == "11.00"
    assert rows["M-MID"]["health_score"] == "84.00"
    assert rows["M-OK"]["health_score"] == "100.00"
    assert result["mean_health_score"] == half_up_fraction(Fraction(11 + 84 + 100, 3))

    bad = rows["M-BAD"]
    assert_fields(
        bad,
        band="critical",
        recommended_action="immediate_service",
        recommended_service_date=AS_OF,
        next_preventive_due="2025-11-30",
        recent_repair_cost_cents_90d=8000,
    )
    # Rate oracle: 5 breakdowns in 180 days over a 30-day horizon.
    assert bad["breakdown_rate_per_day"] == half_up_fraction(Fraction(5, 180), "0.0001")
    assert bad["expected_breakdowns_horizon"] == half_up_fraction(Fraction(5, 180) * 30, "0.0001")
    assert bad["mttr_minutes"] == half_up_fraction(Fraction(660, 5))
    assert bad["expected_downtime_minutes_horizon"] == half_up_fraction(Fraction(5, 6) * 132)
    assert bad["days_to_expected_failure"] == half_up_fraction(Fraction(180, 5))
    assert bad["predicted_next_breakdown_date"] == "2026-05-06"
    assert_fields(bad, forecast_confidence="higher")
    assert "preventive_overdue" in bad["reasons"]
    assert "breakdown_trend_rising" in bad["reasons"]

    mid = rows["M-MID"]
    assert_fields(mid, band="watch", exposure_days=75, forecast_confidence="low")
    assert mid["expected_breakdowns_horizon"] == half_up_fraction(Fraction(1, 75) * 30, "0.0001")
    assert mid["expected_downtime_minutes_horizon"] == half_up_fraction(Fraction(2, 5) * 45)
    assert_fields(mid, recommended_action="plan_preventive", recommended_service_date="2026-04-15")
    assert "low_exposure" in mid["reasons"]

    ok = rows["M-OK"]
    assert_fields(
        ok,
        band="healthy",
        recommended_action="monitor",
        recommended_service_date=None,
        expected_breakdowns_horizon="0.0000",
        mttr_source="fleet",
        expected_downtime_minutes_horizon="0.00",
    )

    assert result["fleet_expected_breakdowns_horizon"] == half_up_fraction(
        Fraction(5, 6) + Fraction(2, 5), "0.0001"
    )
    assert result["fleet_expected_downtime_minutes_horizon"] == half_up_fraction(Fraction(110 + 18))


def test_window_boundaries_and_custom_interval(factory: Cli) -> None:
    machine(factory, "M-1", installed="2025-01-01")
    # Exactly 180 days before as_of: lifetime only. Exactly 90 days
    # before: prior window. On as_of: recent window.
    for code, day in (("J-180", "2025-10-02"), ("J-90", "2025-12-31"), ("J-0", AS_OF)):
        machine_job(factory, code, "M-1", "breakdown", day, completed=day, downtime=30)
    machine_job(factory, "J-PREV", "M-1", "preventive", "2026-03-01", completed="2026-03-01")
    result = machine_board(factory, AS_OF, mode="health")
    row = result["rows"][0]
    assert row["breakdowns"] == 3
    assert row["recent_breakdowns_90d"] == 1
    assert row["prior_breakdowns_90d"] == 1
    penalties, score = oracle(
        recent=1, prior=1, recent_downtime=30, days_until_due=60, open_overdue=0, open_due=0
    )
    assert row["penalties"] == penalties and row["health_score"] == score
    assert result["verdict"] == "healthy"

    # A 10-day preventive interval makes the same machine overdue:
    # due 2026-03-11, twenty days overdue, preventive penalty capped.
    tight = machine_board(
        factory, AS_OF, outcome="negative", mode="health", preventive_interval_days=10
    )
    tight_row = tight["rows"][0]
    penalties, score = oracle(
        recent=1,
        prior=1,
        recent_downtime=30,
        days_until_due=-20,
        open_overdue=0,
        open_due=0,
        interval=10,
    )
    assert tight_row["penalties"] == penalties
    assert tight_row["health_score"] == score == "73.00"
    assert tight["verdict"] == "watch_present"
    assert tight_row["recommended_action"] == "schedule_service"


def test_board_mode_unchanged_and_inputs_refused(factory: Cli) -> None:
    seed_fleet(factory)
    board = machine_board(factory, AS_OF, outcome="negative")
    assert board["verdict"] == "maintenance_due"
    assert "mode" not in board and "health_score" not in board["rows"][0]
    explicit = machine_board(factory, AS_OF, outcome="negative", mode="board")
    assert explicit == board
    machine_board(
        factory, AS_OF, outcome="refused", horizon_days=60, expect=2, error="health_requires_mode"
    )
    machine_board(
        factory,
        AS_OF,
        outcome="refused",
        preventive_interval_days=30,
        expect=2,
        error="health_requires_mode",
    )
    machine_board(factory, AS_OF, outcome="refused", mode="guess", expect=2, error="bad_choice")
    machine_board(
        factory,
        AS_OF,
        outcome="refused",
        mode="health",
        horizon_days=0,
        expect=2,
        error="out_of_range",
    )
    machine_board(
        factory,
        AS_OF,
        outcome="refused",
        mode="health",
        horizon_days=366,
        expect=2,
        error="out_of_range",
    )
    machine_board(
        factory,
        AS_OF,
        outcome="refused",
        mode="health",
        preventive_interval_days=0,
        expect=2,
        error="out_of_range",
    )


def test_no_machines_health_board(factory: Cli) -> None:
    result = machine_board(factory, AS_OF, mode="health")
    assert_fields(
        result,
        verdict="no_machines",
        rows=[],
        machines=0,
        mean_health_score=None,
        fleet_expected_breakdowns_horizon=None,
    )
