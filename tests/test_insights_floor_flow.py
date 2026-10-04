"""Floor-flow insight reports: exact seeded outcomes.

Seeded factory order PO-1 is 1,000 pieces shipping 2026-04-01; the
shared cut plan CP-1 spreads a 6.5 m marker over 80 plies at 82%
efficiency for the whole order.
"""

from __future__ import annotations

from tests.conftest import (
    Cli,
    assert_reports,
    check,
    cut_plan,
    inspect_roll_ok,
    operator,
    produce,
    report,
    reserve,
)

CUTTING_REPORT_NAMES = [
    "cut-plan-plies-by-status",
    "cut-fabric-metres-by-order",
    "bundle-pieces-by-cut-plan-stage",
    "bundle-size-spread-by-colour",
    "wip-pieces-by-order-stage",
    "cut-plans-without-bundles",
]


def test_cutting_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, CUTTING_REPORT_NAMES)


def test_cut_plan_status_and_fabric_metres(factory: Cli) -> None:
    cut_plan(factory, marker_length_m="6.5", plies=80)
    check(
        factory,
        "cut-plan-plies-by-status",
        status="planned",
        cut_plans=1,
        plies=80,
        planned_qty=1000,
        avg_marker_m="6.50",
        avg_efficiency_bp="8200",
    )
    check(
        factory,
        "cut-fabric-metres-by-order",
        po="PO-1",
        cut_plans=1,
        fabric_metres="520.00",
        planned_qty=1000,
    )


def test_bundle_stage_and_size_spread(factory: Cli) -> None:
    cut_plan(factory, efficiency_bp=8200, planned_qty=1000)
    factory.bundle("BND-FF-1", quantity=50)
    factory.bundle("BND-FF-2", quantity=30)
    check(
        factory,
        "bundle-pieces-by-cut-plan-stage",
        cut_plan="CP-1",
        stage="cut",
        bundles=2,
        pieces=80,
        avg_bundle_size="40.00",
    )
    check(
        factory,
        "bundle-size-spread-by-colour",
        colour="navy",
        bundles=2,
        pieces=80,
        smallest_bundle=30,
        largest_bundle=50,
        avg_bundle_size="40.00",
    )


def test_wip_by_order_stage_after_move(factory: Cli) -> None:
    cut_plan(factory, plies=80, planned_qty=1000)
    factory.bundle("BND-FF-3", quantity=50)
    factory.ok("bundle move", key="BND-FF-3", to_stage="sewing")
    check(factory, "wip-pieces-by-order-stage", po="PO-1", stage="sewing", bundles=1, pieces=50)


def test_cut_plans_without_bundles(factory: Cli) -> None:
    cut_plan(factory, marker_length_m="6.5", efficiency_bp=8200)
    inspect_roll_ok(factory)
    reserve(factory, "RSV-FF", "520")
    factory.ok("cut-plan start", key="CP-1")
    check(
        factory,
        "cut-plans-without-bundles",
        po="PO-1",
        cut_plan="CP-1",
        status="cutting",
        planned_qty=1000,
        ship_date="2026-04-01",
        days_to_ship=12,
    )
    factory.bundle("BND-FF-4", quantity=50)
    assert report(factory, "cut-plans-without-bundles")["rows"] == []


SEWING_REPORT_NAMES = [
    "line-roster-cover",
    "operator-efficiency-spread-by-line",
    "production-pieces-per-operator-hour",
    "production-defect-bp-by-order-line",
    "line-output-last-7-days",
    "operation-grade-mix-by-machine",
]


def test_sewing_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, SEWING_REPORT_NAMES)


def test_line_roster_cover_and_efficiency_spread(factory: Cli) -> None:
    operator(factory, "L-1", "OP-FF-1", "A", 9000)
    operator(factory, "L-1", "OP-FF-2", "B", 8000)
    operator(factory, "L-1", "OP-FF-3", "C", 7000)
    check(
        factory,
        "line-roster-cover",
        line="L-1",
        status="active",
        declared_operators=25,
        active_roster=3,
        roster_gap=22,
        avg_efficiency_bp="8000",
    )
    check(
        factory,
        "operator-efficiency-spread-by-line",
        line="L-1",
        operators=3,
        lowest_efficiency_bp=7000,
        highest_efficiency_bp=9000,
        avg_efficiency_bp="8000",
    )


def test_production_productivity_and_defect_bp(factory: Cli) -> None:
    produce(factory, 500, entry_date="2026-03-18", defects=10)
    produce(factory, 250, entry_date="2026-03-19", defects=5)
    check(
        factory,
        "production-pieces-per-operator-hour",
        line="L-1",
        entries=2,
        produced=750,
        operator_hours=50,
        pieces_per_operator_hour="15.00",
    )
    check(
        factory,
        "production-defect-bp-by-order-line",
        po="PO-1",
        line="L-1",
        produced=750,
        defects=15,
        defect_bp="200",
    )


def test_line_output_last_seven_days(factory: Cli) -> None:
    produce(factory, 999, entry_date="2026-03-10", defects=9)
    produce(factory, 500, entry_date="2026-03-18", hour=10, defects=10)
    produce(factory, 250, entry_date="2026-03-19", hour=11, defects=5)
    check(
        factory,
        "line-output-last-7-days",
        line="L-1",
        produced=750,
        defects=15,
        recording_days=2,
        latest_entry="2026-03-19",
    )


def test_operation_grade_mix_by_machine(factory: Cli) -> None:
    factory.create(
        "operation",
        seq=3,
        name="Attach label",
        machine="single_needle",
        smv_minutes="1.5",
        grade="A",
    )
    rows = report(factory, "operation-grade-mix-by-machine")["rows"]
    by_machine = {row["machine"]: row for row in rows}
    assert by_machine["single_needle"]["grade"] == "A"
    assert by_machine["single_needle"]["total_smv_minutes"] == "1.50"
    assert by_machine["overlock"]["avg_smv_minutes"] == "2.50"
    assert by_machine["flatlock"]["operations"] == 1


FINISHING_REPORT_NAMES = [
    "finishing-open-age-by-process",
    "finishing-good-pieces-by-order-process",
    "carton-pieces-per-kg-by-status",
    "cartons-held-by-order-colour",
    "packing-pieces-remaining-by-order",
    "cartons-labelled-unshipped-by-order",
]


def test_finishing_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, FINISHING_REPORT_NAMES)


def test_finishing_open_age_and_good_pieces(factory: Cli) -> None:
    factory.finishing_entry(
        "FIN-FF-1", process="press", quantity=100, defects=2, entry_date="2026-03-10"
    )
    factory.finishing_entry(
        "FIN-FF-2", process="press", quantity=50, defects=1, entry_date="2026-03-15"
    )
    check(
        factory,
        "finishing-open-age-by-process",
        process="press",
        entries=2,
        quantity=150,
        defects=3,
        oldest_entry="2026-03-10",
        oldest_age_days=10,
    )
    check(
        factory,
        "finishing-good-pieces-by-order-process",
        po="PO-1",
        process="press",
        quantity=150,
        defects=3,
        good_pieces=147,
        defect_bp="200",
    )


def test_carton_density_and_packing_remaining(factory: Cli) -> None:
    factory.carton("CTN-FF-1", quantity=500, gross_weight_kg="25")
    check(
        factory,
        "carton-pieces-per-kg-by-status",
        status="packed",
        cartons=1,
        pieces=500,
        gross_kg="25.00",
        pieces_per_kg="20.00",
    )
    check(
        factory,
        "packing-pieces-remaining-by-order",
        po="PO-1",
        ordered_pieces=1000,
        packed_pieces=500,
        remaining_pieces=500,
        cartons=1,
    )


def test_cartons_held_by_order_colour(factory: Cli) -> None:
    factory.carton("CTN-FF-2", quantity=120, gross_weight_kg="6.5")
    factory.ok("carton transition", key="CTN-FF-2", to="held")
    check(
        factory,
        "cartons-held-by-order-colour",
        po="PO-1",
        colour="navy",
        cartons=1,
        pieces=120,
        gross_kg="6.50",
    )
    check(
        factory,
        "packing-pieces-remaining-by-order",
        po="PO-1",
        packed_pieces=0,
        remaining_pieces=1000,
        cartons=0,
    )


def test_cartons_labelled_unshipped(factory: Cli) -> None:
    factory.carton("CTN-FF-3", quantity=240, gross_weight_kg="12")
    factory.ok("carton transition", key="CTN-FF-3", to="labelled")
    check(
        factory,
        "cartons-labelled-unshipped-by-order",
        po="PO-1",
        cartons=1,
        pieces=240,
        gross_kg="12.00",
        ship_date="2026-04-01",
        days_to_ship=12,
    )


FLOW_REPORT_NAMES = [
    "bundles-complete-awaiting-ship-by-order",
    "lines-not-active-roster",
    "production-zero-output-entries-by-line",
    "finishing-status-by-process-month",
    "machine-count-by-line-kind",
    "labels-applied-share-by-order",
]


def test_flow_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, FLOW_REPORT_NAMES)


def test_bundles_complete_awaiting_ship(factory: Cli) -> None:
    cut_plan(factory, planned_qty=1000, marker_length_m="6.5")
    factory.bundle("BND-FF-9", quantity=50)
    for stage in ("sewing", "finishing", "packing"):
        factory.ok("bundle move", key="BND-FF-9", to_stage=stage)
    factory.ok("bundle transition", key="BND-FF-9", to="complete")
    row = report(factory, "bundles-complete-awaiting-ship-by-order")["rows"][0]
    assert row["po"] == "PO-1"
    assert row["bundles"] == 1
    assert row["pieces"] == 50


def test_lines_not_active_roster(factory: Cli) -> None:
    factory.sewing_line("L-FF", name="Line FF", operators=10)
    operator(factory, "L-FF", "OP-FF-9", "B", 8000)
    factory.ok("sewing-line transition", key="L-FF", to="idle")
    check(
        factory,
        "lines-not-active-roster",
        line="L-FF",
        status="idle",
        declared_operators=10,
        active_roster=1,
    )


def test_production_zero_output_entries(factory: Cli) -> None:
    produce(factory, 0, entry_date="2026-03-18")
    produce(factory, 0, entry_date="2026-03-19", hour=10)
    produce(factory, 100, entry_date="2026-03-19", hour=11)
    check(
        factory,
        "production-zero-output-entries-by-line",
        line="L-1",
        entries=2,
        operator_hours=50,
        first_entry="2026-03-18",
        latest_entry="2026-03-19",
    )


def test_finishing_status_by_process_month(factory: Cli) -> None:
    factory.finishing_entry(
        "FIN-FF-9", process="iron", quantity=80, defects=1, entry_date="2026-04-02"
    )
    check(
        factory,
        "finishing-status-by-process-month",
        process="iron",
        status="open",
        entry_month="2026-04",
        entries=1,
        quantity=80,
        defects=1,
    )


def test_machine_count_and_labels_applied(factory: Cli) -> None:
    factory.machine("M-FF", kind="overlock", line_id="L-1")
    check(
        factory,
        "machine-count-by-line-kind",
        line="L-1",
        kind="overlock",
        machines=1,
        active_machines=1,
        oldest_installed="2026-01-01",
    )
    factory.label_batch("LB-FF", label_count=500)
    factory.ok("label-batch print", key="LB-FF")
    factory.ok("label-batch transition", key="LB-FF", to="applied")
    check(
        factory,
        "labels-applied-share-by-order",
        po="PO-1",
        applied_labels=500,
        total_labels=500,
        ordered_pieces=1000,
        applied_bp="5000",
    )
