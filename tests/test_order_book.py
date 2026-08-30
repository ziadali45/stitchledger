"""Order-book summary mode of ``planning order-board``.

Oracle arithmetic is stated beside each figure: an order is worth
quantity x unit price in exact cents of its buyer's currency, and
the buyer/status/month groupings foot to each currency total.
"""

from __future__ import annotations

import pytest
from tests.conftest import Cli


def _book(factory: Cli) -> None:
    # Seeded PO-1: B-01 (USD) 1000 x 625c = 625000, ship 2026-04-01,
    # confirmed, so overdue-open at 2026-04-10.
    factory.buyer("B-02", name="Southwind")
    factory.buyer("B-EUR", name="Euro Buyer", currency="EUR")
    factory.purchase_order("PO-2", quantity=500, unit_price_cents="10.00",
                           ship_date="2026-04-15")
    factory.ok("purchase-order transition", key="PO-2", to="in_production")
    factory.purchase_order("PO-3", buyer_id="B-02", quantity=100,
                           unit_price_cents="5.00", ship_date="2026-05-20")
    factory.purchase_order("PO-4", buyer_id="B-EUR", quantity=200,
                           unit_price_cents="20.00", ship_date="2026-05-10")
    factory.purchase_order("PO-5", buyer_id="B-EUR", quantity=50,
                           unit_price_cents="10.00", ship_date="2026-04-20")
    factory.ok("purchase-order transition", key="PO-5", to="in_production")
    factory.ok("purchase-order transition", key="PO-5", to="shipped")
    factory.purchase_order("PO-6", quantity=999, ship_date="2026-05-01")
    factory.ok("purchase-order transition", key="PO-6", to="cancelled")
    factory.purchase_order("PO-7", quantity=10, ship_date="2026-07-01")
    factory.purchase_order("PO-8", quantity=10, ship_date="2026-03-15")


def test_summary_by_buyer_status_month_exact_cents(factory: Cli) -> None:
    _book(factory)
    result = factory.negative("planning order-board", as_of="2026-04-10",
                              order_book_months=3)
    assert result["mode"] == "order_book_summary"
    assert result["verdict"] == "order_book_overdue"
    assert result["window"] == {
        "from_date": "2026-04-01", "to_date": "2026-06-30", "months": 3,
        "month_list": ["2026-04", "2026-05", "2026-06"]}
    assert result["orders"] == 5
    assert result["currencies"] == ["EUR", "USD"]
    assert result["excluded"] == {"cancelled_in_window": 1,
                                  "before_window": 1, "after_window": 1}
    totals = {row["currency"]: row for row in result["totals"]}
    # USD: 625000 + 500x1000 + 100x500; EUR: 200x2000 + 50x1000.
    assert (totals["USD"]["orders"], totals["USD"]["quantity"]) == (3, 1600)
    assert totals["USD"]["value_cents"] == 1_175_000
    assert totals["USD"]["value_amount"] == "11750.00"
    assert totals["USD"]["buyers"] == 2
    assert (totals["USD"]["open_orders"], totals["USD"]["open_cents"]) == (3, 1_175_000)
    assert (totals["USD"]["overdue_orders"],
            totals["USD"]["overdue_cents"]) == (1, 625_000)
    # 1175000 / 1600 pieces = 734.375c, half-up.
    assert totals["USD"]["weighted_unit_price_cents"] == "734.38"
    assert (totals["EUR"]["orders"], totals["EUR"]["quantity"]) == (2, 250)
    assert totals["EUR"]["value_cents"] == 450_000
    # Only PO-4 is still open; shipped PO-5 never inflates open cents.
    assert (totals["EUR"]["open_orders"], totals["EUR"]["open_cents"]) == (1, 400_000)
    assert totals["EUR"]["overdue_orders"] == 0
    assert totals["EUR"]["weighted_unit_price_cents"] == "1800.00"

    buyers = {(r["currency"], r["buyer"]): r for r in result["by_buyer"]}
    assert buyers[("USD", "B-01")]["value_cents"] == 1_125_000
    assert buyers[("USD", "B-01")]["share_pct"] == "95.74"
    assert buyers[("USD", "B-02")]["value_cents"] == 50_000
    assert buyers[("USD", "B-02")]["share_pct"] == "4.26"
    assert buyers[("EUR", "B-EUR")]["share_pct"] == "100.00"

    statuses = {(r["currency"], r["status"]): r for r in result["by_status"]}
    # USD confirmed is PO-1 + PO-3; in production is PO-2 alone.
    assert statuses[("USD", "confirmed")]["value_cents"] == 675_000
    assert statuses[("USD", "confirmed")]["share_pct"] == "57.45"
    assert statuses[("USD", "in_production")]["value_cents"] == 500_000
    assert statuses[("EUR", "confirmed")]["share_pct"] == "88.89"
    assert statuses[("EUR", "shipped")]["value_cents"] == 50_000
    assert statuses[("EUR", "shipped")]["open_cents"] == 0

    months = {(r["month"], r["currency"]): r for r in result["by_month"]}
    assert months[("2026-04", "USD")]["value_cents"] == 1_125_000
    assert months[("2026-04", "EUR")]["value_cents"] == 50_000
    assert months[("2026-05", "USD")]["value_cents"] == 50_000
    assert months[("2026-05", "EUR")]["value_cents"] == 400_000
    # June trades in neither currency: zero rows, not missing rows.
    for currency in ("USD", "EUR"):
        june = months[("2026-06", currency)]
        assert (june["orders"], june["value_cents"]) == (0, 0)
        assert june["share_pct"] == "0.00"
        assert june["weighted_unit_price_cents"] is None
    # Every grouping foots to its currency total, orders and cents.
    for grouping in ("by_buyer", "by_status", "by_month"):
        for currency in ("USD", "EUR"):
            rows = [r for r in result[grouping] if r["currency"] == currency]
            assert sum(r["orders"] for r in rows) == totals[currency]["orders"]
            assert sum(r["value_cents"] for r in rows) == totals[currency]["value_cents"]
            assert sum(r["quantity"] for r in rows) == totals[currency]["quantity"]

    assert result["concentration"] == [
        {"currency": "EUR", "buyer": "B-EUR", "value_cents": 450_000,
         "share_pct": "100.00", "concentrated": True},
        {"currency": "USD", "buyer": "B-01", "value_cents": 1_125_000,
         "share_pct": "95.74", "concentrated": True}]
    largest = {r["currency"]: r for r in result["largest_by_currency"]}
    assert (largest["USD"]["code"], largest["USD"]["value_cents"]) == ("PO-1", 625_000)
    assert largest["USD"]["share_pct"] == "53.19"
    assert (largest["EUR"]["code"], largest["EUR"]["value_cents"]) == ("PO-4", 400_000)
    assert result["next_ship_date"] == "2026-04-01"
    assert result["last_ship_date"] == "2026-05-20"

    # Plain leaf delegates unchanged: open board, no mode key.
    plain = factory.negative("planning order-board", as_of="2026-04-10")
    assert "mode" not in plain and plain["verdict"] == "overdue_orders"
    assert (plain["open_orders"], plain["overdue_orders"]) == (6, 2)


def test_concentrated_then_summarised(factory: Cli) -> None:
    _book(factory)
    # May alone: one buyer per currency, nothing overdue at 05-01.
    may = factory.negative("planning order-board", as_of="2026-05-01",
                           order_book_months=1)
    assert may["verdict"] == "order_book_concentrated"
    assert may["orders"] == 2
    # June: three equal USD buyers, 100 x 1000c each, share 33.33.
    factory.buyer("B-03", name="Third Buyer")
    for code, buyer in (("PO-J1", "B-01"), ("PO-J2", "B-02"), ("PO-J3", "B-03")):
        factory.purchase_order(code, buyer_id=buyer, quantity=100,
                               unit_price_cents="10.00", ship_date="2026-06-15")
    june = factory.ok("planning order-board", as_of="2026-06-01",
                      order_book_months=1)
    assert june["verdict"] == "order_book_summarised"
    assert june["currencies"] == ["USD"]
    assert june["totals"][0]["value_cents"] == 300_000
    assert [r["share_pct"] for r in june["by_buyer"]] == ["33.33"] * 3
    assert june["concentration"][0]["concentrated"] is False


def test_empty_window_invents_no_totals(factory: Cli) -> None:
    _book(factory)
    result = factory.negative("planning order-board", as_of="2027-01-15",
                              order_book_months=2)
    assert result["verdict"] == "order_book_empty"
    assert result["orders"] == 0
    assert result["totals"] == [] and result["by_month"] == []
    assert result["concentration"] == []
    assert result["largest_by_currency"] == []
    assert result["next_ship_date"] is None
    # Seven live orders ship before the window; the cancelled one is
    # outside it, so it is not counted as cancelled-in-window.
    assert result["excluded"] == {"cancelled_in_window": 0,
                                  "before_window": 7, "after_window": 0}


@pytest.mark.parametrize("fields", [
    {"order_book_months": 37},
    {"order_book_months": -1},
    {"order_book_months": 3, "limit": 10},
    {"order_book_months": 3, "limit": 0},
])
def test_summary_refusals(factory: Cli, fields: dict[str, object]) -> None:
    payload = factory.unusable("planning order-board", as_of="2026-04-10",
                               **fields)
    assert isinstance(payload, dict) and payload["error"] == "out_of_range"
