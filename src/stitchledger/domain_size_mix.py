"""Order size-mix board: size concentration across the open book.

Matrix checks prove one order adds up; size mix proves the book
is sewable -- a book concentrated in one size starves grading,
cutting and packing balance even when every order is correct.
Share by size over open orders, with the largest share named.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int, row_text


def size_mix_board(session: Session, *, as_of: date) -> BoardResult:
    """Open-order pieces and share by size, largest share flagged.

    Closed and cancelled orders no longer load the factory and
    stay out; a single size over forty percent of open pieces is
    named concentrated rather than left as a cutting surprise.
    """
    mix_rows = session.fetchall(
        "SELECT pl.size, COUNT(DISTINCT pl.po_id) AS orders,"
        " SUM(pl.quantity) AS pieces"
        " FROM po_lines pl JOIN purchase_orders po ON po.id = pl.po_id"
        " WHERE po.status NOT IN ('closed', 'cancelled', 'shipped')"
        " GROUP BY pl.size ORDER BY pieces DESC, pl.size",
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
                "size": row_text(mix_row, "size"),
                "orders": row_int(mix_row, "orders"),
                "pieces": pieces,
                "share_pct": v.quantize(share),
                "state": "concentrated" if share > 40 else "balanced",
            }
        )
    return (
        as_of,
        mix_entries,
        ("mix_concentrated" if largest_share > 40 else "mix_balanced"),
        {
            "sizes": len(mix_entries),
            "open_pieces": total_pieces,
            "largest_share_pct": v.quantize(largest_share),
        },
    )
