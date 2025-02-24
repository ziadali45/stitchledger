"""TNA slippage, amendment queue and booking cutoff outcomes."""

from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import Cli, accept_final, pack, produce


def tna_task(
    factory: Cli,
    name: str,
    owner: str,
    planned: str,
    *,
    status: str = "pending",
    done_date: str | None = None,
) -> None:
    created = factory.tna_task(name=name, owner=owner, planned_date=planned)
    key = str(created["id"])
    if done_date is not None:
        factory.ok("tna-task update", key=key, done_date=done_date)
    if status != "pending":
        factory.ok("tna-task transition", key=key, to=status)


def booking(factory: Cli, code: str, po: str, cutoff: str, etd: str, eta: str) -> None:
    factory.shipment_booking(code, po_id=po, carrier="Maersk", etd=etd, eta=eta, cutoff_date=cutoff)


def test_tna_slippage_by_owner(factory: Cli) -> None:
    empty = factory.ok("schedule tna-slippage", as_of="2026-03-31")
    assert empty["verdict"] == "no_tasks"
    assert empty["rows"] == []
    tna_task(factory, "Fabric approval", "Merch", "2026-03-20")
    tna_task(factory, "Lab dip", "Merch", "2026-03-25", status="blocked")
    tna_task(factory, "Trim card", "Merch", "2026-03-18", status="waived")
    tna_task(factory, "PP sample", "QA", "2026-04-05")
    tna_task(factory, "Fit approval", "QA", "2026-03-10", status="done", done_date="2026-03-15")
    tna_task(factory, "Size set", "QA", "2026-03-12", status="done", done_date="2026-03-12")
    tna_slippage_payload = factory.negative("schedule tna-slippage", as_of="2026-03-31")
    assert tna_slippage_payload["verdict"] == "blocked_present"
    assert tna_slippage_payload["tasks"] == 6
    assert tna_slippage_payload["blocked"] == 1
    assert tna_slippage_payload["overdue"] == 2
    assert tna_slippage_payload["due_7d"] == 1
    merch, qa = tna_slippage_payload["rows"]
    assert merch["owner"] == "Merch"
    assert merch["tasks"] == 3
    assert merch["pending"] == 1
    assert merch["blocked"] == 1
    assert merch["waived"] == 1
    assert merch["overdue"] == 2
    assert merch["completion_pct"] == "0.00"
    assert merch["avg_late_days"] is None
    assert merch["state"] == "blocked_present"
    assert qa["owner"] == "QA"
    assert qa["done"] == 2
    assert qa["due_7d"] == 1
    assert qa["late_done"] == 1
    assert qa["avg_late_days"] == "5.00"
    assert qa["completion_pct"] == "66.67"
    assert qa["state"] == "due_soon"
    assert [
        (row["task"], row["status"], row["days_overdue"]) for row in tna_slippage_payload["at_risk"]
    ] == [("Fabric approval", "pending", 11), ("Lab dip", "blocked", 6)]
    assert tna_slippage_payload["at_risk"][0]["po"] == "PO-1"
    assert tna_slippage_payload["at_risk"][0]["ship_date"] == "2026-04-01"


def test_tna_slippage_on_track_then_due_soon(factory: Cli) -> None:
    tna_task(factory, "Bulk approval", "Merch", "2026-05-01")
    tna_slippage_payload = factory.ok("schedule tna-slippage", as_of="2026-03-31")
    assert tna_slippage_payload["verdict"] == "tna_on_track"
    tna_task(factory, "PP sample", "QA", "2026-04-05")
    tna_slippage_payload = factory.ok("schedule tna-slippage", as_of="2026-03-31")
    assert tna_slippage_payload["verdict"] == "due_soon"
    assert tna_slippage_payload["due_7d"] == 1


def test_amendment_queue_fresh_approved_and_stale(factory: Cli) -> None:
    empty = factory.ok("schedule amendment-queue", as_of="2026-03-31")
    assert empty["verdict"] == "no_open_amendments"
    assert empty["rows"] == []
    factory.order_amendment(code="AMD-Q", kind="quantity", new_quantity=1200)
    factory.order_amendment(code="AMD-P", kind="price", new_price_cents="6.50")
    probe = factory.ok("schedule amendment-queue", as_of="2026-03-31", stale_days=365)
    created_day = probe["rows"][0]["created_day"]
    fresh = factory.ok("schedule amendment-queue", as_of=created_day, stale_days=7)
    assert fresh["verdict"] == "amendments_fresh"
    assert fresh["proposed"] == 2
    assert fresh["stale"] == 0
    factory.order_amendment(code="AMD-S", kind="ship_date", new_ship_date="2026-04-15")
    factory.ok("order-amendment approve", key="AMD-S")
    approved = factory.ok("schedule amendment-queue", as_of=created_day, stale_days=7)
    assert approved["verdict"] == "approved_unapplied"
    assert approved["approved"] == 1
    stale_as_of = (date.fromisoformat(created_day) + timedelta(days=10)).isoformat()
    amendment_queue_payload = factory.negative(
        "schedule amendment-queue", as_of=stale_as_of, stale_days=7
    )
    assert amendment_queue_payload["verdict"] == "stale_amendments"
    assert amendment_queue_payload["open_amendments"] == 3
    assert amendment_queue_payload["proposed"] == 2
    assert amendment_queue_payload["approved"] == 1
    assert amendment_queue_payload["stale"] == 2
    # Quantity +200 x 625c and price +25c x 1,000 pieces.
    assert amendment_queue_payload["net_value_delta_cents"] == 150000
    assert amendment_queue_payload["gross_value_delta_cents"] == 150000
    quantity, price, ship = amendment_queue_payload["rows"]
    assert quantity["code"] == "AMD-Q"
    assert quantity["age_days"] == 10
    assert quantity["value_delta_cents"] == 125000
    assert quantity["state"] == "stale_proposed"
    assert price["code"] == "AMD-P"
    assert price["value_delta_cents"] == 25000
    assert ship["code"] == "AMD-S"
    assert ship["value_delta_cents"] == 0
    assert ship["ship_shift_days"] == 14
    assert ship["state"] == "approved_unapplied"
    assert ship["buyer"] == "B-01"


def test_booking_cutoff_states(factory: Cli) -> None:
    empty = factory.ok("schedule booking-cutoffs", as_of="2026-03-31")
    assert empty["verdict"] == "no_active_bookings"
    booking(factory, "BK-MISS", "PO-1", "2026-03-27", "2026-03-30", "2026-04-24")
    factory.purchase_order(code="PO-2", quantity=500, ship_date="2026-04-10")
    booking(factory, "BK-LATE", "PO-2", "2026-04-05", "2026-04-12", "2026-05-01")
    factory.purchase_order(code="PO-3", quantity=800, ship_date="2026-04-20")
    factory.carton(code="CTN-3", po_id="PO-3", quantity=400)
    booking(factory, "BK-SOON", "PO-3", "2026-04-02", "2026-04-05", "2026-04-30")
    factory.purchase_order(code="PO-4", quantity=600, ship_date="2026-05-01")
    factory.carton(code="CTN-4", po_id="PO-4", quantity=600)
    booking(factory, "BK-OK", "PO-4", "2026-04-25", "2026-04-28", "2026-05-20")
    booking_cutoff_payload = factory.negative("schedule booking-cutoffs", as_of="2026-03-31")
    assert booking_cutoff_payload["verdict"] == "cutoff_missed_present"
    assert booking_cutoff_payload["active_bookings"] == 4
    assert booking_cutoff_payload["cutoff_missed"] == 1
    assert booking_cutoff_payload["cutoff_imminent"] == 1
    assert booking_cutoff_payload["etd_after_ship"] == 1
    missed, soon, late, ready = booking_cutoff_payload["rows"]
    assert missed["booking"] == "BK-MISS"
    assert missed["days_to_cutoff"] == -4
    assert missed["transit_days"] == 25
    assert missed["ship_gap_days"] == 2
    assert missed["packed_pct"] == "0.00"
    assert missed["state"] == "cutoff_missed"
    assert soon["booking"] == "BK-SOON"
    assert soon["days_to_cutoff"] == 2
    assert soon["packed"] == 400
    assert soon["packed_pct"] == "50.00"
    assert soon["state"] == "cutoff_imminent"
    assert late["booking"] == "BK-LATE"
    assert late["ship_gap_days"] == -2
    assert late["state"] == "etd_after_ship"
    assert ready["booking"] == "BK-OK"
    assert ready["days_to_cutoff"] == 25
    assert ready["packed_pct"] == "100.00"
    assert ready["state"] == "booked_ok"


def test_booking_cutoff_loaded_past_cutoff_is_ready(factory: Cli) -> None:
    accept_final(factory)
    pack(factory, 1000)
    booking(factory, "BK-LOAD", "PO-1", "2026-03-27", "2026-03-30", "2026-04-24")
    factory.ok("shipment-booking transition", key="BK-LOAD", to="confirmed")
    factory.ok("shipment-booking advance", key="BK-LOAD", to_status="loaded")
    booking_cutoff_payload = factory.ok("schedule booking-cutoffs", as_of="2026-03-31")
    assert booking_cutoff_payload["verdict"] == "bookings_ready"
    (booking_cutoff_row,) = booking_cutoff_payload["rows"]
    assert booking_cutoff_row["status"] == "loaded"
    assert booking_cutoff_row["days_to_cutoff"] == -4
    assert booking_cutoff_row["packed_pct"] == "100.00"
    assert booking_cutoff_row["state"] == "loaded"


# Capacity profile seeded arithmetic: PO-1 remaining work is
# 1000 pieces * 12.5 SMV = 12500 minutes shipping Wed 2026-04-01;
# line L-1 pools 25 * 480 * 0.8 = 9600 minutes a day at default
# efficiency. From Mon 2026-03-30 the ship week holds five business
# days including as_of, so cumulative capacity is 48000 minutes.


def test_capacity_profile_feasible_week(factory: Cli) -> None:
    payload = factory.ok("schedule capacity-profile", as_of="2026-03-30", horizon_weeks=2)
    assert payload["verdict"] == "feasible_profile"
    assert payload["daily_capacity_minutes"] == "9600.00"
    assert payload["total_remaining_minutes"] == "12500.00"
    assert payload["first_infeasible_week"] is None
    assert payload["max_shortfall_minutes"] == "0.00"
    assert payload["beyond_horizon_orders"] == []
    first, second = payload["rows"]
    assert first["week_start"] == "2026-03-30"
    assert first["orders"] == ["PO-1"]
    assert first["remaining_minutes"] == "12500.00"
    assert first["cumulative_capacity_minutes"] == "48000.00"
    assert first["cumulative_slack_minutes"] == "35500.00"
    assert first["cumulative_load_pct"] == "26.04"
    assert first["business_days"] == 5
    assert first["state"] == "feasible"
    assert second["week_start"] == "2026-04-06"
    assert second["orders"] == []
    assert second["cumulative_required_minutes"] == "12500.00"
    assert second["cumulative_capacity_minutes"] == "96000.00"


def test_capacity_profile_infeasible_prices_shortfall(factory: Cli) -> None:
    # 1000bp: 1200 minutes a day, 6000 by week end, shortfall 6500
    # over five business days is 1300 extra minutes a day.
    payload = factory.negative(
        "schedule capacity-profile", as_of="2026-03-30", horizon_weeks=1, efficiency_bp=1000
    )
    assert payload["verdict"] == "infeasible_present"
    assert payload["first_infeasible_week"] == "2026-03-30"
    assert payload["max_shortfall_minutes"] == "6500.00"
    assert payload["extra_daily_minutes"] == "1300.00"
    (row,) = payload["rows"]
    assert row["cumulative_load_pct"] == "208.33"
    assert row["cumulative_slack_minutes"] == "-6500.00"
    assert row["state"] == "infeasible"


def test_capacity_profile_tight_band(factory: Cli) -> None:
    # 2200bp: 2640 a day, 13200 by week end, load 94.70 percent.
    payload = factory.negative(
        "schedule capacity-profile", as_of="2026-03-30", horizon_weeks=1, efficiency_bp=2200
    )
    assert payload["verdict"] == "tight_present"
    (row,) = payload["rows"]
    assert row["cumulative_capacity_minutes"] == "13200.00"
    assert row["cumulative_load_pct"] == "94.70"
    assert row["state"] == "tight"


def test_capacity_profile_names_beyond_horizon(factory: Cli) -> None:
    payload = factory.ok("schedule capacity-profile", as_of="2026-03-23", horizon_weeks=1)
    assert payload["verdict"] == "clear"
    assert payload["beyond_horizon_orders"] == ["PO-1"]
    assert payload["total_remaining_minutes"] == "0.00"
    (row,) = payload["rows"]
    assert row["week_start"] == "2026-03-23"
    assert row["orders"] == []


def test_capacity_profile_finished_order_needs_no_capacity(factory: Cli) -> None:
    produce(factory, 1000, entry_date="2026-03-30")
    payload = factory.ok("schedule capacity-profile", as_of="2026-03-30", horizon_weeks=1)
    assert payload["verdict"] == "clear"
    assert payload["finished_orders"] == ["PO-1"]
    assert payload["total_remaining_minutes"] == "0.00"


def test_capacity_profile_refusals(factory: Cli) -> None:
    factory.refused(
        "schedule capacity-profile",
        as_of="2026-03-30",
        horizon_weeks=0,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "schedule capacity-profile", as_of="2026-03-30", efficiency_bp=0, error="zero_efficiency"
    )
