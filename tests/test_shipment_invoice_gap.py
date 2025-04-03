"""Shipment-invoice gap board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, accept_final


def test_shipment_invoice_gap_leakage(factory: Cli) -> None:
    accept_final(factory)
    factory.carton(code="CTN-1", quantity=1000, gross_weight_kg="210")
    factory.shipment(code="SHP-1", quantity=1000)
    board = factory.negative("finance shipment-invoice-gap", as_of="2026-04-10")
    assert board["verdict"] == "invoice_gap_present"
    (row,) = board["rows"]
    assert row["expected_cents"] == 625000
    assert row["invoiced_cents"] == 0
    assert row["state"] == "leakage"


def test_shipment_invoice_gap_matched(factory: Cli) -> None:
    accept_final(factory)
    factory.carton(code="CTN-1", quantity=1000, gross_weight_kg="210")
    factory.shipment(code="SHP-1", quantity=1000)
    factory.invoice("INV-1", amount_cents="6250.00")
    board = factory.ok("finance shipment-invoice-gap", as_of="2026-04-10")
    assert board["verdict"] == "invoice_matched"
    (row,) = board["rows"]
    assert row["gap_cents"] == 0
