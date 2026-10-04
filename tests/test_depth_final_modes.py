"""Depth final modes: recurrence, rebalance and release-plan outcomes.

Each mode rides an existing leaf: the default answer is the board
unchanged, mode-only parameters stated there refuse, and the mode
itself writes nothing, so the audit total cannot move across it.
"""

from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import Cli, assert_fields, column, index_by, make_bundle


def _audit_total(factory: Cli) -> int:
    return int(factory.ok("audit list", limit=50)["total"])


def test_recurrence_systemic_defect_priced_exactly(factory: Cli) -> None:
    make_bundle(factory, "BND-1", 60)
    for seam_code, seam_opened in (
        ("RW-1", "2026-02-18"),
        ("RW-2", "2026-03-04"),
        ("RW-3", "2026-03-18"),
    ):
        factory.rework_order(
            seam_code,
            bundle_id="BND-1",
            defect_code="open-seam",
            quantity=30,
            opened_date=seam_opened,
        )
    factory.bundle("BND-2", quantity=40)
    factory.rework_order(
        "RW-4", bundle_id="BND-2", defect_code="skip-stitch", quantity=6, opened_date="2026-03-19"
    )
    audit_before_recurrence = _audit_total(factory)
    payload = factory.negative(
        "quality rework-repeat",
        as_of="2026-03-20",
        mode="recurrence",
        lookback_days=60,
        horizon_days=30,
        repair_cents_per_piece=11,
        daily_capacity_pieces=30,
        watch_expected_pieces=40,
    )
    # Hand oracle: open-seam opened 90 pieces in 60 days, so the
    # 30-day horizon expects exactly 45 pieces and 1.50 orders;
    # skip-stitch expects 6 * 30 / 60 = 3 pieces. Clearance covers
    # 96 open plus 48 expected pieces at 30 a day: ceil(4.8) = 5.
    assert_fields(
        payload,
        verdict="recurrence_systemic",
        mode="recurrence",
        window_start="2026-01-19",
        defect_codes=2,
        orders_in_window=4,
        pieces_in_window=96,
        open_pieces=96,
        expected_orders="2.00",
        expected_pieces="48.00",
        expected_repair_cost_cents=528,
        clearance_days=5,
        systemic_defects=["open-seam"],
        watch_defects=[],
    )
    recurrence_by_defect = index_by(payload["rows"], "defect_code")
    assert_fields(
        recurrence_by_defect["open-seam"],
        orders_in_window=3,
        bundles_in_window=1,
        repeat_orders=2,
        repeat_share_pct="66.67",
        pieces_per_order="30.00",
        median_gap_days="14.00",
        min_gap_days=14,
        max_gap_days=14,
        days_since_last=2,
        due_again=False,
        expected_pieces="45.00",
        expected_repair_cost_cents=495,
        state="systemic",
    )
    assert_fields(
        recurrence_by_defect["skip-stitch"],
        repeat_share_pct="0.00",
        median_gap_days=None,
        expected_pieces="3.00",
        state="contained",
    )
    assert column(payload["rows"], "defect_code") == ["open-seam", "skip-stitch"]
    assert _audit_total(factory) == audit_before_recurrence


def test_recurrence_due_again_watch_and_empty(factory: Cli) -> None:
    empty_recurrence = factory.ok("quality rework-repeat", as_of="2026-03-20", mode="recurrence")
    assert_fields(
        empty_recurrence,
        verdict="recurrence_no_history",
        rows=[],
        expected_pieces="0.00",
        clearance_days=0,
    )
    make_bundle(factory, "BND-7", 25)
    factory.rework_order(
        "RW-7", bundle_id="BND-7", defect_code="puckering", quantity=5, opened_date="2026-03-01"
    )
    factory.rework_order(
        "RW-8", bundle_id="BND-7", defect_code="puckering", quantity=5, opened_date="2026-03-03"
    )
    watch_payload = factory.negative(
        "quality rework-repeat",
        as_of="2026-03-20",
        mode="recurrence",
        lookback_days=30,
        horizon_days=30,
        watch_expected_pieces=50,
    )
    # Expected load is only 10 pieces, under the watch threshold,
    # but the two-day median gap against seventeen silent days
    # makes the defect due again on its own rhythm.
    assert_fields(
        watch_payload,
        verdict="recurrence_watch",
        watch_defects=["puckering"],
        expected_pieces="10.00",
    )
    assert_fields(
        watch_payload["rows"][0],
        median_gap_days="2.00",
        days_since_last=17,
        due_again=True,
        state="watch",
    )


def test_recurrence_refusals_and_default_unchanged(factory: Cli) -> None:
    make_bundle(factory, "BND-9", 20)
    factory.rework_order(
        "RW-9", bundle_id="BND-9", defect_code="open-seam", quantity=4, opened_date="2026-03-10"
    )
    default_repeat = factory.ok("quality rework-repeat", as_of="2026-03-20")
    assert default_repeat["verdict"] == "rework_isolated"
    assert "mode" not in default_repeat
    recurrence_refusals = [
        ({"mode": "guess"}, 1, "bad_requirement"),
        ({"horizon_days": 7}, 1, "bad_requirement"),
        ({"mode": "recurrence", "lookback_days": 0}, 2, "out_of_range"),
        ({"mode": "recurrence", "daily_capacity_pieces": 0}, 2, "out_of_range"),
    ]
    for recurrence_kwargs, recurrence_expect, recurrence_error in recurrence_refusals:
        factory.refused(
            "quality rework-repeat",
            as_of="2026-03-20",
            expect=recurrence_expect,
            error=recurrence_error,
            **recurrence_kwargs,
        )


def _tna_task(factory: Cli, name: str, owner: str, planned: str) -> dict:
    return factory.tna_task(name=name, owner=owner, planned_date=planned)


def test_rebalance_moves_latest_due_to_relief_first(factory: Cli) -> None:
    _tna_task(factory, "fabric-booking", "amina", "2026-03-23")
    _tna_task(factory, "trim-booking", "amina", "2026-03-24")
    _tna_task(factory, "sewing-start", "amina", "2026-03-25")
    _tna_task(factory, "packing-start", "amina", "2026-03-26")
    _tna_task(factory, "carton-booking", "bilal", "2026-03-23")
    audit_before_rebalance = _audit_total(factory)
    payload = factory.negative(
        "planning tna-owner-load",
        as_of="2026-03-20",
        mode="rebalance",
        horizon_days=14,
        target_max_share_pct="40",
        relief_owners="carol",
    )
    # Five unit-weight tasks, target load exactly 2: amina's
    # latest-due task moves to empty carol, the next to bilal on
    # the name tie-break, leaving shares 40/40/20.
    assert_fields(
        payload,
        verdict="rebalance_proposed",
        mode="rebalance",
        horizon_end="2026-04-03",
        total_tasks=5,
        total_load="5.00",
        target_load="2.00",
        max_share_after_pct="40.00",
        proposed_moves=2,
        unassigned_tasks=0,
        blocked_tasks=0,
        overdue_tasks=0,
    )
    assert [(move["task"], move["to_owner"]) for move in payload["moves"]] == [
        ("packing-start", "carol"),
        ("sewing-start", "bilal"),
    ]
    rebalance_by_owner = index_by(payload["rows"], "owner")
    assert_fields(
        rebalance_by_owner["amina"],
        tasks_before=4,
        tasks_after=2,
        load_before="4.00",
        load_after="2.00",
        share_after_pct="40.00",
        moves_out=2,
        state="balanced",
        next_due="2026-03-23",
    )
    assert_fields(
        rebalance_by_owner["carol"],
        tasks_before=0,
        tasks_after=1,
        share_after_pct="20.00",
        moves_in=1,
        state="balanced",
    )
    assert _audit_total(factory) == audit_before_rebalance
    default_load = factory.negative("planning tna-owner-load", as_of="2026-03-20")
    assert default_load["verdict"] == "owners_loaded"
    assert "mode" not in default_load


def test_rebalance_blocked_overdue_stays_and_unresolvable(factory: Cli) -> None:
    lab_dip_task = _tna_task(factory, "lab-dip", "amina", "2026-03-10")
    factory.ok("tna-task transition", key=str(lab_dip_task["id"]), to="blocked")
    _tna_task(factory, "fit-approval", "amina", "2026-03-24")
    _tna_task(factory, "size-set", "bilal", "2026-03-24")
    _tna_task(factory, "unnamed-step", "", "2026-03-25")
    blocked_payload = factory.negative(
        "planning tna-owner-load", as_of="2026-03-20", mode="rebalance", target_max_share_pct="40"
    )
    # Weights: blocked overdue lab-dip 2 * 1.5 = 3, three unit
    # tasks, total 6, target 2.40. fit-approval can move to bilal
    # (1 + 1 <= 2.40); amina then holds only the blocked task at
    # 3, which never moves, so the plan is unresolvable.
    assert_fields(
        blocked_payload,
        verdict="rebalance_unresolvable",
        total_tasks=4,
        total_load="6.00",
        target_load="2.40",
        proposed_moves=1,
        unassigned_tasks=1,
        blocked_tasks=1,
        overdue_tasks=1,
    )
    blocked_by_owner = index_by(blocked_payload["rows"], "owner")
    assert_fields(
        blocked_by_owner["amina"],
        load_after="3.00",
        tasks_after=1,
        blocked_tasks=1,
        overdue_tasks=1,
        state="overloaded",
    )
    assert_fields(
        blocked_by_owner["unassigned"],
        tasks_after=1,
        state="unassigned_pool",
        moves_in=0,
        moves_out=0,
    )
    assert blocked_payload["moves"][0]["task"] == "fit-approval"


def test_rebalance_empty_and_refusals(factory: Cli) -> None:
    empty_rebalance = factory.ok(
        "planning tna-owner-load", as_of="2026-03-20", mode="rebalance", relief_owners="carol"
    )
    assert_fields(
        empty_rebalance,
        verdict="rebalance_no_open_tasks",
        total_tasks=0,
        total_load="0.00",
        max_share_after_pct=None,
        proposed_moves=0,
    )
    _tna_task(factory, "shade-band", "amina", "2026-03-24")
    rebalance_refusals = [
        ({"mode": "rebalance", "relief_owners": "amina"}, 1, "bad_requirement"),
        ({"mode": "rebalance", "relief_owners": "carol,carol"}, 1, "bad_requirement"),
        ({"mode": "rebalance", "relief_owners": "unassigned"}, 1, "bad_requirement"),
        ({"relief_owners": "carol"}, 1, "bad_requirement"),
        ({"mode": "rebalance", "overdue_weight": "0.5"}, 2, "out_of_range"),
        ({"mode": "sideways"}, 1, "bad_requirement"),
    ]
    for rebalance_kwargs, rebalance_expect, rebalance_error in rebalance_refusals:
        factory.refused(
            "planning tna-owner-load",
            as_of="2026-03-20",
            expect=rebalance_expect,
            error=rebalance_error,
            **rebalance_kwargs,
        )


def _release_factory(factory: Cli) -> str:
    """Holds on a far-shipping order, judged 45 days after creation."""
    release_as_of = date.today() + timedelta(days=45)
    far_ship = (date.today() + timedelta(days=180)).isoformat()
    factory.purchase_order("PO-2", quantity=500, ship_date=far_ship)
    factory.reservation("RSV-9", po_id="PO-2", metres="400")
    factory.reservation("RSV-10", po_id="PO-2", metres="300")
    factory.reservation("RSV-11", po_id="PO-2", metres="100")
    factory.reservation("RSV-12", metres="200")
    return release_as_of.isoformat()


def test_release_plan_target_overshoot_and_protected(factory: Cli, roll_inspected: Cli) -> None:
    release_as_of = _release_factory(factory)
    audit_before_release = _audit_total(factory)
    payload = factory.ok(
        "fabric reservation-expiry",
        as_of=release_as_of,
        mode="release_plan",
        target_free_m="350",
        min_hold_days=30,
        protect_ship_within_days=7,
        value_cents_per_metre=250,
    )
    # Same age and ship date, so candidates rank by metres: the
    # 400 m hold alone crosses the 350 m target whole, overshoot
    # 50 m; RSV-12 sits on PO-1, long past its ship date, and is
    # protected rather than releasable.
    assert_fields(
        payload,
        verdict="release_target_met",
        mode="release_plan",
        reservations=4,
        held_m="1000.000",
        candidate_m="800.000",
        freed_m="400.000",
        remaining_held_m="600.000",
        shortfall_m="0.000",
        overshoot_m="50.000",
        protected_m="200.000",
        too_young_m="0.000",
        selected_reservations=["RSV-9"],
        value_freed_cents=100000,
    )
    release_by_code = index_by(payload["rows"], "reservation")
    assert_fields(
        release_by_code["RSV-9"],
        status="selected",
        release_rank=1,
        hold_age_days=45,
        metres="400.000",
        po="PO-2",
    )
    assert_fields(release_by_code["RSV-10"], status="not_needed", release_rank=2)
    assert_fields(release_by_code["RSV-12"], status="protected", release_rank=None, po="PO-1")
    assert payload["by_fabric"][0]["selected_m"] == "400.000"
    assert _audit_total(factory) == audit_before_release
    default_expiry = factory.negative("fabric reservation-expiry", as_of=release_as_of)
    assert default_expiry["verdict"] == "holds_at_risk"
    assert "mode" not in default_expiry


def test_release_plan_shortfall_and_too_young(factory: Cli, roll_inspected: Cli) -> None:
    shortfall_as_of = _release_factory(factory)
    shortfall_payload = factory.negative(
        "fabric reservation-expiry",
        as_of=shortfall_as_of,
        mode="release_plan",
        target_free_m="5000",
        min_hold_days=30,
    )
    assert_fields(
        shortfall_payload,
        verdict="release_shortfall",
        freed_m="800.000",
        shortfall_m="4200.000",
        selected_reservations=["RSV-9", "RSV-10", "RSV-11"],
    )
    all_candidates = factory.negative(
        "fabric reservation-expiry", as_of=shortfall_as_of, mode="release_plan", min_hold_days=30
    )
    assert_fields(
        all_candidates, verdict="release_candidates_found", freed_m="800.000", overshoot_m="0.000"
    )
    too_young_payload = factory.ok(
        "fabric reservation-expiry", as_of=shortfall_as_of, mode="release_plan", min_hold_days=90
    )
    assert_fields(
        too_young_payload,
        verdict="release_no_candidates",
        freed_m="0.000",
        too_young_m="800.000",
        protected_m="200.000",
    )


def test_release_plan_empty_and_refusals(factory: Cli) -> None:
    empty_release = factory.ok("fabric reservation-expiry", as_of="2026-03-20", mode="release_plan")
    assert_fields(
        empty_release,
        verdict="release_nothing_held",
        rows=[],
        held_m="0.000",
        freed_m="0.000",
        by_fabric=[],
    )
    release_refusals = [
        ({"target_free_m": "10"}, 1, "bad_requirement"),
        ({"mode": "release_plan", "target_free_m": "-5"}, 2, "out_of_range"),
        ({"mode": "release_plan", "min_hold_days": -1}, 2, "out_of_range"),
        ({"mode": "maybe"}, 1, "bad_requirement"),
    ]
    for release_kwargs, release_expect, release_error in release_refusals:
        factory.refused(
            "fabric reservation-expiry",
            as_of="2026-03-20",
            expect=release_expect,
            error=release_error,
            **release_kwargs,
        )
