"""Supply and trade board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, lc_milestone


def _machine(factory: Cli, code: str, kind: str = "sewing") -> None:
    factory.create("machine", code=code, name=f"Machine {code}", kind=kind)


def _job(factory: Cli, code: str, machine_code: str, kind: str, scheduled: str) -> None:
    factory.create(
        "maintenance-job", code=code, machine_id=machine_code, kind=kind, scheduled_date=scheduled
    )


def _complete(factory: Cli, code: str, day: str, downtime: int) -> None:
    factory.ok(
        "maintenance-job complete",
        key=code,
        completed_date=day,
        downtime_minutes=downtime,
        cost="25.00",
    )


def test_machine_downtime_pareto_concentration(factory: Cli) -> None:
    _machine(factory, "M-1", "sewing")
    _machine(factory, "M-2", "overlock")
    _job(factory, "JOB-1", "M-1", "breakdown", "2026-03-01")
    _complete(factory, "JOB-1", "2026-03-02", 300)
    _job(factory, "JOB-2", "M-2", "preventive", "2026-03-05")
    _complete(factory, "JOB-2", "2026-03-05", 60)
    downtime_board = factory.negative("planning machine-downtime", as_of="2026-03-25", days=90)
    assert downtime_board["verdict"] == "downtime_concentrated"
    assert downtime_board["total_downtime_minutes"] == 360
    top_kind = downtime_board["rows"][0]
    assert top_kind["machine_kind"] == "sewing"
    assert top_kind["breakdown_minutes"] == 300
    assert top_kind["share_pct"] == "83.33"
    assert top_kind["cumulative_share_pct"] == "83.33"
    assert downtime_board["rows"][1]["cumulative_share_pct"] == "100.00"


def test_maintenance_overdue_board_ageing(factory: Cli) -> None:
    _machine(factory, "M-1")
    _job(factory, "JOB-OLD", "M-1", "preventive", "2026-02-01")
    _job(factory, "JOB-NEW", "M-1", "breakdown", "2026-03-20")
    overdue_board = factory.negative("planning maintenance-overdue", as_of="2026-03-25")
    assert overdue_board["verdict"] == "maintenance_backlogged"
    assert overdue_board["overdue_jobs"] == 2
    assert overdue_board["jobs_over_month"] == 1
    by_kind = {entry["job_kind"]: entry for entry in overdue_board["rows"]}
    assert by_kind["preventive"]["max_days_overdue"] == 52
    assert by_kind["preventive"]["oldest_scheduled"] == "2026-02-01"
    assert by_kind["breakdown"]["jobs_over_month"] == 0


def test_utility_cost_board_window(factory: Cli) -> None:
    empty_board = factory.negative("planning utility-cost", as_of="2026-03-25", days=30)
    assert empty_board["verdict"] == "no_meter_readings"
    factory.create("utility-meter", code="ELEC-1")
    factory.create("meter-reading", code="RD-1", value="10000")
    factory.create("meter-reading", code="RD-2", reading_date="2026-03-25", value="12100")
    utility_board = factory.ok("planning utility-cost", as_of="2026-03-25", days=30)
    assert utility_board["verdict"] == "utility_cost_recorded"
    assert utility_board["total_cost_cents"] == 25200
    (electricity_entry,) = utility_board["rows"]
    assert electricity_entry["utility_kind"] == "electricity"
    assert electricity_entry["consumption"] == "2100.0000"
    assert electricity_entry["cost_share_pct"] == "100.00"
    assert electricity_entry["cost_per_day_cents"] == "840.00"


def test_subcontractor_performance_overdue_open(factory: Cli) -> None:
    factory.create(
        "subcontract-order",
        code="SUB-1",
        vendor="WashCo",
        process="washing",
        quantity=1000,
        rate_cents_per_piece="0.40",
        sent_date="2026-03-01",
        due_date="2026-03-15",
    )
    factory.ok("subcontract-order receive", key="SUB-1", received=800, rejected=40)
    vendor_board = factory.negative("planning subcontractor-performance", as_of="2026-03-25")
    assert vendor_board["verdict"] == "subcontract_overdue"
    assert vendor_board["overdue_open_qty"] == 200
    (washco_entry,) = vendor_board["rows"]
    assert washco_entry["vendor"] == "WashCo"
    assert washco_entry["received_pct"] == "80.00"
    assert washco_entry["reject_pct_of_received"] == "5.00"
    assert washco_entry["order_value_cents"] == 40000


def test_freight_quote_board_spread_and_stale(factory: Cli) -> None:
    factory.create(
        "freight-quote",
        code="FQ-1",
        carrier="Maersk",
        origin="Alexandria",
        destination="Hamburg",
        rate_cents_per_cbm="18.00",
        transit_days=18,
        valid_until="2026-04-30",
    )
    factory.create(
        "freight-quote",
        code="FQ-2",
        carrier="MSC",
        origin="Alexandria",
        destination="Hamburg",
        rate_cents_per_cbm="24.00",
        transit_days=21,
        valid_until="2026-03-20",
    )
    quote_board = factory.negative("finance freight-quotes", as_of="2026-03-25")
    assert quote_board["verdict"] == "quotes_stale"
    assert quote_board["already_expired"] == 1
    (lane_entry,) = quote_board["rows"]
    assert lane_entry["quotes"] == 2
    assert lane_entry["carriers"] == 2
    assert lane_entry["cheapest_rate_cents_per_cbm"] == 1800
    assert lane_entry["dearest_rate_cents_per_cbm"] == 2400
    assert lane_entry["spread_pct"] == "33.33"
    assert lane_entry["fastest_transit_days"] == 18


def test_booking_cutoff_board_ahead_and_missed(factory: Cli) -> None:
    factory.create("shipment-booking", code="BK-1")
    cutoff_board = factory.ok("planning booking-cutoffs", as_of="2026-03-25", horizon_days=21)
    assert cutoff_board["verdict"] == "cutoffs_ahead"
    assert cutoff_board["cutoff_within_week"] == 1
    assert cutoff_board["cutoff_passed"] == 0
    (carrier_entry,) = cutoff_board["rows"]
    assert carrier_entry["nearest_cutoff"] == "2026-03-28"


def test_booking_cutoff_board_missed_cutoff(factory: Cli) -> None:
    factory.create(
        "shipment-booking",
        code="BK-2",
        etd="2026-03-22",
        eta="2026-04-10",
        cutoff_date="2026-03-20",
    )
    missed_board = factory.negative("planning booking-cutoffs", as_of="2026-03-25")
    assert missed_board["verdict"] == "cutoff_missed"
    assert missed_board["cutoff_passed"] == 1


def test_lc_milestone_board_overdue_claim(factory: Cli) -> None:
    lc_milestone(factory, "LC-1", pct_bp=3000, due_date="2026-03-01")
    milestone_board = factory.negative("finance lc-milestones", as_of="2026-03-25")
    assert milestone_board["verdict"] == "lc_claims_overdue"
    assert milestone_board["overdue_cents"] == 187500
    (order_entry,) = milestone_board["rows"]
    assert order_entry["po"] == "PO-1"
    assert order_entry["milestones"] == 1
    assert order_entry["amount_cents"] == 187500
    assert order_entry["earliest_due"] == "2026-03-01"


def test_penalty_exposure_board_outstanding(factory: Cli) -> None:
    clear_board = factory.ok("finance penalty-exposure", as_of="2026-03-25")
    assert clear_board["verdict"] == "penalty_exposure_clear"
    factory.ok("penalty accrue", as_of="2026-04-15")
    factory.create("debit-note", code="DN-1", issued_date="2026-04-16")
    exposure_board = factory.negative("finance penalty-exposure", as_of="2026-04-20")
    assert exposure_board["verdict"] == "penalty_exposure_open"
    assert exposure_board["total_exposure_cents"] == 12500
    (exposure_entry,) = exposure_board["rows"]
    assert exposure_entry["po"] == "PO-1"
    assert exposure_entry["max_days_late"] == 14
    assert exposure_entry["debit_outstanding_cents"] == 12500
    assert exposure_entry["total_exposure_cents"] == 12500
