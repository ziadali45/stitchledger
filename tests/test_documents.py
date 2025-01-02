"""Shipment documents and buyer concentration outcomes."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, lc_milestone, make_invoice, pack, ship


def buyer_order(factory: Cli, buyer: str, code: str, quantity: int) -> None:
    factory.ok("buyer create", code=buyer, name=f"Buyer {buyer}", country="DE", currency="USD")
    factory.create(
        "purchase-order",
        code,
        buyer_id=buyer,
        quantity=quantity,
        order_date="2026-02-15",
        ship_date="2026-04-15",
    )


def test_shipment_documents_complete(factory: Cli) -> None:
    pack(factory)
    accept_final(factory)
    ship(factory)
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    make_invoice(factory)
    lc_milestone(factory, pct_bp=10000)
    factory.ok("lc-milestone transition", key="LC-1", to="due")
    factory.ok("lc-milestone claim", key="LC-1")
    shipment_documents_result = factory.ok("shipment documents", key="SHP-1")
    assert shipment_documents_result["verdict"] == "complete"
    assert shipment_documents_result["missing"] == []
    assert shipment_documents_result["linked_cartons"] == 1
    assert shipment_documents_result["linked_pieces"] == 1000
    assert shipment_documents_result["linked_weight_kg"] == "420.00"
    assert shipment_documents_result["final_inspection"] == "accept"
    assert shipment_documents_result["invoice_amount_cents"] == 625000
    assert shipment_documents_result["invoice_balance_cents"] == 625000
    assert shipment_documents_result["lc_total_cents"] == 625000
    assert shipment_documents_result["lc_claimed_cents"] == 625000
    assert shipment_documents_result["tracking_ref"] == "MSKU-123"


def test_shipment_documents_names_missing_pieces(factory: Cli) -> None:
    pack(factory)
    accept_final(factory)
    ship(factory)
    shipment_documents_result = factory.refused("shipment documents", key="SHP-1")
    assert shipment_documents_result["verdict"] == "incomplete"
    assert shipment_documents_result["missing"] == ["cartons_not_linked", "invoice_missing"]
    assert shipment_documents_result["linked_pieces"] == 0
    assert shipment_documents_result["invoices"] == 0


def test_buyer_concentration_single_buyer(factory: Cli) -> None:
    buyer_concentration_result = factory.refused("planning buyer-concentration")
    assert buyer_concentration_result["verdict"] == "concentrated"
    assert buyer_concentration_result["buyers"] == 1
    assert buyer_concentration_result["open_value_cents"] == 625000
    assert buyer_concentration_result["top_buyer"] == "B-01"
    assert buyer_concentration_result["top_share_pct"] == "100.00"
    assert buyer_concentration_result["herfindahl"] == "10000"


def test_buyer_concentration_diversified(factory: Cli) -> None:
    buyer_order(factory, "B-02", "PO-2", 1000)
    buyer_order(factory, "B-03", "PO-3", 1000)
    buyer_concentration_result = factory.ok("planning buyer-concentration")
    assert buyer_concentration_result["verdict"] == "diversified"
    assert buyer_concentration_result["buyers"] == 3
    assert buyer_concentration_result["open_value_cents"] == 1875000
    assert buyer_concentration_result["top_share_pct"] == "33.33"
    assert buyer_concentration_result["herfindahl"] == "3333"
    assert [row["share_pct"] for row in buyer_concentration_result["rows"]] == [
        "33.33",
        "33.33",
        "33.33",
    ]
