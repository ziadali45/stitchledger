"""Shipment scheduling outcomes: booking guards, board, quotes, calcs."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import Cli, accept_final, pack

from stitchledger.engine import run_calc
from stitchledger.errors import StitchError


def book(cli: Cli, code: str = "BK-1", **overrides: object) -> dict:
    fields: dict[str, object] = {
        "code": code,
        "po_id": "PO-1",
        "carrier": "Maersk",
        "method": "sea",
        "vessel": "MV Aurora",
        "etd": "2026-03-30",
        "eta": "2026-04-24",
        "cutoff_date": "2026-03-27",
    }
    fields.update(overrides)
    return cli.ok("shipment-booking create", **fields)


def quote(cli: Cli, code: str, rate: str, transit: int, **overrides: object) -> dict:
    fields: dict[str, object] = {
        "code": code,
        "carrier": "Maersk",
        "method": "sea",
        "origin": "Alexandria",
        "destination": "Hamburg",
        "rate_cents_per_cbm": rate,
        "transit_days": transit,
        "valid_until": "2026-03-31",
    }
    fields.update(overrides)
    return cli.ok("freight-quote create", **fields)


def test_booking_create_reports_ship_date_gap(factory: Cli) -> None:
    booking = book(factory)
    assert booking["status"] == "booked"
    assert booking["po_code"] == "PO-1"
    assert booking["ship_date"] == "2026-04-01"
    assert booking["days_before_ship_date"] == 2


def test_booking_date_order_refused(factory: Cli) -> None:
    late_cutoff = factory.refused(
        "shipment-booking create",
        code="BK-X",
        po_id="PO-1",
        carrier="Maersk",
        etd="2026-03-30",
        eta="2026-04-24",
        cutoff_date="2026-03-31",
    )
    assert late_cutoff["error"] == "cutoff_after_etd"
    early_eta = factory.refused(
        "shipment-booking create",
        code="BK-Y",
        po_id="PO-1",
        carrier="Maersk",
        etd="2026-03-30",
        eta="2026-03-29",
        cutoff_date="2026-03-27",
    )
    assert early_eta["error"] == "eta_before_etd"


def test_second_active_booking_refused_then_allowed_after_cancel(factory: Cli) -> None:
    book(factory)
    again = factory.refused(
        "shipment-booking create",
        code="BK-2",
        po_id="PO-1",
        carrier="CMA",
        etd="2026-04-02",
        eta="2026-04-27",
        cutoff_date="2026-03-31",
    )
    assert again["error"] == "booking_exists"
    factory.ok("shipment-booking transition", key="BK-1", to="cancelled")
    replacement = book(
        factory, "BK-2", etd="2026-04-02", eta="2026-04-27", cutoff_date="2026-03-31"
    )
    assert replacement["status"] == "booked"


def test_booking_closed_order_refused(factory: Cli) -> None:
    factory.ok("purchase-order transition", key="PO-1", to="cancelled")
    refused = factory.refused(
        "shipment-booking create",
        code="BK-1",
        po_id="PO-1",
        carrier="Maersk",
        etd="2026-03-30",
        eta="2026-04-24",
        cutoff_date="2026-03-27",
    )
    assert refused["error"] == "order_not_open"


def test_generic_transition_cannot_load(factory: Cli) -> None:
    book(factory)
    factory.ok("shipment-booking transition", key="BK-1", to="confirmed")
    code, payload, _ = factory.run(
        "shipment-booking", "transition", "--key", "BK-1", "--to", "loaded"
    )
    assert code == 2
    assert "loaded" in str(payload)


def test_loading_requires_release_and_packing(factory: Cli) -> None:
    book(factory)
    factory.ok("shipment-booking transition", key="BK-1", to="confirmed")
    blocked = factory.refused("shipment-booking advance", key="BK-1", to_status="loaded")
    assert blocked["error"] == "shipment_not_released"
    accept_final(factory)
    unpacked = factory.refused("shipment-booking advance", key="BK-1", to_status="loaded")
    assert unpacked["error"] == "nothing_packed"
    pack(factory)
    loaded = factory.ok("shipment-booking advance", key="BK-1", to_status="loaded")
    assert loaded["status"] == "loaded"
    sailed = factory.ok("shipment-booking advance", key="BK-1", to_status="sailed")
    assert sailed["verdict"] == "sailed"
    arrived = factory.ok("shipment-booking advance", key="BK-1", to_status="arrived")
    assert arrived["status"] == "arrived"


def test_reschedule_rules(factory: Cli) -> None:
    book(factory)
    moved = factory.ok(
        "shipment-booking reschedule",
        key="BK-1",
        etd="2026-04-03",
        eta="2026-04-28",
        cutoff_date="2026-04-01",
    )
    assert moved["etd"] == "2026-04-03"
    assert moved["verdict"] == "rescheduled"
    bad = factory.refused(
        "shipment-booking reschedule",
        key="BK-1",
        etd="2026-04-03",
        eta="2026-04-28",
        cutoff_date="2026-04-04",
    )
    assert bad["error"] == "cutoff_after_etd"
    factory.ok("shipment-booking transition", key="BK-1", to="cancelled")
    locked = factory.refused(
        "shipment-booking reschedule",
        key="BK-1",
        etd="2026-04-05",
        eta="2026-04-30",
        cutoff_date="2026-04-03",
    )
    assert locked["error"] == "booking_locked"


def test_schedule_board_verdicts(factory: Cli) -> None:
    code, board, _ = factory.run("schedule", "board", "--as-of", "2026-03-20")
    assert code == 0
    assert board["counts"]["unbooked"] == 1
    assert board["rows"][0]["verdict"] == "unbooked"
    book(factory)
    code, board, _ = factory.run("schedule", "board", "--as-of", "2026-03-25")
    assert code == 1  # cutoff in two days, nothing packed
    assert board["verdict"] == "attention"
    assert board["rows"][0]["days_to_cutoff"] == 2
    assert board["rows"][0]["verdict"] == "at_risk"
    pack(factory)
    code, board, _ = factory.run("schedule", "board", "--as-of", "2026-03-25")
    assert code == 0
    assert board["rows"][0]["verdict"] == "on_track"
    assert board["rows"][0]["packed"] == 1000
    code, board, _ = factory.run("schedule", "board", "--as-of", "2026-03-28")
    assert code == 1
    assert board["rows"][0]["verdict"] == "cutoff_missed"


def test_schedule_board_unbooked_late(factory: Cli) -> None:
    code, board, _ = factory.run("schedule", "board", "--as-of", "2026-04-02")
    assert code == 1
    assert board["counts"]["unbooked_late"] == 1


def test_quote_comparison_ranks_and_checks_ship_date(factory: Cli) -> None:
    quote(factory, "Q-SLOW", "60.00", 30)
    quote(factory, "Q-FAST", "95.00", 10)
    quote(factory, "Q-OLD", "40.00", 5, valid_until="2026-03-01")
    result = factory.ok("freight-quote compare", key="PO-1", cbm="12.5", as_of="2026-03-20")
    assert [q["code"] for q in result["quotes"]] == ["Q-SLOW", "Q-FAST"]
    assert result["cheapest"] == "Q-SLOW"
    assert result["cheapest_meeting_ship_date"] == "Q-FAST"
    slow, fast = result["quotes"]
    assert slow["total_cents"] == 75000
    assert slow["meets_ship_date"] is False
    assert fast["total_usd"] == "1187.50"
    assert fast["arrival_date"] == "2026-03-30"


def test_quote_comparison_no_valid_quote(factory: Cli) -> None:
    code, payload, _ = factory.run(
        "freight-quote", "compare", "--key", "PO-1", "--cbm", "10", "--as-of", "2026-03-20"
    )
    assert code == 1
    assert payload["verdict"] == "no_quote"
    assert payload["cheapest"] is None


def test_consolidation_groups_by_buyer_week(factory: Cli) -> None:
    factory.ok(
        "purchase-order create",
        code="PO-2",
        buyer_id="B-01",
        style_id="ST-100",
        quantity="500",
        unit_price_cents="6.25",
        order_date="2026-01-06",
        ship_date="2026-04-02",
    )
    book(factory)
    plan = factory.ok("schedule consolidation", as_of="2026-03-20")
    assert plan["consolidatable_groups"] == 1
    group = plan["groups"][0]
    assert group["orders"] == 2
    assert group["quantity"] == 1500
    assert group["booked"] == 1
    assert group["earliest_cutoff"] == "2026-03-27"


def test_booking_reports(factory: Cli) -> None:
    book(factory)
    quote(factory, "Q-1", "85.00", 21)
    carriers = factory.ok("report run", name="bookings-by-carrier", as_of="2026-03-20")
    assert carriers["rows"][0]["carrier"] == "Maersk"
    assert carriers["rows"][0]["quantity"] == 1000
    cutoffs = factory.ok("report run", name="cutoffs-next-14-days", as_of="2026-03-20")
    assert cutoffs["rows"][0]["days_to_cutoff"] == 7
    lanes = factory.ok("report run", name="freight-quotes-by-lane", as_of="2026-03-20")
    assert lanes["rows"][0]["cheapest_rate_cents"] == 8500


def test_scheduling_calculators() -> None:
    demurrage = run_calc(
        "demurrage-cost",
        {
            "days_at_terminal": 20,
            "free_days": 7,
            "base_rate_cents": "75.00",
            "tier_after_days": 7,
            "tier_rate_cents": "125.00",
        },
    )
    assert demurrage["chargeable_days"] == 13
    assert demurrage["base_days"] == 7
    assert demurrage["tier_days"] == 6
    assert demurrage["demurrage_cents"] == 7 * 7500 + 6 * 12500
    free = run_calc(
        "demurrage-cost",
        {"days_at_terminal": 5, "base_rate_cents": "75.00", "tier_rate_cents": "125.00"},
    )
    assert free["verdict"] == "within_free_time"
    buffer_result = run_calc(
        "transit-buffer",
        {"transit_days": 24, "customs_days": 3, "buffer_days": 2, "days_until_instore": 35},
    )
    assert buffer_result["required_lead_days"] == 29
    assert buffer_result["slack_days"] == 6
    fill = run_calc(
        "fcl-lcl-break-even",
        {
            "volume_cbm": "40",
            "container_cbm": "67.7",
            "container_rate_cents": "2400.00",
            "lcl_rate_cents_per_cbm": "85.00",
        },
    )
    assert fill["containers"] == 1
    assert fill["lcl_cents"] == 340000
    assert fill["verdict"] == "fcl_cheaper"
    readiness = run_calc(
        "cutoff-readiness",
        {"quantity": 1000, "packed": 600, "days_to_cutoff": 2, "demonstrated_daily_packing": "250"},
    )
    assert readiness["remaining"] == 400
    assert readiness["required_daily_packing"] == Decimal("200.00")
    assert readiness["verdict"] == "on_pace"
    with pytest.raises(StitchError):
        run_calc(
            "cutoff-readiness",
            {
                "quantity": 100,
                "packed": 101,
                "days_to_cutoff": 2,
                "demonstrated_daily_packing": "50",
            },
        )
