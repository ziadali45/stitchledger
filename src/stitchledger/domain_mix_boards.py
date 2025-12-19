"""Open-book mix boards: concentration by size and by category.

Matrix checks prove one order adds up; mix boards prove the book
is sewable and balanced -- a book concentrated in one size starves
grading, cutting and packing balance, and one category dominating
open pieces concentrates fabric, skills and buyer risk in a single
garment type. Both boards share one concentration mechanic; each
declares its grouping query, label, threshold and verdicts.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import board
from stitchledger.store import Session


@board(
    "SELECT pl.size, COUNT(DISTINCT pl.po_id) AS orders,"
    " SUM(pl.quantity) AS pieces"
    " FROM po_lines pl JOIN purchase_orders po ON po.id = pl.po_id"
    " WHERE po.status NOT IN ('closed', 'cancelled', 'shipped')"
    " GROUP BY pl.size ORDER BY pieces DESC, pl.size",
    "size; orders; pieces;"
    " _share=pieces * 100 / total_pieces if total_pieces else dec(0);"
    " share_pct=q(_share);"
    " state='concentrated' if _share > 40 else 'balanced'",
    "'mix_concentrated' if n_state('concentrated') else 'mix_balanced'",
    "sizes=len(entries); open_pieces=total('pieces');"
    " largest_share_pct=max(vals('share_pct')) if entries else q(dec(0))",
)
def size_mix_board(session: Session, *, as_of: date) -> None:
    """Open-order pieces and share by size, largest share flagged.

    Closed, cancelled and shipped orders no longer load the factory
    and stay out; a size over forty percent of open pieces is named
    concentrated rather than left as a cutting surprise.
    """


@board(
    "SELECT s.category, COUNT(DISTINCT s.id) AS styles,"
    " COUNT(po.id) AS orders, SUM(po.quantity) AS pieces,"
    " SUM(po.quantity * po.unit_price_cents) AS value_cents"
    " FROM styles s JOIN purchase_orders po ON po.style_id = s.id"
    " WHERE po.status NOT IN ('closed', 'cancelled', 'shipped')"
    " GROUP BY s.category ORDER BY pieces DESC, s.category",
    "category; styles; orders; pieces; value_cents;"
    " _share=pieces * 100 / total_pieces if total_pieces else dec(0);"
    " share_pct=q(_share);"
    " state='concentrated' if _share > 50 else 'balanced'",
    "'style_concentrated' if n_state('concentrated') else 'style_balanced'",
    "categories=len(entries); open_pieces=total('pieces');"
    " largest_share_pct=max(vals('share_pct')) if entries else q(dec(0))",
)
def style_mix_board(session: Session, *, as_of: date) -> None:
    """Open pieces, value and share by style category.

    One category dominating open pieces concentrates fabric, skills
    and buyer risk in a single garment type; a category over half
    the open book is named concentrated.
    """
