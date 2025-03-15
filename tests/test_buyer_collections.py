"""Buyer collections board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli


def test_buyer_collections_overdue_names_the_buyer(factory: Cli) -> None:
    factory.invoice(
        "INV-1", amount_cents="1000.00", issued_date="2026-01-05", due_date="2026-02-19"
    )
    factory.ok("invoice pay", key="INV-1", amount="250.00")
    factory.invoice("INV-2", amount_cents="500.00", issued_date="2026-04-05", due_date="2026-05-20")
    collections = factory.negative("finance buyer-collections", as_of="2026-03-01")
    assert collections["verdict"] == "collections_overdue"
    assert collections["billed_cents"] == 150000
    assert collections["paid_cents"] == 25000
    assert collections["overdue_cents"] == 75000
    (buyer_row,) = collections["rows"]
    assert buyer_row["buyer"] == "B-01"
    assert buyer_row["collection_pct"] == "16.67"
    assert buyer_row["overdue_invoices"] == 1
    assert buyer_row["state"] == "overdue"


def test_buyer_collections_current_before_due(factory: Cli) -> None:
    factory.invoice(
        "INV-1", amount_cents="1000.00", issued_date="2026-04-05", due_date="2026-05-20"
    )
    factory.ok("invoice pay", key="INV-1", amount="1000.00")
    collections = factory.ok("finance buyer-collections", as_of="2026-05-01")
    assert collections["verdict"] == "collections_current"
    assert collections["outstanding_cents"] == 0
    (buyer_row,) = collections["rows"]
    assert buyer_row["collection_pct"] == "100.00"
    assert buyer_row["state"] == "collecting"
