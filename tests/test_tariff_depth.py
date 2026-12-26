"""Landed-cost optimisation: hand-computed oracle, sensitivity, refusals."""

from __future__ import annotations

import pytest

from stitchledger.domain_trade import landed_cost_comparison
from stitchledger.errors import StitchError
from tests.conftest import Cli


def route(code: str, mode: str, freight: int, transit: int, **over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "code": code,
        "mode": mode,
        "currency": "USD",
        "goods_cents": 1_000_000,
        "freight_cents": freight,
        "insurance_cents": 10_000,
        "duty_bp": 1200,
        "transit_days": transit,
        "late_probability_bp": 0,
        "late_penalty_cents_per_day": 20_000,
    }
    return {**base, **over}


# Deadline 20d. Sea: CIF 1,090,000, duty 12% = 130,800, expected penalty
# 20% x 10 late days x 20,000 = 40,000 -> landed 1,260,800. Rail: CIF
# 1,160,000 + duty 139,200 = 1,299,200. Air: CIF 1,260,000 + duty 151,200
# = 1,411,200 (on time, so no penalty despite the stated probability).
ROUTES = [
    route("SEA", "sea", 80_000, 30, late_probability_bp=2000),
    route("RAIL", "rail", 150_000, 18),
    route("AIR", "air", 250_000, 5, late_probability_bp=1000),
    route("EUR-SEA", "sea", 70_000, 25, currency="EUR"),
]


def usd(result: dict[str, object]) -> dict[str, object]:
    currencies = result["currencies"]
    assert isinstance(currencies, dict)
    group = currencies["USD"]
    assert isinstance(group, dict)
    return group


def test_oracle_cheapest_fastest_and_break_even() -> None:
    result = landed_cost_comparison(ROUTES, deadline_days=20)
    group = usd(result)
    assert group["cheapest"] == "SEA"
    assert group["fastest"] == "AIR"
    assert group["cheapest_is_fastest"] is False
    assert group["saving_vs_fastest_cents"] == 150_400  # 1,411,200 - 1,260,800
    assert group["extra_days_vs_fastest"] == 25
    rows = group["routes"]
    assert isinstance(rows, list)
    assert [row["code"] for row in rows] == ["SEA", "RAIL", "AIR"]
    assert [row["landed_cents"] for row in rows] == [1_260_800, 1_299_200, 1_411_200]
    assert rows[0]["duty_cents"] == 130_800
    assert rows[0]["expected_penalty_cents"] == 40_000
    assert rows[2]["expected_penalty_cents"] == 0
    # Sensitivity deltas: +100bp duty is 1% of CIF; +10% freight is
    # grossed up by the 12% duty on the higher CIF (8,000 x 1.12).
    assert rows[0]["duty_plus_100bp_delta_cents"] == "10900.00"
    assert rows[0]["freight_plus_10pct_delta_cents"] == "8960.00"
    break_even = group["break_even"]
    assert isinstance(break_even, dict)
    # Gap to rail is 38,400: duty headroom 38,400x10000/1,090,000 bp;
    # freight headroom 38,400/1.12 cents = 42.86% of the 80,000 freight.
    assert break_even["duty_bp_headroom_vs_runner_up"] == "352.29"
    assert break_even["freight_cents_headroom_vs_runner_up"] == "34285.71"
    assert break_even["freight_headroom_pct"] == "42.86"
    # Sea CIF is below air CIF, so a uniform duty rise widens sea's lead:
    # no positive break-even against the fastest route.
    assert break_even["uniform_duty_delta_bp_vs_fastest"] is None
    # EUR is ranked alone; cents are never summed across currencies.
    currencies = result["currencies"]
    assert isinstance(currencies, dict)
    eur = currencies["EUR"]
    assert isinstance(eur, dict)
    assert eur["cheapest"] == eur["fastest"] == "EUR-SEA"
    assert eur["break_even"]["duty_bp_headroom_vs_runner_up"] is None
    assert result["route_count"] == 4


def test_sensitivity_direction_flips_past_break_even() -> None:
    # Uniform +1000bp duty: air's larger CIF pays more, sea's lead grows.
    raised = [dict(r, duty_bp=2200) if r["currency"] == "USD" else r for r in ROUTES]
    group = usd(landed_cost_comparison(raised, deadline_days=20))
    assert group["cheapest"] == "SEA"
    assert group["saving_vs_fastest_cents"] == 167_400
    # Sea-only duty past the 352.29bp headroom hands the lead to rail.
    sea_taxed = [dict(r, duty_bp=1600) if r["code"] == "SEA" else r for r in ROUTES]
    assert usd(landed_cost_comparison(sea_taxed, deadline_days=20))["cheapest"] == "RAIL"
    # Sea freight up 40,000 (> 34,285.71 headroom, duty included) also flips.
    sea_freight = [dict(r, freight_cents=120_000) if r["code"] == "SEA" else r for r in ROUTES]
    assert usd(landed_cost_comparison(sea_freight, deadline_days=20))["cheapest"] == "RAIL"


def test_fractional_cents_round_half_up_per_component() -> None:
    # Duty 33,333 x 333bp = 1,109.9889 -> 1,110; penalty 33.33% x 1 day
    # x 10,001 = 3,333.3333 -> 3,333; landed sums the rounded components.
    only = [
        route(
            "X",
            "sea",
            0,
            21,
            goods_cents=33_333,
            insurance_cents=0,
            duty_bp=333,
            late_probability_bp=3333,
            late_penalty_cents_per_day=10_001,
        )
    ]
    row = usd(landed_cost_comparison(only, deadline_days=20))["routes"][0]
    assert (row["duty_cents"], row["expected_penalty_cents"]) == (1_110, 3_333)
    assert row["landed_cents"] == 37_776


@pytest.mark.parametrize(
    "routes,code",
    [
        ([], "no_routes"),
        ([route("A", "sea", 1, 1), route("A", "air", 2, 2)], "duplicate_route"),
        ([route("A", "sea", 1, 1, currency="usd")], "bad_currency"),
        ([route("A", "sea", -1, 1)], "out_of_range"),
        ([route("A", "sea", 1, 1, late_probability_bp=10_001)], "out_of_range"),
        ([route("A", "sea", 1, 1, duty_bp=20_001)], "out_of_range"),
        ([route("A", "sea", 1, 0)], "out_of_range"),
    ],
)
def test_refusals_are_typed(routes: list[dict[str, object]], code: str) -> None:
    with pytest.raises(StitchError) as caught:
        landed_cost_comparison(routes, deadline_days=20)
    assert caught.value.code == code


def test_landed_cost_board_through_cli(factory: Cli) -> None:
    routes = (
        "SEA:sea:USD:1000000:80000:5000:1000:35:5000:2000;"
        "AIR:air:USD:1000000:260000:5000:1000:7:0:0"
    )
    payload = factory.negative("finance landed-cost", routes=routes, deadline_days=20)
    assert payload["verdict"] == "trade_off"
    assert payload["currencies"]["USD"]["cheapest"] == "SEA"
    assert payload["currencies"]["USD"]["fastest"] == "AIR"
    refused = factory.refused(
        "finance landed-cost", routes="SEA:sea:USD", deadline_days=20, error="bad_route", expect=2
    )
    assert refused["error"] == "bad_route"
