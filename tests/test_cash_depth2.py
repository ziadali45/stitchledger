"""Working-capital optimisation: hand-computed oracle, lean CLI base.

Payables: USD 1,000,000c at 2%/10 net 30 borrowing 12% captures;
EUR 500,000c at 0.5%/10 net 60 borrowing 18% pays net; GBP 730,000c
at 1%/10 net 30 borrowing 10% stretches 30 days at a 0.2% penalty.
Sales: USD 2,000,000c under an LC beats open account; EUR 1,000,000c
on open account beats a dear LC.  Every cent below is that book
worked by hand; currencies are never summed together.
"""

from __future__ import annotations

import sqlite3

import pytest

from stitchledger.domain_cash_optimisation import (
    lc_vs_open_account,
    payment_timing,
    working_capital_optimisation,
)
from stitchledger.errors import StitchError
from tests.conftest import Cli

PAYABLES = [
    {
        "label": "fabric-usd",
        "invoice_cents": 1_000_000,
        "currency": "USD",
        "discount_bp": 200,
        "discount_days": 10,
        "net_days": 30,
        "annual_borrowing_bp": 1200,
    },
    {
        "label": "trims-eur",
        "invoice_cents": 500_000,
        "currency": "EUR",
        "discount_bp": 50,
        "discount_days": 10,
        "net_days": 60,
        "annual_borrowing_bp": 1800,
    },
    {
        "label": "yarn-gbp",
        "invoice_cents": 730_000,
        "currency": "GBP",
        "discount_bp": 100,
        "discount_days": 10,
        "net_days": 30,
        "annual_borrowing_bp": 1000,
        "stretch_days": 30,
        "late_penalty_bp": 20,
    },
]
SALES = [
    {
        "label": "buyer-usd",
        "invoice_cents": 2_000_000,
        "currency": "USD",
        "lc_fee_bp": 80,
        "lc_fixed_fee_cents": 5000,
        "lc_days_to_cash": 5,
        "open_account_days": 60,
        "annual_borrowing_bp": 1200,
        "open_default_bp": 100,
        "open_collection_bp": 25,
    },
    {
        "label": "buyer-eur",
        "invoice_cents": 1_000_000,
        "currency": "EUR",
        "lc_fee_bp": 150,
        "lc_fixed_fee_cents": 10_000,
        "lc_days_to_cash": 7,
        "open_account_days": 30,
        "annual_borrowing_bp": 600,
        "open_default_bp": 10,
    },
]


def _terms(rows: list[dict[str, object]], label: str) -> dict[str, object]:
    return {k: v for row in rows if row["label"] == label for k, v in row.items() if k != "label"}


def test_capture_discount_oracle() -> None:
    result = payment_timing(**_terms(PAYABLES, "fabric-usd"))
    assert result["recommendation"] == "capture_discount"
    assert result["saving_vs_net_cents"] == 13_556
    # (2/98) x (365/20) annualises to 3724.49bp, the break-even rate.
    assert result["annualised_discount_bp"] == "3724.49"
    assert result["break_even_borrowing_bp"] == "3724.49"
    capture = result["capture"]
    assert isinstance(capture, dict)
    assert capture["discount_cents"] == 20_000
    assert capture["paid_cents"] == 980_000
    # Financing is on the discounted amount actually paid early:
    # 980,000 x 12% x 20/365 = 6,443.84 -> 6,444 half-up.
    assert capture["financing_cost_cents"] == 6_444
    assert capture["total_cost_cents"] == 986_444
    assert capture["net_gain_cents"] == 13_556
    assert result["stretch"] is None  # not offered, not invented


def test_thin_discount_pays_net_and_stretch_can_win() -> None:
    thin = payment_timing(**_terms(PAYABLES, "trims-eur"))
    assert thin["recommendation"] == "pay_net"
    assert thin["saving_vs_net_cents"] == 0
    assert thin["annualised_discount_bp"] == "366.83"  # under 18% borrowing
    capture = thin["capture"]
    assert isinstance(capture, dict)
    # 497,500 x 18% x 50/365 = 12,267.12; the 2,500 discount loses.
    assert capture["financing_cost_cents"] == 12_267
    assert capture["net_gain_cents"] == -9_767

    stretched = payment_timing(**_terms(PAYABLES, "yarn-gbp"))
    assert stretched["recommendation"] == "stretch"
    assert stretched["saving_vs_net_cents"] == 4_540
    capture = stretched["capture"]
    stretch = stretched["stretch"]
    assert isinstance(capture, dict) and isinstance(stretch, dict)
    # Capture: 722,700 x 10% x 20/365 = 3,960 exactly, gain 3,340.
    assert capture["financing_cost_cents"] == 3_960
    assert capture["net_gain_cents"] == 3_340
    # Stretch: holding 730,000 for 30 days saves 6,000, penalty 1,460.
    assert stretch["financing_saved_cents"] == 6_000
    assert stretch["late_penalty_cents"] == 1_460
    assert stretch["total_cost_cents"] == 725_460
    assert stretch["pay_day"] == 60


def test_lc_beats_open_account_oracle() -> None:
    result = lc_vs_open_account(**_terms(SALES, "buyer-usd"))
    assert result["recommendation"] == "lc"
    assert result["lc_advantage_cents"] == 40_164
    assert result["cash_days_saved_by_lc"] == 55
    lc, open_account = result["lc"], result["open_account"]
    assert isinstance(lc, dict) and isinstance(open_account, dict)
    # LC: 16,000 fee + 5,000 fixed + 2,000,000 x 12% x 5/365 = 3,288.
    assert lc["fee_cents"] == 16_000
    assert lc["financing_cost_cents"] == 3_288
    assert lc["total_cost_cents"] == 24_288
    assert lc["net_proceeds_cents"] == 1_975_712
    # Open: 20,000 expected default + 5,000 collection + 39,452 wait.
    assert open_account["expected_default_cents"] == 20_000
    assert open_account["financing_cost_cents"] == 39_452
    assert open_account["total_cost_cents"] == 64_452
    # The LC wins even at zero default, so break-even is negative.
    assert result["break_even_default_bp"] == "-100.82"
    assert result["break_even_default_feasible"] is False


def test_open_account_wins_and_break_even_crosses() -> None:
    result = lc_vs_open_account(**_terms(SALES, "buyer-eur"))
    assert result["recommendation"] == "open_account"
    assert result["lc_advantage_cents"] == -20_219
    assert result["saving_vs_open_account_cents"] == 0
    lc, open_account = result["lc"], result["open_account"]
    assert isinstance(lc, dict) and isinstance(open_account, dict)
    assert lc["total_cost_cents"] == 26_151  # 15,000 + 10,000 + 1,151
    assert open_account["total_cost_cents"] == 5_932  # 1,000 + 4,932
    assert result["break_even_default_bp"] == "212.19"
    assert result["break_even_default_feasible"] is True
    # Plug the crossing back in: 212bp still favours open, 213bp the LC.
    terms = _terms(SALES, "buyer-eur")
    assert lc_vs_open_account(**{**terms, "open_default_bp": 212})["recommendation"] == (
        "open_account"
    )
    assert lc_vs_open_account(**{**terms, "open_default_bp": 213})["recommendation"] == "lc"


def test_book_totals_per_currency_never_mixed() -> None:
    result = working_capital_optimisation(payables=PAYABLES, sales=SALES)
    assert result["mode"] == "working_capital_optimisation"
    assert result["verdict"] == "optimisation_available"
    assert "total_saving_cents" not in result  # no cross-currency sum
    by_currency = result["by_currency"]
    assert isinstance(by_currency, dict)
    assert list(by_currency) == ["EUR", "GBP", "USD"]

    usd = by_currency["USD"]
    assert usd["payable_saving_cents"] == 13_556
    assert usd["sale_saving_cents"] == 40_164
    assert usd["total_saving_cents"] == 53_720
    assert (usd["capture_count"], usd["lc_count"]) == (1, 1)
    assert usd["early_cash_out_cents"] == 980_000
    assert usd["discount_captured_cents"] == 20_000
    assert usd["early_financing_cents"] == 6_444
    assert usd["lc_fees_cents"] == 21_000
    # 980,000 x 20d + 2,000,000 x 55d over 2,980,000 accelerated cents.
    assert usd["cent_days_accelerated"] == 129_600_000
    assert usd["weighted_days_accelerated"] == "43.49"

    eur = by_currency["EUR"]
    assert eur["total_saving_cents"] == 0
    assert (eur["pay_net_count"], eur["open_account_count"]) == (1, 1)
    assert eur["weighted_days_accelerated"] is None

    gbp = by_currency["GBP"]
    assert gbp["total_saving_cents"] == 4_540
    assert gbp["stretch_count"] == 1
    assert gbp["cash_deferred_cents"] == 730_000
    assert gbp["cent_days_deferred"] == 21_900_000


def test_ties_half_up_and_already_optimal() -> None:
    tied = payment_timing(
        invoice_cents=100_000,
        currency="USD",
        discount_bp=0,
        discount_days=10,
        net_days=30,
        annual_borrowing_bp=0,
    )
    assert tied["recommendation"] == "pay_net"  # least disruptive wins
    assert tied["tied_options"] == ["pay_net", "capture_discount"]
    assert tied["saving_vs_net_cents"] == 0

    # 100,050 x 1% = 1,000.5 rounds half-up to 1,001, never half-even.
    half = payment_timing(
        invoice_cents=100_050,
        currency="USD",
        discount_bp=100,
        discount_days=10,
        net_days=30,
        annual_borrowing_bp=0,
    )
    capture = half["capture"]
    assert isinstance(capture, dict)
    assert capture["discount_cents"] == 1_001
    assert capture["paid_cents"] == 99_049

    optimal = working_capital_optimisation(payables=[PAYABLES[1]], sales=[SALES[1]])
    assert optimal["verdict"] == "already_optimal"


@pytest.mark.parametrize(
    "call",
    [
        lambda: payment_timing(**{**_terms(PAYABLES, "fabric-usd"), "currency": "JPY"}),
        lambda: payment_timing(**{**_terms(PAYABLES, "fabric-usd"), "net_days": 10}),
        lambda: payment_timing(**{**_terms(PAYABLES, "fabric-usd"), "discount_bp": 10_000}),
        lambda: payment_timing(**{**_terms(PAYABLES, "fabric-usd"), "stretch_days": 10}),
        lambda: lc_vs_open_account(**{**_terms(SALES, "buyer-usd"), "open_default_bp": -1}),
        lambda: working_capital_optimisation(),
        lambda: working_capital_optimisation(payables=[PAYABLES[0], PAYABLES[0]]),
        lambda: working_capital_optimisation(payables=[{**PAYABLES[0], "bogus": 1}]),
        lambda: working_capital_optimisation(
            payables=[{k: v for k, v in PAYABLES[0].items() if k != "net_days"}]
        ),
    ],
)
def test_refusals_are_typed(call: object) -> None:
    with pytest.raises(StitchError) as caught:
        call()  # type: ignore[operator]
    assert caught.value.code == "out_of_range"
    assert caught.value.exit_code == 2


def test_bool_cents_refuse_as_bad_integer() -> None:
    with pytest.raises(StitchError) as caught:
        payment_timing(**{**_terms(PAYABLES, "fabric-usd"), "invoice_cents": True})
    assert caught.value.code == "bad_integer"
    assert caught.value.exit_code == 2


def test_cli_leaf_unchanged_and_mode_writes_nothing(factory: Cli) -> None:
    # Existing leaf, unchanged: the mode deepens it, never replaces it.
    base = factory.ok(
        "calc run",
        name="early-payment-discount",
        params="invoice=100000.00,discount_bp=200,days_early=20,annual_rate_bp=1200",
    )
    assert base["discount_cents"] == 200_000
    assert base["verdict"] == "discount_worth_taking"
    assert "by_currency" not in base

    def counts() -> tuple[int, int]:
        with sqlite3.connect(factory.db_path) as conn:
            buyers = conn.execute("SELECT COUNT(*) FROM buyers").fetchone()[0]
            invoices = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
        return int(buyers), int(invoices)

    before = counts()
    result = working_capital_optimisation(payables=PAYABLES, sales=SALES)
    assert result["verdict"] == "optimisation_available"
    assert counts() == before
