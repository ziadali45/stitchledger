"""Payment-behaviour scoring / DSO forecast mode of ``buyer payment-profile``.

Oracle arithmetic is stated beside each figure: every cent is the
buyer's own currency, score deductions are the declared weights,
forecast legs foot exactly to outstanding.
"""

from __future__ import annotations

import pytest

from tests.conftest import Cli


def _profile(factory: Cli, key: str = "B-01", *, negative: bool = False, **fields: object) -> dict:
    run = factory.negative if negative else factory.ok
    return run("buyer payment-profile", key=key, as_of="2026-04-10", **fields)


def _book(factory: Cli) -> None:
    # INV-A 100000 settled on 30-day terms; INV-B 200000 on 45-day
    # terms, 50000 paid, 14 days overdue at 2026-04-10; INV-C 50000
    # current, due 2026-04-19.  INV-V is void, INV-D not yet issued.
    factory.purchase_order("PO-2", quantity=1000)
    factory.purchase_order("PO-3", quantity=1000)
    factory.invoice(
        "INV-A", amount_cents="1000.00", issued_date="2026-01-10", due_date="2026-02-09"
    )
    factory.ok("invoice pay", key="INV-A", amount="1000.00")
    factory.invoice(
        "INV-B",
        po_id="PO-2",
        amount_cents="2000.00",
        issued_date="2026-02-10",
        due_date="2026-03-27",
    )
    factory.ok("invoice pay", key="INV-B", amount="500.00")
    factory.invoice(
        "INV-C",
        po_id="PO-3",
        amount_cents="500.00",
        issued_date="2026-03-20",
        due_date="2026-04-19",
    )
    factory.invoice("INV-V", amount_cents="100.00", issued_date="2026-03-01", due_date="2026-03-31")
    factory.ok("invoice transition", key="INV-V", to="void")
    factory.invoice("INV-D", amount_cents="100.00", issued_date="2026-05-01", due_date="2026-05-31")


def test_behaviour_score_dso_and_forecast_legs(factory: Cli) -> None:
    _book(factory)
    result = _profile(factory, behaviour_forecast_days=90)
    assert result["mode"] == "payment_behaviour"
    assert result["verdict"] == "payment_watch"
    assert (result["currency"], result["payment_terms_days"]) == ("USD", 30)
    assert (result["forecast_days"], result["window_days"]) == (90, 365)
    totals = result["totals"]
    # Invoiced 100000+200000+50000; paid 100000+50000.
    assert (totals["invoices"], totals["invoiced_cents"]) == (3, 350000)
    assert (totals["paid_cents"], totals["outstanding_cents"]) == (150000, 200000)
    assert totals["outstanding_amount"] == "2000.00"
    assert totals["collection_pct"] == "42.86"
    assert (totals["excluded_future"], totals["excluded_void"]) == (1, 1)
    # Matured: INV-A + INV-B; half of matured cents collected.
    assert result["matured"] == {
        "invoices": 2,
        "invoiced_cents": 300000,
        "paid_cents": 150000,
        "outstanding_cents": 150000,
        "collection_pct": "50.00",
    }
    open_book = result["open"]
    assert (open_book["current_cents"], open_book["overdue_cents"]) == (50000, 150000)
    assert open_book["weighted_days_overdue"] == "14.0"
    assert open_book["oldest_overdue_days"] == 14
    assert (open_book["largest_invoice"], open_book["largest_share_pct"]) == ("INV-B", "75.00")
    assert result["pattern"] == {
        "settled_invoices": 1,
        "part_paid_invoices": 1,
        "untouched_invoices": 1,
        "untouched_overdue_cents": 0,
    }
    # Weighted term (100000x30 + 200000x45 + 50000x30) / 350000 = 38.6.
    assert result["terms"] == {
        "weighted_term_days": "38.6",
        "beyond_terms_invoices": 1,
        "beyond_terms_cents": 200000,
    }
    # Deductions: 30x150/200=22.5, 25x(1-150/300)=12.5,
    # 20x14/90=3.1, untouched 0, 10x200/350=5.7; score 56.2.
    assert {c["signal"]: c["deduction"] for c in result["score"]["components"]} == {
        "overdue_share": "22.5",
        "matured_collection": "12.5",
        "overdue_severity": "3.1",
        "untouched_overdue": "0.0",
        "terms_stretch": "5.7",
    }
    assert (result["score"]["score"], result["score"]["band"]) == ("56.2", "watch")
    assert [
        (c["month"], c["invoiced_cents"], c["outstanding_cents"], c["overdue_cents"])
        for c in result["cohorts"]
    ] == [
        ("2026-01", 100000, 0, 0),
        ("2026-02", 200000, 150000, 150000),
        ("2026-03", 50000, 50000, 0),
    ]
    trailing = result["windows"]["trailing"]
    assert (trailing["from_date"], trailing["to_date"]) == ("2025-04-11", "2026-04-10")
    assert trailing["invoiced_cents"] == 350000
    assert result["windows"]["invoiced_change_pct"] is None
    # DSO 200000/350000x365 = 208.6; best 50000/350000x365 = 52.1;
    # overdue component 150000/350000x365 = 156.4; gap over terms.
    assert result["dso"] == {
        "dso_days": "208.6",
        "best_possible_dso_days": "52.1",
        "overdue_dso_days": "156.4",
        "terms_gap_days": "178.6",
        "trailing_invoiced_cents": 350000,
    }
    # Derived delay: 150000x14 cent-days / 300000 matured = 7 days.
    assert result["expected_delay"] == {
        "days": 7,
        "source": "derived",
        "derived_days": "7.00",
        "overdue_cent_days": 2100000,
        "matured_invoiced_cents": 300000,
    }
    forecast = result["forecast"]
    # INV-B expected 2026-03-27+7 (already past: immediate) and
    # INV-C 2026-04-19+7=2026-04-26, both in the first 30-day leg.
    assert [leg["expected_cents"] for leg in forecast["legs"]] == [200000, 0, 0]
    leg = forecast["legs"][0]
    assert (leg["from_date"], leg["to_date"], leg["cumulative_pct"]) == (
        "2026-04-10",
        "2026-05-09",
        "100.00",
    )
    assert forecast["within_horizon_cents"] == 200000
    assert (forecast["beyond_horizon_cents"], forecast["remaining_cents"]) == (0, 0)
    assert forecast["forecast_dso_days"] == "0.0"
    assert (forecast["next_expected_date"], forecast["last_expected_date"]) == (
        "2026-04-10",
        "2026-04-26",
    )
    # Plain leaf delegates unchanged: ageing, no mode key.
    plain = _profile(factory, negative=True)
    assert "mode" not in plain and plain["verdict"] == "overdue_present"
    assert plain["ageing_cents"]["1_30"] == 150000


def test_stated_delay_pushes_collections_beyond_horizon(factory: Cli) -> None:
    _book(factory)
    result = _profile(
        factory, behaviour_forecast_days=90, behaviour_window_days=180, expected_delay_days=200
    )
    assert result["window_days"] == 180
    assert (result["expected_delay"]["days"], result["expected_delay"]["source"]) == (200, "stated")
    # Derived delay is still stated beside the scenario delay.
    assert result["expected_delay"]["derived_days"] == "7.00"
    forecast = result["forecast"]
    # INV-B due+200 = 2026-10-13, INV-C due+200 = 2026-11-05.
    assert [leg["expected_cents"] for leg in forecast["legs"]] == [0, 0, 0]
    assert forecast["within_horizon_cents"] == 0
    assert (forecast["beyond_horizon_cents"], forecast["beyond_horizon_invoices"]) == (200000, 2)
    assert (forecast["next_expected_date"], forecast["last_expected_date"]) == (
        "2026-10-13",
        "2026-11-05",
    )
    # Nothing collected and no new invoicing: DSO stands at
    # 200000/350000x180 = 102.9 on the 180-day trailing base.
    assert result["dso"]["dso_days"] == "102.9"
    assert forecast["forecast_dso_days"] == "102.9"
    assert forecast["assumes_no_new_invoicing"] is True


def test_critical_eur_buyer_and_unstated_dso(factory: Cli) -> None:
    factory.buyer("B-EUR", name="Euro Buyer", currency="EUR")
    factory.purchase_order("PO-EUR", buyer_id="B-EUR", quantity=1000)
    factory.invoice(
        "INV-E",
        buyer_id="B-EUR",
        po_id="PO-EUR",
        amount_cents="1000.00",
        issued_date="2025-01-01",
        due_date="2025-01-31",
    )
    result = _profile(factory, "B-EUR", negative=True, behaviour_forecast_days=30)
    assert result["verdict"] == "payment_critical"
    assert result["currency"] == "EUR"
    assert result["totals"]["outstanding_amount"] == "1000.00"
    # 434 days overdue: deductions 30+25+20 (severity capped)
    # +15 untouched + 0 terms stretch = 90, score 10.0.
    assert result["open"]["oldest_overdue_days"] == 434
    assert result["score"]["score"] == "10.0"
    # Nothing invoiced inside the trailing 365 days: no DSO stated,
    # and the prior window carries the whole invoice.
    assert result["dso"]["dso_days"] is None
    assert result["dso"]["terms_gap_days"] is None
    assert result["windows"]["trailing"]["invoiced_cents"] == 0
    assert result["windows"]["prior"]["invoiced_cents"] == 100000
    assert result["windows"]["invoiced_change_pct"] == "-100.00"
    # Derived delay 434 days lands the balance exactly at as_of.
    assert result["expected_delay"]["days"] == 434
    assert result["forecast"]["within_horizon_cents"] == 100000
    assert result["forecast"]["forecast_dso_days"] is None


def test_exemplary_settled_and_no_history(factory: Cli) -> None:
    factory.buyer("B-GOOD", name="Prompt Buyer")
    factory.purchase_order("PO-GOOD", buyer_id="B-GOOD", quantity=1000)
    factory.invoice(
        "INV-G",
        buyer_id="B-GOOD",
        po_id="PO-GOOD",
        amount_cents="1000.00",
        issued_date="2026-01-10",
        due_date="2026-02-09",
    )
    factory.ok("invoice pay", key="INV-G", amount="1000.00")
    result = _profile(factory, "B-GOOD", behaviour_forecast_days=60)
    assert result["verdict"] == "payment_exemplary"
    assert result["score"]["score"] == "100.0"
    assert result["dso"]["dso_days"] == "0.0"
    assert [leg["expected_cents"] for leg in result["forecast"]["legs"]] == [0, 0]
    assert result["forecast"]["next_expected_date"] is None
    assert result["open"]["largest_invoice"] is None

    factory.buyer("B-NEW", name="New Buyer")
    empty = _profile(factory, "B-NEW", negative=True, behaviour_forecast_days=60)
    assert empty["verdict"] == "payment_no_history"
    assert empty["score"] == {
        "score": None,
        "band": None,
        "components": empty["score"]["components"],
    }
    assert empty["totals"]["invoiced_cents"] == 0
    assert empty["cohorts"] == [] and empty["dso"]["dso_days"] is None


@pytest.mark.parametrize(
    "fields",
    [
        {"behaviour_window_days": 180},
        {"expected_delay_days": 10},
        {"behaviour_forecast_days": 366},
        {"behaviour_forecast_days": -1},
        {"behaviour_forecast_days": 90, "behaviour_window_days": 29},
        {"behaviour_forecast_days": 90, "behaviour_window_days": 731},
        {"behaviour_forecast_days": 90, "expected_delay_days": 366},
        {"behaviour_forecast_days": 90, "expected_delay_days": -2},
    ],
)
def test_behaviour_refusals(factory: Cli, fields: dict[str, object]) -> None:
    payload = factory.unusable("buyer payment-profile", key="B-01", as_of="2026-04-10", **fields)
    assert isinstance(payload, dict) and payload["error"] == "out_of_range"
