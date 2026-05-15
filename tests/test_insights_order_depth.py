"""Order-depth reports over seeded buyers, orders, styles and packs."""

from __future__ import annotations

from tests.conftest import Cli

from stitchledger.insights_order_depth import ORDER_DEPTH_REPORTS


def rows(factory: Cli, name: str, as_of: str = "2026-03-31") -> list[dict]:
    return factory.ok("report run", name=name, as_of=as_of, limit=50)["rows"]


def seed_book(factory: Cli) -> None:
    factory.buyer("B-02", name="Southwind", country="FR", currency="EUR",
                  payment_terms_days=60)
    factory.style("ST-200", name="Wrap dress", category="dress",
                  smv_minutes="20", target_cost_cents="9.00")
    factory.ok("style transition", key="ST-200", to="sampling")
    factory.purchase_order("PO-2", buyer_id="B-02", style_id="ST-200",
                           quantity=500, unit_price_cents="8.00",
                           order_date="2026-02-01", ship_date="2026-05-15",
                           penalty_bp_per_week=200)
    factory.po_line(po_id="PO-2", colour="red", size="M", quantity=300)
    factory.po_line(po_id="PO-2", colour="red", size="L", quantity=200)
    factory.order_amendment(new_quantity=1200)
    factory.order_amendment("AMD-2", po_id="PO-2", kind="price",
                            new_price_cents="6.50")
    factory.sample("SMP-1")
    factory.sample("SMP-2", style_id="ST-200", kind="proto",
                   sent_date="2026-02-10", due_date="2026-02-20")
    factory.fit_comment(sample_id="SMP-1", area="chest", comment="Pulls",
                        severity="critical")
    factory.fit_comment("FC-2", sample_id="SMP-1", area="sleeve",
                        comment="Long", severity="minor")
    factory.grade_rule(measurement="chest", base_value="96", grade_step="4",
                       tolerance="1")
    factory.grade_rule(measurement="chest", size="L", base_value="100",
                       grade_step="4", tolerance="1")
    factory.grade_rule(style_id="ST-200", measurement="waist",
                       base_value="72", grade_step="2", tolerance="0.5")
    factory.barcode_assignment()
    factory.barcode_assignment("BC-2", size="L", upc_input="03600029146")
    factory.barcode_assignment("BC-3", style_id="ST-200", colour="red",
                               upc_input="03600029147")
    factory.create("bom-line", style_id="ST-200", item_kind="fabric",
                   item_code="FAB-2", consumption="1.80", wastage_bp=500,
                   unit_cost_cents="3.00")
    factory.create("bom-line", style_id="ST-200", item_kind="trim",
                   item_code="ZIP-1", consumption="1", unit="piece",
                   wastage_bp=200, unit_cost_cents="0.50")
    factory.create("operation", style_id="ST-200", seq=1,
                   name="Join side seams", machine="overlock",
                   smv_minutes="5", grade="A")
    factory.create("operation", style_id="ST-200", seq=2, name="Hem",
                   machine="flatlock", smv_minutes="15", grade="B")


def test_order_depth_report_names_are_distinct() -> None:
    names = [report.name for report in ORDER_DEPTH_REPORTS]
    assert len(names) == len(set(names))


def test_ord_currency_ship_month_and_lead_band(factory: Cli) -> None:
    seed_book(factory)
    assert rows(factory, "ord-currency-status-book") == [
        {"currency": "EUR", "status": "confirmed", "buyers": 1, "orders": 1,
         "pieces": 500, "value_cents": 400000},
        {"currency": "USD", "status": "confirmed", "buyers": 1, "orders": 1,
         "pieces": 1000, "value_cents": 625000},
    ]
    assert rows(factory, "ord-ship-month-status") == [
        {"ship_month": "2026-04", "status": "confirmed", "orders": 1,
         "pieces": 1000, "value_cents": 625000},
        {"ship_month": "2026-05", "status": "confirmed", "orders": 1,
         "pieces": 500, "value_cents": 400000},
    ]
    assert rows(factory, "ord-lead-time-band") == [
        {"lead_band": "61-90", "orders": 1, "pieces": 1000,
         "value_cents": 625000, "mean_unit_price_cents": "625"},
        {"lead_band": "over90", "orders": 1, "pieces": 500,
         "value_cents": 400000, "mean_unit_price_cents": "800"},
    ]


def test_ord_penalty_matrix_and_amendments(factory: Cli) -> None:
    seed_book(factory)
    assert rows(factory, "ord-penalty-rate-band") == [
        {"penalty_bp_per_week": 100, "open_orders": 1, "pieces": 1000,
         "value_cents": 625000, "weekly_exposure_cents": "6250"},
        {"penalty_bp_per_week": 200, "open_orders": 1, "pieces": 500,
         "value_cents": 400000, "weekly_exposure_cents": "8000"},
    ]
    assert rows(factory, "ord-matrix-cell-depth") == [
        {"po": "PO-1", "colours": 1, "sizes": 3, "cells": 3,
         "matrix_quantity": 1000, "order_quantity": 1000,
         "matrix_fill_pct": "100.00"},
        {"po": "PO-2", "colours": 1, "sizes": 2, "cells": 2,
         "matrix_quantity": 500, "order_quantity": 500,
         "matrix_fill_pct": "100.00"},
    ]
    assert rows(factory, "ord-amendment-kind-status") == [
        {"kind": "price", "status": "proposed", "amendments": 1,
         "stated_new_quantity": 0, "stated_new_price_cents": 650},
        {"kind": "quantity", "status": "proposed", "amendments": 1,
         "stated_new_quantity": 1200, "stated_new_price_cents": 0},
    ]


def test_buy_terms_category_and_span(factory: Cli) -> None:
    seed_book(factory)
    assert rows(factory, "buy-currency-terms-exposure") == [
        {"currency": "USD", "buyers": 1, "open_orders": 1,
         "open_value_cents": 625000, "weighted_terms_days": "30.00"},
        {"currency": "EUR", "buyers": 1, "open_orders": 1,
         "open_value_cents": 400000, "weighted_terms_days": "60.00"},
    ]
    assert rows(factory, "buy-category-mix") == [
        {"buyer": "B-01", "category": "knit_top", "orders": 1,
         "pieces": 1000, "value_cents": 625000},
        {"buyer": "B-02", "category": "dress", "orders": 1,
         "pieces": 500, "value_cents": 400000},
    ]
    assert rows(factory, "buy-order-span") == [
        {"buyer": "B-01", "first_order": "2026-01-05",
         "last_order": "2026-01-05", "span_days": 0, "orders": 1,
         "pieces": 1000, "value_cents": 625000},
        {"buyer": "B-02", "first_order": "2026-02-01",
         "last_order": "2026-02-01", "span_days": 0, "orders": 1,
         "pieces": 500, "value_cents": 400000},
    ]
