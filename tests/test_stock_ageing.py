"""Stock ageing outcomes: value at risk, trim cover, remnant lots."""

from __future__ import annotations

from tests.conftest import Cli, trim_stock


def test_fabric_ageing_buckets_and_value(factory: Cli) -> None:
    ageing = factory.ok("fabric ageing", as_of="2026-02-01")
    bucket = ageing["buckets"][0]
    assert bucket["bucket"] == "0_30_days"
    assert bucket["rolls"] == 1
    assert bucket["metres"] == "1500.00"
    assert bucket["value_cents"] == 300000
    assert ageing["verdict"] == "current"
    code, ageing, _ = factory.run("fabric", "ageing", "--as-of", "2026-08-01")
    assert code == 1
    assert ageing["verdict"] == "aged"
    assert ageing["aged_share_pct"] == "100.00"
    assert ageing["oldest"][0]["code"] == "R-1"
    assert ageing["oldest"][0]["age_days"] == 203


def test_fabric_ageing_mixed_buckets(factory: Cli) -> None:
    factory.ok(
        "fabric-roll create",
        code="R-2",
        fabric_code="FAB-1",
        colour="navy",
        shade_lot="S2",
        width_cm=180,
        gsm=180,
        length_m="500",
        received_date="2026-07-01",
    )
    code, ageing, _ = factory.run("fabric", "ageing", "--as-of", "2026-08-01")
    assert code == 1
    by_bucket = {row["bucket"]: row for row in ageing["buckets"]}
    assert by_bucket["0_30_days"]["rolls"] == 0
    assert by_bucket["31_90_days"]["rolls"] == 1
    assert by_bucket["over_180_days"]["value_cents"] == 300000
    assert ageing["total_value_cents"] == 400000
    assert ageing["aged_share_pct"] == "75.00"


def test_trim_cover_short_then_covered(factory: Cli) -> None:
    code, cover, _ = factory.run("trim", "cover")
    assert code == 1
    assert cover["short_items"] == ["LBL-1"]
    item = cover["items"][0]
    assert item["demand"] == "1000.00"
    assert item["shortfall"] == "1000.00"
    trim_stock(factory, 1200)
    cover = factory.ok("trim cover")
    item = cover["items"][0]
    assert item["stock"] == 1200
    assert item["surplus"] == "200.00"
    assert item["surplus_value_cents"] == 2000
    assert cover["verdict"] == "covered"


def test_remnant_plan_usable_lots(factory: Cli) -> None:
    factory.ok(
        "remnant create", code="REM-1", roll_id="R-1", metres="12.5", colour="navy", shade_lot="S1"
    )
    factory.ok(
        "remnant create", code="REM-2", roll_id="R-1", metres="2", colour="navy", shade_lot="S1"
    )
    plan = factory.ok("remnant plan", min_metres="5")
    assert plan["usable_metres"] == "12.50"
    assert plan["below_minimum_metres"] == "2.00"
    assert plan["below_minimum_pct"] == "13.79"
    group = plan["groups"][0]
    assert group["remnants"] == 2
    assert group["largest_metres"] == "12.5"
    code, plan, _ = factory.run("remnant", "plan", "--min-metres", "20")
    assert code == 1
    assert plan["verdict"] == "none_usable"
