"""Cross-currency board totals state per-currency sums.

Seeded factory: buyer B-01 (USD) with PO-1, 1000 pieces at 625
cents = 625000 open. Each test adds buyer B-02 (EUR) with PO-2,
500 pieces at the same unit price = 312500 EUR cents open, so any
board that added the two books into one figure would state a
number in no currency at all.
"""

from __future__ import annotations

from tests.conftest import Cli


def eur_buyer(factory: Cli) -> None:
    factory.buyer("B-02", name="Southwind", country="FR", currency="EUR")
    factory.purchase_order("PO-2", buyer_id="B-02", quantity=500, penalty_bp_per_week=100)


def eur_invoice(
    factory: Cli, code: str = "INV-2", amount: str = "500.00", **fields: object
) -> dict:
    return factory.invoice(code, buyer_id="B-02", po_id="PO-2", amount_cents=amount, **fields)


def test_collections_totals_group_by_currency(factory: Cli) -> None:
    eur_buyer(factory)
    factory.invoice(
        "INV-1", amount_cents="1000.00", issued_date="2026-01-05", due_date="2026-02-19"
    )
    factory.ok("invoice pay", key="INV-1", amount="250.00")
    eur_invoice(factory)
    collections = factory.negative("finance buyer-collections", as_of="2026-03-01")
    assert collections["verdict"] == "collections_overdue"
    assert collections["billed_cents_by_currency"] == {"EUR": 50000, "USD": 100000}
    assert collections["paid_cents_by_currency"] == {"EUR": 0, "USD": 25000}
    assert collections["outstanding_cents_by_currency"] == {"EUR": 50000, "USD": 75000}
    assert collections["overdue_cents_by_currency"] == {"EUR": 0, "USD": 75000}
    assert "billed_cents" not in collections
    rows = {row["buyer"]: row for row in collections["rows"]}
    assert rows["B-01"]["currency"] == "USD"
    assert rows["B-02"]["currency"] == "EUR"
    assert rows["B-02"]["state"] == "collecting"


def test_invoice_ageing_buckets_group_by_currency(factory: Cli) -> None:
    eur_buyer(factory)
    factory.invoice(
        "INV-1", amount_cents="1000.00", issued_date="2026-01-05", due_date="2026-02-19"
    )
    factory.ok("invoice pay", key="INV-1", amount="250.00")
    eur_invoice(factory)
    ageing = factory.ok("invoice ageing", as_of="2026-03-01")
    buckets = {row["bucket"]: row for row in ageing["rows"]}
    assert buckets["current"]["invoices"] == 1
    assert buckets["current"]["outstanding_cents_by_currency"] == {"EUR": 50000}
    assert buckets["1_30"]["outstanding_cents_by_currency"] == {"USD": 75000}
    assert buckets["over_90"]["outstanding_cents_by_currency"] == {}
    assert "outstanding_cents" not in buckets["current"]
    assert ageing["total_outstanding_cents_by_currency"] == {"EUR": 50000, "USD": 75000}
    assert "total_outstanding_cents" not in ageing


def test_dunning_totals_and_amount_group_by_currency(factory: Cli) -> None:
    eur_buyer(factory)
    factory.invoice(
        "INV-1", amount_cents="1000.00", issued_date="2026-01-05", due_date="2026-02-19"
    )
    factory.ok("invoice pay", key="INV-1", amount="250.00")
    eur_invoice(factory)
    payload = factory.negative("invoice dunning", as_of="2026-05-01")
    assert payload["verdict"] == "shipment_hold_recommended"
    assert payload["total_outstanding_cents_by_currency"] == {"EUR": 50000, "USD": 75000}
    assert payload["overdue_outstanding_cents_by_currency"] == {"EUR": 0, "USD": 75000}
    stages = payload["stage_outstanding_cents_by_currency"]
    assert stages["hold_shipment"] == {"EUR": 0, "USD": 75000}
    assert stages["current"] == {"EUR": 50000, "USD": 0}
    assert stages["reminder"] == {"EUR": 0, "USD": 0}
    assert "total_outstanding_cents" not in payload
    rows = {row["invoice"]: row for row in payload["rows"]}
    assert rows["INV-1"]["currency"] == "USD"
    assert rows["INV-1"]["outstanding_amount"] == "750.00"
    assert rows["INV-2"]["currency"] == "EUR"
    assert rows["INV-2"]["outstanding_amount"] == "500.00"
    assert "outstanding_usd" not in rows["INV-2"]


def test_risk_concentration_and_factory_total_by_currency(factory: Cli) -> None:
    eur_buyer(factory)
    payload = factory.ok("finance buyer-risk-board", as_of="2026-03-30")
    assert payload["factory_open_value_cents_by_currency"] == {"EUR": 312500, "USD": 625000}
    assert "factory_open_value_cents" not in payload
    rows = {row["buyer"]: row for row in payload["rows"]}
    assert rows["B-01"]["currency"] == "USD"
    assert rows["B-02"]["currency"] == "EUR"
    # Each buyer is the whole open book in its own currency, so
    # concentration is the full 15 points for both; a mixed book
    # would have split it 10/5 across currencies.
    assert rows["B-01"]["concentration_points"] == "15.0"
    assert rows["B-02"]["concentration_points"] == "15.0"


def test_single_buyer_money_names_its_currency(factory: Cli) -> None:
    eur_buyer(factory)
    eur_invoice(factory)
    exposure = factory.ok("buyer exposure", key="B-02")
    assert exposure["currency"] == "EUR"
    assert exposure["total_exposure_cents"] == 362500
    assert exposure["total_exposure_amount"] == "3625.00"
    assert "total_exposure_usd" not in exposure
    headroom = factory.ok(
        "buyer credit-headroom", key="B-02", as_of="2026-03-30", credit_limit_cents=1000000
    )
    assert headroom["currency"] == "EUR"
    assert headroom["exposure_amount"] == "3625.00"
    assert "exposure_usd" not in headroom
    profile = factory.ok("buyer payment-profile", key="B-02", as_of="2026-04-10")
    assert profile["currency"] == "EUR"
    assert profile["outstanding_cents"] == 50000


def test_cash_forecast_rows_and_totals_by_currency(factory: Cli) -> None:
    eur_buyer(factory)
    factory.invoice("INV-1", amount_cents="6250.00")
    eur_invoice(
        factory, amount="1000.00", issued_date="2026-03-01", due_date="2026-03-25"
    )
    factory.lc_milestone(
        "LC-2", po_id="PO-2", name="sight", pct_bp=2000, due_date="2026-03-01"
    )
    forecast = factory.refused("finance cash-forecast", as_of="2026-03-20", weeks=10)
    assert forecast["verdict"] == "overdue_receivables"
    assert forecast["overdue_cents_by_currency"] == {"EUR": 62500, "USD": 0}
    assert forecast["beyond_horizon_cents_by_currency"] == {"EUR": 0, "USD": 0}
    assert forecast["forecast_total_cents_by_currency"] == {"EUR": 162500, "USD": 625000}
    assert forecast["forecast_total_amount_by_currency"] == {
        "EUR": "1625.00",
        "USD": "6250.00",
    }
    assert forecast["collection_share_pct_by_currency"] == {"EUR": "100.00", "USD": "100.00"}
    assert "forecast_total_cents" not in forecast
    assert "forecast_total_usd" not in forecast
    assert len(forecast["rows"]) == 20
    first_week = {
        row["currency"]: row for row in forecast["rows"] if row["week_start"] == "2026-03-16"
    }
    assert first_week["EUR"]["lc_cents"] == 62500
    assert first_week["EUR"]["cumulative_cents"] == 62500
    assert first_week["USD"]["total_cents"] == 0
    assert first_week["USD"]["cumulative_cents"] == 0
    last_week = {
        row["currency"]: row for row in forecast["rows"] if row["week_start"] == "2026-05-18"
    }
    assert last_week["EUR"]["cumulative_cents"] == 162500
    assert last_week["USD"]["cumulative_cents"] == 625000


def test_cash_forecast_empty_and_beyond_horizon(factory: Cli) -> None:
    empty = factory.ok("finance cash-forecast", as_of="2026-03-20", weeks=2)
    assert empty["verdict"] == "scheduled"
    assert empty["rows"] == []
    assert empty["forecast_total_cents_by_currency"] == {}
    assert empty["collection_share_pct_by_currency"] == {}
    factory.invoice("INV-1", amount_cents="6250.00")
    beyond = factory.ok("finance cash-forecast", as_of="2026-03-20", weeks=2)
    assert beyond["verdict"] == "scheduled"
    assert len(beyond["rows"]) == 2
    assert {row["currency"] for row in beyond["rows"]} == {"USD"}
    assert beyond["forecast_total_cents_by_currency"] == {"USD": 0}
    assert beyond["beyond_horizon_cents_by_currency"] == {"USD": 625000}
    assert beyond["collection_share_pct_by_currency"] == {"USD": "0.00"}


def test_cash_gap_judges_each_currency_alone(factory: Cli) -> None:
    eur_buyer(factory)
    factory.purchase_order("PO-9", quantity=2000, ship_date="2027-04-01")
    factory.invoice(
        "INV-1", po_id="PO-9", amount_cents="7000.00",
        issued_date="2026-03-01", due_date="2026-03-27",
    )
    payload = factory.negative("finance cash-gap", as_of="2026-03-25", weeks=4)
    # The USD surplus would cover the EUR shipping value if the two
    # were netted at par; per currency the EUR weeks are a gap.
    assert payload["verdict"] == "funding_gap"
    assert payload["total_cash_due_cents_by_currency"] == {"EUR": 0, "USD": 700000}
    assert payload["total_shipping_value_cents_by_currency"] == {
        "EUR": 312500,
        "USD": 625000,
    }
    assert "total_cash_due_cents" not in payload
    assert payload["gap_currency_weeks"] == 3
    ship_week = {
        row["currency"]: row
        for row in payload["rows"]
        if row["week_start"] == "2026-04-01"
    }
    assert ship_week["USD"]["cumulative_cents"] == 75000
    assert ship_week["USD"]["state"] == "funded"
    assert ship_week["EUR"]["cumulative_cents"] == -312500
    assert ship_week["EUR"]["state"] == "gap"


def test_cash_gap_no_money_in_horizon(factory: Cli) -> None:
    payload = factory.ok("finance cash-gap", as_of="2026-01-01", weeks=2)
    assert payload["verdict"] == "funded_horizon"
    assert payload["rows"] == []
    assert payload["total_cash_due_cents_by_currency"] == {}
    assert payload["gap_currency_weeks"] == 0


def test_lc_and_penalty_totals_by_currency(factory: Cli) -> None:
    eur_buyer(factory)
    factory.lc_milestone("LC-1", name="sight", pct_bp=3000, due_date="2026-03-01")
    factory.lc_milestone(
        "LC-2", po_id="PO-2", name="sight", pct_bp=2000, due_date="2026-03-01"
    )
    milestones = factory.negative("finance lc-milestones", as_of="2026-03-25")
    assert milestones["verdict"] == "lc_claims_overdue"
    assert milestones["overdue_cents_by_currency"] == {"EUR": 62500, "USD": 187500}
    assert "overdue_cents" not in milestones
    assert [row["po"] for row in milestones["rows"]] == ["PO-2", "PO-1"]
    assert [row["currency"] for row in milestones["rows"]] == ["EUR", "USD"]

    factory.ok("penalty accrue", as_of="2026-04-15")
    exposure = factory.negative("finance penalty-exposure", as_of="2026-04-20")
    assert exposure["verdict"] == "penalty_exposure_open"
    assert exposure["total_exposure_cents_by_currency"] == {"EUR": 6250, "USD": 12500}
    assert "total_exposure_cents" not in exposure
    rows = {row["po"]: row for row in exposure["rows"]}
    assert rows["PO-1"]["currency"] == "USD"
    assert rows["PO-2"]["currency"] == "EUR"
    assert rows["PO-2"]["total_exposure_cents"] == 6250
