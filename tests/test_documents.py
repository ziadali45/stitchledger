"""Shipment documents and buyer concentration outcomes."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, make_invoice, pack, ship


def buyer_order(factory: Cli, buyer: str, code: str, quantity: int) -> None:
    factory.ok("buyer create", code=buyer, name=f"Buyer {buyer}", country="DE", currency="USD")
    factory.ok(
        "purchase-order create",
        code=code,
        buyer_id=buyer,
        style_id="ST-100",
        quantity=quantity,
        unit_price_cents="6.25",
        order_date="2026-02-15",
        ship_date="2026-04-15",
    )


def test_shipment_documents_complete(factory: Cli) -> None:
    pack(factory)
    accept_final(factory)
    ship(factory)
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    make_invoice(factory)
    factory.ok(
        "lc-milestone create",
        code="LC-1",
        po_id="PO-1",
        name="sight",
        pct_bp=10000,
        due_date="2026-03-01",
    )
    factory.ok("lc-milestone transition", key="LC-1", to="due")
    factory.ok("lc-milestone claim", key="LC-1")
    result = factory.ok("shipment documents", key="SHP-1")
    assert result["verdict"] == "complete"
    assert result["missing"] == []
    assert result["linked_cartons"] == 1
    assert result["linked_pieces"] == 1000
    assert result["linked_weight_kg"] == "420.00"
    assert result["final_inspection"] == "accept"
    assert result["invoice_amount_cents"] == 625000
    assert result["invoice_balance_cents"] == 625000
    assert result["lc_total_cents"] == 625000
    assert result["lc_claimed_cents"] == 625000
    assert result["tracking_ref"] == "MSKU-123"


def test_shipment_documents_names_missing_pieces(factory: Cli) -> None:
    pack(factory)
    accept_final(factory)
    ship(factory)
    result = factory.refused("shipment documents", key="SHP-1")
    assert result["verdict"] == "incomplete"
    assert result["missing"] == ["cartons_not_linked", "invoice_missing"]
    assert result["linked_pieces"] == 0
    assert result["invoices"] == 0


def test_buyer_concentration_single_buyer(factory: Cli) -> None:
    result = factory.refused("planning buyer-concentration")
    assert result["verdict"] == "concentrated"
    assert result["buyers"] == 1
    assert result["open_value_cents"] == 625000
    assert result["top_buyer"] == "B-01"
    assert result["top_share_pct"] == "100.00"
    assert result["herfindahl"] == "10000"


def test_buyer_concentration_diversified(factory: Cli) -> None:
    buyer_order(factory, "B-02", "PO-2", 1000)
    buyer_order(factory, "B-03", "PO-3", 1000)
    result = factory.ok("planning buyer-concentration")
    assert result["verdict"] == "diversified"
    assert result["buyers"] == 3
    assert result["open_value_cents"] == 1875000
    assert result["top_share_pct"] == "33.33"
    assert result["herfindahl"] == "3333"
    assert [row["share_pct"] for row in result["rows"]] == ["33.33", "33.33", "33.33"]
