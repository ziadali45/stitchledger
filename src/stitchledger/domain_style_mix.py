"""Style order-mix board: category concentration in the open book.

Size mix proves the book sewable by size; style mix proves it
balanced by category -- one category dominating open pieces
concentrates fabric, skills and buyer risk in a single garment
type. Share and value by category, largest named.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int, row_text


def style_mix_board(session: Session, *, as_of: date) -> BoardResult:
    """Open pieces, value and share by style category.

    Closed, cancelled and shipped orders no longer load the
    factory and stay out; a category over half of open pieces
    is named concentrated rather than discovered at cutting.
    """
    mix_rows = session.fetchall(
        "SELECT s.category, COUNT(DISTINCT s.id) AS styles,"
        " COUNT(po.id) AS orders, SUM(po.quantity) AS pieces,"
        " SUM(po.quantity * po.unit_price_cents) AS value_cents"
        " FROM styles s JOIN purchase_orders po ON po.style_id = s.id"
        " WHERE po.status NOT IN ('closed', 'cancelled', 'shipped')"
        " GROUP BY s.category ORDER BY pieces DESC, s.category",
        (),
    )
    total_pieces = sum(row_int(mix_row, "pieces") for mix_row in mix_rows)
    mix_entries: list[Payload] = []
    largest_share = Decimal(0)
    for mix_row in mix_rows:
        pieces = row_int(mix_row, "pieces")
        share = Decimal(pieces) * 100 / total_pieces if total_pieces else Decimal(0)
        largest_share = max(largest_share, share)
        mix_entries.append(
            {
                "category": row_text(mix_row, "category"),
                "styles": row_int(mix_row, "styles"),
                "orders": row_int(mix_row, "orders"),
                "pieces": pieces,
                "value_cents": row_int(mix_row, "value_cents"),
                "share_pct": v.quantize(share),
                "state": "concentrated" if share > 50 else "balanced",
            }
        )
    return (
        as_of,
        mix_entries,
        ("style_concentrated" if largest_share > 50 else "style_balanced"),
        {
            "categories": len(mix_entries),
            "open_pieces": total_pieces,
            "largest_share_pct": v.quantize(largest_share),
        },
    )
