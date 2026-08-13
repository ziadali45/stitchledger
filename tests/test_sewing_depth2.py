"""Sewing depth: WIP bottleneck / queueing analysis on line-balance.

Hand-derived oracles. Seeded bulletin is Join shoulders 2.5 + Hem 10
SMV; 25 operators split 5/20, pitch 0.5, each station capacity
120/hour at full efficiency, raw process time 12.5 minutes and
critical WIP 120 * 12.5 / 60 = 25 pieces.
"""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli

from stitchledger.domain_balancing import wip_queueing_payload
from stitchledger.domain_balancing_optimise import BalancingOperation


def test_queueing_oracle_unstable_release() -> None:
    # SMV 6/3, one operator each: capacities 10/20 per hour, raw
    # process 9 minutes, critical WIP 10 * 9 / 60 = 1.5. WIP 3 with
    # release 12/hour: forecast caps at the bottleneck 10, Little
    # flow 3 * 60 / 10 = 18 minutes (9 queueing), excess 1.5 pieces
    # wait 9 minutes before the bottleneck, backlog grows 2/hour.
    operations = [
        BalancingOperation(seq=1, name="Collar set", grade="B", smv=Decimal(6)),
        BalancingOperation(seq=2, name="Hem", grade="B", smv=Decimal(3)),
    ]
    queueing = wip_queueing_payload(
        operations,
        [1, 1],
        efficiency=Decimal(1),
        wip_pieces=3,
        release_rate_per_hour=12,
        horizon_minutes=120,
    )
    assert queueing["regime"] == "unstable_release_exceeds_bottleneck"
    assert queueing["bottleneck_operation"] == "Collar set"
    assert queueing["bottleneck_capacity_per_hour"] == "10.00"
    assert queueing["raw_process_minutes"] == "9.00"
    assert queueing["critical_wip_pieces"] == "1.50"
    assert queueing["excess_wip_over_critical_pieces"] == "1.50"
    assert queueing["bottleneck_wait_minutes"] == "9.00"
    assert queueing["forecast_throughput_per_hour"] == "10.00"
    assert queueing["forecast_pieces_in_horizon"] == "20.00"
    assert queueing["limiting_factors"] == ["bottleneck"]
    assert queueing["little_flow_time_minutes"] == "18.00"
    assert queueing["flow_time_minutes"] == "18.00"
    assert queueing["queueing_delay_minutes"] == "9.00"
    assert queueing["implied_wip_pieces"] == "3.00"
    assert queueing["backlog_growth_per_hour"] == "2.00"
    assert queueing["backlog_after_horizon_pieces"] == "4.00"
    assert [row["capacity_per_hour"] for row in queueing["rows"]] == ["10.00", "20.00"]
    assert [row["demand_utilisation_pct"] for row in queueing["rows"]] == ["120.00", "60.00"]
    assert [row["forecast_utilisation_pct"] for row in queueing["rows"]] == ["100.00", "50.00"]
    assert [row["is_bottleneck"] for row in queueing["rows"]] == [True, False]


def test_queueing_oracle_wip_starved() -> None:
    # Same stations, WIP 1 below critical 1.5, no release rate:
    # best-case throughput 1 * 60 / 9 = 6.67/hour, flow time is the
    # raw 9 minutes with no queueing delay, demand stated saturated.
    operations = [
        BalancingOperation(seq=1, name="Collar set", grade="B", smv=Decimal(6)),
        BalancingOperation(seq=2, name="Hem", grade="B", smv=Decimal(3)),
    ]
    queueing = wip_queueing_payload(
        operations, [1, 1], efficiency=Decimal(1), wip_pieces=1, horizon_minutes=60
    )
    assert queueing["regime"] == "wip_starved"
    assert queueing["demand_basis"] == "saturated_feed"
    assert queueing["wip_shortfall_to_critical_pieces"] == "0.50"
    assert queueing["wip_limited_throughput_per_hour"] == "6.67"
    assert queueing["forecast_throughput_per_hour"] == "6.67"
    assert queueing["limiting_factors"] == ["wip"]
    assert queueing["flow_time_minutes"] == "9.00"
    assert queueing["queueing_delay_minutes"] == "0.00"
    assert queueing["backlog_growth_per_hour"] is None
    assert [row["forecast_utilisation_pct"] for row in queueing["rows"]] == ["66.67", "33.33"]


def test_line_balance_queueing_excess_wip(factory: Cli) -> None:
    plain = factory.ok("style line-balance", key="ST-100", operators=25)
    assert "queueing" not in plain
    payload = factory.ok(
        "style line-balance", key="ST-100", operators=25, wip_pieces=50, release_rate_per_hour=150
    )
    queueing = payload["queueing"]
    # Both stations run 120/hour; the tie names the earliest, as the
    # baseline pitch does. WIP 50 is twice critical: flow 25 minutes,
    # half of it queueing; release 150 grows the backlog 30/hour.
    assert queueing["regime"] == "unstable_release_exceeds_bottleneck"
    assert queueing["bottleneck_operation"] == "Join shoulders"
    assert queueing["critical_wip_pieces"] == "25.00"
    assert queueing["excess_wip_over_critical_pieces"] == "25.00"
    assert queueing["bottleneck_wait_minutes"] == "12.50"
    assert queueing["forecast_throughput_per_hour"] == "120.00"
    assert queueing["forecast_pieces_in_horizon"] == "960.00"
    assert queueing["horizon_minutes"] == 480
    assert queueing["flow_time_minutes"] == "25.00"
    assert queueing["queueing_delay_minutes"] == "12.50"
    assert queueing["implied_wip_pieces"] == "50.00"
    assert queueing["backlog_after_horizon_pieces"] == "240.00"
    assert [row["demand_utilisation_pct"] for row in queueing["rows"]] == ["125.00", "125.00"]
    # Read-only: the plain balance afterwards is byte-identical.
    assert factory.ok("style line-balance", key="ST-100", operators=25) == plain


def test_line_balance_queueing_starved_and_release_limited(factory: Cli) -> None:
    # WIP 10 under critical 25: throughput 10 * 60 / 12.5 = 48/hour.
    queueing = factory.ok("style line-balance", key="ST-100", operators=25, wip_pieces=10)[
        "queueing"
    ]
    assert queueing["regime"] == "wip_starved"
    assert queueing["wip_shortfall_to_critical_pieces"] == "15.00"
    assert queueing["forecast_throughput_per_hour"] == "48.00"
    assert queueing["forecast_pieces_in_horizon"] == "384.00"
    assert queueing["limiting_factors"] == ["wip"]
    assert queueing["flow_time_minutes"] == "12.50"
    # Releasing only 30/hour caps the forecast there instead; Little
    # flow is 10 * 60 / 30 = 20 minutes and nothing backlogs.
    queueing = factory.ok(
        "style line-balance",
        key="ST-100",
        operators=25,
        wip_pieces=10,
        release_rate_per_hour=30,
        queue_horizon_minutes=120,
    )["queueing"]
    assert queueing["forecast_throughput_per_hour"] == "30.00"
    assert queueing["forecast_pieces_in_horizon"] == "60.00"
    assert queueing["limiting_factors"] == ["release"]
    assert queueing["flow_time_minutes"] == "20.00"
    assert queueing["queueing_delay_minutes"] == "7.50"
    assert queueing["backlog_growth_per_hour"] == "0.00"
    assert [row["demand_utilisation_pct"] for row in queueing["rows"]] == ["25.00", "25.00"]


def test_line_balance_queueing_unequal_stations_at_efficiency(factory: Cli) -> None:
    factory.create(
        "operation", seq=3, name="Buttonhole", machine="buttonhole", smv_minutes="1.0", grade="A"
    )
    # Allocation 2/7/1 at 80% efficiency: capacities 38.4/33.6/48,
    # bottleneck Hem, raw process 13.5 / 0.8 = 16.875 minutes,
    # critical WIP 33.6 * 16.875 / 60 = 9.45. WIP 19 queues 9.55
    # excess pieces; flow 19 * 60 / 33.6 = 33.93 minutes.
    queueing = factory.ok(
        "style line-balance", key="ST-100", operators=10, efficiency_bp=8000, wip_pieces=19
    )["queueing"]
    assert queueing["regime"] == "wip_excess"
    assert queueing["bottleneck_operation"] == "Hem"
    assert queueing["bottleneck_capacity_per_hour"] == "33.60"
    assert queueing["raw_process_minutes"] == "16.88"
    assert queueing["critical_wip_pieces"] == "9.45"
    assert queueing["excess_wip_over_critical_pieces"] == "9.55"
    assert queueing["bottleneck_wait_minutes"] == "17.05"
    assert queueing["forecast_throughput_per_hour"] == "33.60"
    assert queueing["flow_time_minutes"] == "33.93"
    assert queueing["queueing_delay_minutes"] == "17.05"
    assert queueing["implied_wip_pieces"] == "19.00"
    assert [row["capacity_per_hour"] for row in queueing["rows"]] == ["38.40", "33.60", "48.00"]
    assert [row["forecast_utilisation_pct"] for row in queueing["rows"]] == [
        "87.50",
        "100.00",
        "70.00",
    ]


def test_line_balance_queueing_zero_wip(factory: Cli) -> None:
    queueing = factory.ok("style line-balance", key="ST-100", operators=25, wip_pieces=0)[
        "queueing"
    ]
    assert queueing["regime"] == "wip_starved"
    assert queueing["forecast_throughput_per_hour"] == "0.00"
    assert queueing["little_flow_time_minutes"] is None
    assert queueing["flow_time_minutes"] == "12.50"
    assert queueing["implied_wip_pieces"] == "0.00"


def test_line_balance_queueing_refusals(factory: Cli) -> None:
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        release_rate_per_hour=150,
        expect=2,
        error="wip_required",
    )
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        queue_horizon_minutes=120,
        expect=2,
        error="wip_required",
    )
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        wip_pieces=-1,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        wip_pieces=10,
        release_rate_per_hour=0,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        wip_pieces=10,
        queue_horizon_minutes=0,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        efficiency_bp=0,
        wip_pieces=10,
        error="zero_efficiency",
    )
    # One operator leaves Join shoulders unmanned: no forecast fiction.
    factory.refused(
        "style line-balance", key="ST-100", operators=1, wip_pieces=10, error="unmanned_operation"
    )
