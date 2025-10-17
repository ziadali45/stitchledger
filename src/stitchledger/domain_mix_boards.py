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
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def _mix_board(
    session: Session,
    as_of: date,
    *,
    sql: str,
    label: str,
    extra_fields: tuple[str, ...],
    trailing_fields: tuple[str, ...] = (),
    threshold: int,
    concentrated: str,
    balanced: str,
    count_key: str,
) -> BoardResult:
    """Share of open pieces per group, largest share flagged.

    Closed, cancelled and shipped orders no longer load the factory
    and stay out; a group over the stated share of open pieces is
    named concentrated rather than left as a cutting surprise.
    """
    mix_rows = session.fetchall(sql, ())
    total_pieces = sum(row_int(mix_row, "pieces") for mix_row in mix_rows)
    mix_entries: list[Payload] = []
    largest_share = Decimal(0)
    for mix_row in mix_rows:
        pieces = row_int(mix_row, "pieces")
        share = Decimal(pieces) * 100 / total_pieces if total_pieces else Decimal(0)
        largest_share = max(largest_share, share)
        entry: Payload = {label: row_text(mix_row, label)}
        for field in extra_fields:
            entry[field] = row_int(mix_row, field)
        entry["pieces"] = pieces
        for field in trailing_fields:
            entry[field] = row_int(mix_row, field)
        entry.update(
            share_pct=v.quantize(share), state="concentrated" if share > threshold else "balanced"
        )
        mix_entries.append(entry)
    return board_payload(
        as_of,
        mix_entries,
        concentrated if largest_share > threshold else balanced,
        **{count_key: len(mix_entries)},
        open_pieces=total_pieces,
        largest_share_pct=v.quantize(largest_share),
    )


def size_mix_board(session: Session, *, as_of: date) -> BoardResult:
    """Open-order pieces and share by size, largest share flagged."""
    return _mix_board(
        session,
        as_of,
        sql=(
            "SELECT pl.size, COUNT(DISTINCT pl.po_id) AS orders,"
            " SUM(pl.quantity) AS pieces"
            " FROM po_lines pl JOIN purchase_orders po ON po.id = pl.po_id"
            " WHERE po.status NOT IN ('closed', 'cancelled', 'shipped')"
            " GROUP BY pl.size ORDER BY pieces DESC, pl.size"
        ),
        label="size",
        extra_fields=("orders",),
        threshold=40,
        concentrated="mix_concentrated",
        balanced="mix_balanced",
        count_key="sizes",
    )


def style_mix_board(session: Session, *, as_of: date) -> BoardResult:
    """Open pieces, value and share by style category."""
    return _mix_board(
        session,
        as_of,
        sql=(
            "SELECT s.category, COUNT(DISTINCT s.id) AS styles,"
            " COUNT(po.id) AS orders, SUM(po.quantity) AS pieces,"
            " SUM(po.quantity * po.unit_price_cents) AS value_cents"
            " FROM styles s JOIN purchase_orders po ON po.style_id = s.id"
            " WHERE po.status NOT IN ('closed', 'cancelled', 'shipped')"
            " GROUP BY s.category ORDER BY pieces DESC, s.category"
        ),
        label="category",
        extra_fields=("styles", "orders"),
        trailing_fields=("value_cents",),
        threshold=50,
        concentrated="style_concentrated",
        balanced="style_balanced",
        count_key="categories",
    )
