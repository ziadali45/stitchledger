"""Size-mix board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli


def test_size_mix_seeded_book(factory: Cli) -> None:
    # Seeded matrix S/M/L 250/500/250: M alone is half the book.
    board = factory.negative("planning size-mix", as_of="2026-03-20")
    assert board["open_pieces"] == 1000
    assert board["sizes"] == 3
    assert board["largest_share_pct"] == "50.00"
    shares = [float(row["share_pct"]) for row in board["rows"]]
    assert abs(sum(shares) - 100.0) < 0.1


def test_size_mix_concentrated_single_size(factory: Cli) -> None:
    factory.po_line(colour="black", size="XL", quantity=2000)
    board = factory.negative("planning size-mix", as_of="2026-03-20")
    assert board["verdict"] == "mix_concentrated"
    xl_row = next(row for row in board["rows"] if row["size"] == "XL")
    assert xl_row["state"] == "concentrated"
