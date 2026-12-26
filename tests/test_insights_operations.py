"""Operations report outcomes: every declared row runs, seeded rows answer."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.conftest import Cli

OPERATIONS_REPORT_NAMES = [
    "buyer-ship-month-value",
    "style-smv-load-open",
    "colour-mix-open-orders",
    "bom-cost-by-style",
    "supplier-roll-quality-age",
    "gsm-spread-by-fabric",
    "reservation-cover-by-order",
    "cut-plan-plies-efficiency",
    "bundle-size-bands",
    "line-hourly-defect-profile",
    "inspector-accept-rate",
    "defect-severity-by-month",
    "rework-closure-cycle",
    "audit-finding-age-severity",
    "invoice-collection-by-month",
    "cost-category-share",
    "debit-dispute-ageing",
    "machine-age-downtime",
    "utility-cost-by-kind-month",
    "subcontract-rate-spread-process",
    "booking-container-mix",
    "lc-overdue-by-buyer",
    "penalty-waiver-rate-by-buyer",
    "tna-owner-completion",
]


@pytest.mark.parametrize("report_name", OPERATIONS_REPORT_NAMES)
def test_operations_report_runs_on_seeded_factory(factory: Cli, report_name: str) -> None:
    operations_result = factory.ok("report run", name=report_name, as_of="2026-03-25", limit=50)
    assert operations_result["report"] == report_name
    assert operations_result["as_of"] == "2026-03-25"
    assert isinstance(operations_result["rows"], list)
    assert operations_result["total"] == len(operations_result["rows"])


def test_buyer_ship_month_and_style_smv_load(factory: Cli) -> None:
    ship_month = factory.ok("report run", name="buyer-ship-month-value", as_of="2026-03-25")
    (ship_month_entry,) = ship_month["rows"]
    assert ship_month_entry["buyer"] == "B-01"
    assert ship_month_entry["ship_month"] == "2026-04"
    assert ship_month_entry["orders"] == 1
    assert ship_month_entry["pieces"] == 1000
    assert ship_month_entry["value_cents"] == 625000
    smv_load = factory.ok("report run", name="style-smv-load-open", as_of="2026-03-25")
    (smv_entry,) = smv_load["rows"]
    assert smv_entry["style"] == "ST-100"
    assert smv_entry["pieces"] == 1000
    assert smv_entry["smv_minutes"] == "12500.00"
    assert smv_entry["smv_hours"] == "208.33"


def test_colour_mix_open_orders_share(factory: Cli) -> None:
    colour_mix = factory.ok("report run", name="colour-mix-open-orders", as_of="2026-03-25")
    (colour_entry,) = colour_mix["rows"]
    assert colour_entry["colour"] == "navy"
    assert colour_entry["orders"] == 1
    assert colour_entry["pieces"] == 1000
    assert colour_entry["share_pct"] == "100.00"


def test_inspector_accept_rate_after_final(factory: Cli, final_accepted: Cli) -> None:
    accept_rate = factory.ok("report run", name="inspector-accept-rate", as_of="2026-03-25")
    assert accept_rate["total"] >= 1
    for inspector_entry in accept_rate["rows"]:
        assert inspector_entry["closed_lots"] >= 1
        assert 0 <= Decimal(inspector_entry["accept_pct"]) <= 100


def test_invoice_collection_by_month(factory: Cli, invoice_made: Cli) -> None:
    collection = factory.ok("report run", name="invoice-collection-by-month", as_of="2026-04-20")
    (collection_entry,) = collection["rows"]
    assert collection_entry["issue_month"] == "2026-04"
    assert collection_entry["invoices"] == 1
    assert collection_entry["invoiced_cents"] == 625000
    assert collection_entry["collected_cents"] == 0
    assert collection_entry["outstanding_cents"] == 625000
    assert collection_entry["collected_pct"] == "0.00"
