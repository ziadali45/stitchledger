"""Floor-flow insight reports: exact seeded outcomes.

Seeded factory order PO-1 is 1,000 pieces shipping 2026-04-01; the
shared cut plan CP-1 spreads a 6.5 m marker over 80 plies at 82%
efficiency for the whole order.
"""

from __future__ import annotations

from tests.conftest import Cli, assert_reports, cut_plan, inspect_roll_ok, only_row, report, reserve

CUTTING_REPORT_NAMES = [
    "cut-plan-plies-by-status",
    "cut-fabric-metres-by-order",
    "bundle-pieces-by-cut-plan-stage",
    "bundle-size-spread-by-colour",
    "wip-pieces-by-order-stage",
    "cut-plans-without-bundles",
]


def check(factory: Cli, name: str, **expected: object) -> None:
    """Run one floor-flow report and pin its single row's fields."""
    only_row(report(factory, name), **expected)


def test_cutting_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, CUTTING_REPORT_NAMES)


def test_cut_plan_status_and_fabric_metres(factory: Cli) -> None:
    cut_plan(factory)
    check(factory, "cut-plan-plies-by-status", status="planned", cut_plans=1,
        plies=80, planned_qty=1000, avg_marker_m="6.50", avg_efficiency_bp="8200",
    )
    check(factory, "cut-fabric-metres-by-order", po="PO-1", cut_plans=1,
        fabric_metres="520.00", planned_qty=1000,
    )


def test_bundle_stage_and_size_spread(factory: Cli) -> None:
    cut_plan(factory)
    factory.bundle("BND-FF-1", quantity=50)
    factory.bundle("BND-FF-2", quantity=30)
    check(factory, "bundle-pieces-by-cut-plan-stage", cut_plan="CP-1", stage="cut",
        bundles=2, pieces=80, avg_bundle_size="40.00",
    )
    check(factory, "bundle-size-spread-by-colour", colour="navy", bundles=2,
        pieces=80, smallest_bundle=30, largest_bundle=50, avg_bundle_size="40.00",
    )


def test_wip_by_order_stage_after_move(factory: Cli) -> None:
    cut_plan(factory)
    factory.bundle("BND-FF-3", quantity=50)
    factory.ok("bundle move", key="BND-FF-3", to_stage="sewing")
    check(factory, "wip-pieces-by-order-stage", po="PO-1", stage="sewing",
        bundles=1, pieces=50,
    )


def test_cut_plans_without_bundles(factory: Cli) -> None:
    cut_plan(factory)
    inspect_roll_ok(factory)
    reserve(factory, "RSV-FF", "520")
    factory.ok("cut-plan start", key="CP-1")
    check(factory, "cut-plans-without-bundles", po="PO-1", cut_plan="CP-1",
        status="cutting", planned_qty=1000, ship_date="2026-04-01", days_to_ship=12,
    )
    factory.bundle("BND-FF-4", quantity=50)
    assert report(factory, "cut-plans-without-bundles")["rows"] == []
