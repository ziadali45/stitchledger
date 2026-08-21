"""Monthly capacity forecast: book vs capacity, bottleneck, simulation."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from tests.conftest import Cli, produce, second_order

# Seeded arithmetic: PO-1 remaining work is 1000 * 12.5 = 12500
# minutes shipping 2026-04-01; line L-1 pools 25 * 480 * 0.8 = 9600
# minutes a day at default efficiency.


def _q(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _oracle(
    as_of: date,
    horizon: int,
    booked: dict[str, Decimal],
    forecast: Decimal,
    daily: Decimal = Decimal(9600),
) -> list[dict[str, object]]:
    """Independent month table: calendar weekdays, exact Decimals."""
    rows: list[dict[str, object]] = []
    cum_required = cum_capacity = Decimal(0)
    for offset in range(horizon):
        index = as_of.year * 12 + (as_of.month - 1) + offset
        year, month = index // 12, index % 12 + 1
        last = date(year, month, calendar.monthrange(year, month)[1])
        day = max(date(year, month, 1), as_of)
        days = 0
        while day <= last:
            days += day.weekday() < 5
            day += timedelta(days=1)
        key = f"{year:04d}-{month:02d}"
        required = booked.get(key, Decimal(0)) + forecast
        capacity = daily * days
        cum_required += required
        cum_capacity += capacity
        rows.append(
            {
                "month": key,
                "business_days": days,
                "booked_minutes": _q(booked.get(key, Decimal(0))),
                "required_minutes": _q(required),
                "capacity_minutes": _q(capacity),
                "slack_minutes": _q(capacity - required),
                "load_pct": _q(required * 100 / capacity) if capacity else None,
                "cumulative_required_minutes": _q(cum_required),
                "cumulative_capacity_minutes": _q(cum_capacity),
                "cumulative_slack_minutes": _q(cum_capacity - cum_required),
            }
        )
    return rows


def _assert_oracle(payload: dict, expected: list[dict[str, object]]) -> None:
    assert len(payload["rows"]) == len(expected)
    for row, want in zip(payload["rows"], expected, strict=True):
        for key, value in want.items():
            assert row[key] == value, (key, row, want)


def test_forecast_by_month_and_bottleneck(factory: Cli) -> None:
    second_order(factory, quantity=500, ship_date="2026-05-15")
    payload = factory.ok("schedule capacity-forecast", as_of="2026-03-30", horizon_months=3)
    _assert_oracle(
        payload,
        _oracle(
            date(2026, 3, 30), 3, {"2026-04": Decimal(12500), "2026-05": Decimal(6250)}, Decimal(0)
        ),
    )
    assert payload["verdict"] == "feasible_forecast"
    assert payload["simulated"] is False
    assert payload["daily_capacity_minutes"] == "9600.00"
    assert payload["bottleneck_month"] == "2026-04"
    assert payload["baseline_bottleneck_month"] == "2026-04"
    assert payload["first_infeasible_month"] is None
    assert payload["total_booked_minutes"] == "18750.00"
    assert payload["total_forecast_minutes"] == "0.00"
    march, april, may = payload["rows"]
    assert march["orders"] == [] and march["state"] == "feasible"
    assert april["orders"] == ["PO-1"] and april["booked_pieces"] == 1000
    assert may["orders"] == ["PO-2"] and may["booked_pieces"] == 500


def test_forecast_simulation_exact_and_shifts_bottleneck(factory: Cli) -> None:
    baseline = factory.ok("schedule capacity-forecast", as_of="2026-03-30", horizon_months=3)
    payload = factory.ok(
        "schedule capacity-forecast", as_of="2026-03-30", horizon_months=3, forecast="10000.50"
    )
    _assert_oracle(
        payload, _oracle(date(2026, 3, 30), 3, {"2026-04": Decimal(12500)}, Decimal("10000.50"))
    )
    assert payload["simulated"] is True
    assert payload["forecast_minutes_per_month"] == "10000.50"
    assert payload["total_forecast_minutes"] == "30001.50"
    # Partial March (2 business days) absorbs the same forecast
    # minutes as a full month, so the bottleneck moves there exactly.
    assert payload["baseline_bottleneck_month"] == "2026-04"
    assert payload["bottleneck_month"] == "2026-03"
    for before, after in zip(baseline["rows"], payload["rows"], strict=True):
        delta = Decimal(after["required_minutes"]) - Decimal(before["required_minutes"])
        assert delta == Decimal("10000.50")
        assert after["booked_minutes"] == before["booked_minutes"]
        assert after["capacity_minutes"] == before["capacity_minutes"]
    # Simulation writes nothing: the baseline repeats identically.
    assert (
        factory.ok("schedule capacity-forecast", as_of="2026-03-30", horizon_months=3) == baseline
    )


def test_forecast_infeasible_prices_shortfall(factory: Cli) -> None:
    # March window: 2 days * 9600 = 19200 against 25000 forecast
    # minutes; shortfall 5800 over 2 days is 2900 extra a day.
    payload = factory.negative(
        "schedule capacity-forecast", as_of="2026-03-30", horizon_months=1, forecast="25000"
    )
    assert payload["verdict"] == "infeasible_present"
    assert payload["bottleneck_month"] == "2026-03"
    assert payload["baseline_bottleneck_month"] is None
    assert payload["first_infeasible_month"] == "2026-03"
    assert payload["max_shortfall_minutes"] == "5800.00"
    assert payload["extra_daily_minutes"] == "2900.00"
    (row,) = payload["rows"]
    assert row["load_pct"] == "130.21"
    assert row["state"] == "infeasible"
    assert row["cumulative_state"] == "infeasible"


def test_forecast_overdue_beyond_and_finished(factory: Cli) -> None:
    second_order(factory, code="PO-9", quantity=100, ship_date="2026-09-01")
    payload = factory.ok("schedule capacity-forecast", as_of="2026-04-15", horizon_months=2)
    assert payload["overdue_orders"] == ["PO-1"]
    assert payload["beyond_horizon_orders"] == ["PO-9"]
    april, _may = payload["rows"]
    assert april["orders"] == ["PO-1"]
    assert april["booked_minutes"] == "12500.00"
    assert payload["bottleneck_month"] == "2026-04"
    produce(factory, 1000, entry_date="2026-04-15")
    done = factory.ok("schedule capacity-forecast", as_of="2026-04-15", horizon_months=2)
    assert done["finished_orders"] == ["PO-1"]
    assert done["verdict"] == "clear"
    assert done["bottleneck_month"] is None
    assert done["total_booked_minutes"] == "0.00"


def test_forecast_refusals(factory: Cli) -> None:
    factory.refused(
        "schedule capacity-forecast",
        as_of="2026-03-30",
        horizon_months=0,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "schedule capacity-forecast",
        as_of="2026-03-30",
        forecast="-1",
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "schedule capacity-forecast", as_of="2026-03-30", efficiency_bp=0, error="zero_efficiency"
    )
