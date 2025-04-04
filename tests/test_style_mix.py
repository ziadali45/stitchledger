"""Style-mix board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli


def test_style_mix_seeded_single_category(factory: Cli) -> None:
    board = factory.negative("planning style-mix", as_of="2026-03-20")
    assert board["verdict"] == "style_concentrated"
    assert board["open_pieces"] == 1000
    (row,) = board["rows"]
    assert row["share_pct"] == "100.00"


def test_style_mix_balanced_second_category(factory: Cli) -> None:
    factory.style(code="ST-200", name="Tee", category="dress", smv_minutes="8")
    factory.purchase_order(
        code="PO-2",
        style_id="ST-200",
        quantity=1000,
        unit_price_cents="4.00",
        order_date="2026-01-05",
        ship_date="2026-04-01",
    )
    board = factory.ok("planning style-mix", as_of="2026-03-20")
    assert board["verdict"] == "style_balanced"
    assert board["categories"] == 2
