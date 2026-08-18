"""Listing buyer-money rows resolves currencies in batched probes.

Presenting a page of invoices used to probe the buyer table once
per row. The page now resolves every currency with at most two
json_each probes, and each row still states its own currency.
"""

from __future__ import annotations

import sqlite3

from tests.conftest import Cli

from stitchledger.record_coerce import present_many
from stitchledger.specs import entity
from stitchledger.store import Session


def test_present_many_batches_currency_probes(factory: Cli) -> None:
    factory.buyer("B-EUR", name="Euro Buyer", country="DE", currency="EUR")
    for index in range(5):
        factory.invoice(f"INV-P{index}", amount_cents="10.00")
    conn = sqlite3.connect(factory.db_path)
    conn.row_factory = sqlite3.Row
    session = Session(conn, factory.db_path)
    rows = session.fetchall("SELECT * FROM invoices ORDER BY id")
    statements: list[str] = []
    conn.set_trace_callback(statements.append)
    presented = present_many(entity("invoice"), rows, session)
    conn.set_trace_callback(None)
    currency_probes = [sql for sql in statements if "currency" in sql]
    assert len(currency_probes) == 1
    assert presented
    assert all(row["currency"] == "USD" for row in presented)
    assert all(row["amount_amount"] == "10.00" for row in presented
               if str(row["code"]).startswith("INV-P"))


def test_invoice_list_states_currency(factory: Cli) -> None:
    factory.invoice("INV-LIST", amount_cents="10.00")
    listing = factory.ok("invoice list", limit=50)
    assert listing["rows"]
    assert all(row["currency"] == "USD" for row in listing["rows"])
