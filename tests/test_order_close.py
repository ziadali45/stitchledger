"""Guarded order-close outcomes."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, make_invoice, ship


def shipped_order(factory: Cli, packed: Cli) -> None:
    accept_final(factory)
    ship(factory)
    factory.ok("purchase-order transition", key="PO-1", to="in_production")
    factory.ok("purchase-order transition", key="PO-1", to="shipped")


def test_close_refused_until_invoice_settled(factory: Cli, packed: Cli) -> None:
    shipped_order(factory, packed)
    missing = factory.refused("purchase-order close", key="PO-1")
    assert missing["error"] == "invoice_missing"
    make_invoice(factory)
    outstanding = factory.refused("purchase-order close", key="PO-1")
    assert outstanding["error"] == "invoice_outstanding"
    assert outstanding["details"]["outstanding_cents"] == 625000
    shown = factory.ok("purchase-order show", key="PO-1")
    assert shown["status"] == "shipped"
    factory.ok("invoice pay", key="INV-1", amount="6250.00")
    closed = factory.ok("purchase-order close", key="PO-1")
    assert closed["status"] == "closed"
    assert closed["shipped_pieces"] == 1000
    assert closed["invoices"] == 1
    assert closed["outstanding_cents"] == 0
    again = factory.refused("purchase-order close", key="PO-1")
    assert again["error"] == "bad_transition"


def test_close_allow_uninvoiced_explicit(factory: Cli, packed: Cli) -> None:
    shipped_order(factory, packed)
    closed = factory.ok("purchase-order close", key="PO-1", allow_uninvoiced=True)
    assert closed["status"] == "closed"
    assert closed["invoices"] == 0


def test_close_requires_shipped_status(factory: Cli) -> None:
    close_requires_refused = factory.refused(
        "purchase-order close", key="PO-1", error="bad_transition"
    )
    assert close_requires_refused["details"] == {"from": "confirmed", "to": "closed"}
