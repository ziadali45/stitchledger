"""Supply reports over seeded fabric, trim and reservation data."""

from __future__ import annotations

from tests.conftest import Cli, rows, trim_stock

from stitchledger.insights_supply import SUPPLY_REPORTS


def test_supply_report_catalogue_is_fifteen_distinct() -> None:
    names = [report.name for report in SUPPLY_REPORTS]
    assert len(names) == 15
    assert len(set(names)) == 15
    assert all(name.startswith("supply-") for name in names)


def test_roll_cover_and_unreserved_inspected(factory: Cli, roll_inspected: Cli) -> None:
    factory.reservation(metres="1236")
    cover = rows(factory, "supply-roll-cover-by-fabric", as_of="2026-04-10")
    assert cover == [
        {
            "fabric_code": "FAB-1",
            "rolls": 1,
            "length_m": "1500.0",
            "inspected_m": "1500.0",
            "inspected_pct": "100.00",
        }
    ]
    unreserved = rows(factory, "supply-unreserved-inspected", as_of="2026-04-10")
    assert unreserved[0]["inspected_m"] == "1500.0"
    assert unreserved[0]["reserved_m"] == "1236.0"
    gap = rows(factory, "supply-order-fabric-gap", as_of="2026-04-10")
    # BOM fabric consumption 1.20m x 1000 pieces against 1236m reserved.
    assert gap == [{"po": "PO-1", "need_m": "1200.0", "reserved_m": "1236.0"}]


def test_shade_supplier_and_width_reports(factory: Cli, roll_inspected: Cli) -> None:
    factory.reservation(metres="500")
    shade = rows(factory, "supply-shade-lot-depth", as_of="2026-04-10")
    assert shade[0]["shade_lot"] == "S1"
    assert shade[0]["rolls"] == 1
    assert shade[0]["reserved_orders"] == 1
    width = rows(factory, "supply-roll-width-spread", as_of="2026-04-10")
    assert width[0]["fabric_code"] == "FAB-1"
    assert width[0]["spread_cm"] == "0.0"
    density = rows(factory, "supply-roll-points-density", as_of="2026-04-10")
    assert density[0]["code"] == "R-1"
    assert density[0]["points_per_100m"] == "2.00"


def test_trim_risk_and_demand_cover(factory: Cli) -> None:
    trim_stock(factory, 500)
    factory.ok("trim-stock transition", key="TRM-1", to="low")
    risk = rows(factory, "supply-trim-reorder-risk", as_of="2026-04-10")
    assert risk[0]["item_code"] == "LBL-1"
    assert risk[0]["quantity"] == 500
    assert risk[0]["status"] == "low"
    cover = rows(factory, "supply-trim-demand-cover", as_of="2026-04-10")
    # BOM trim consumption 1 piece x 1000 pieces against 500 in stock.
    assert cover == [{"item_code": "LBL-1", "demand_units": "1000.0", "stock_units": 500}]


def test_reservation_ageing_and_release_rate(factory: Cli, roll_inspected: Cli) -> None:
    factory.reservation(metres="100")
    ageing = rows(factory, "supply-reservation-ageing", as_of="2028-06-01")
    assert ageing == [{"age_bucket": "31d+", "reservations": 1, "held_m": "100.0"}]
    release = rows(factory, "supply-reservation-release-rate", as_of="2026-04-10")
    assert release[0]["reservations"] == 1
    assert release[0]["released"] == 0
    assert release[0]["released_pct"] == "0.00"


def test_supply_reports_empty_factory(cli: Cli) -> None:
    for report in SUPPLY_REPORTS:
        result = cli.ok("report run", name=report.name, as_of="2026-04-10")
        assert result["rows"] == [], report.name
        assert result["total"] == 0, report.name
