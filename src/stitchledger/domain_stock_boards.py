"""Stock and ageing boards: shade lots, trim cover, bundles, samples.

Fabric shade fragmentation and trim cover decide whether cutting can
start; bundle and sample ageing decide whether work already started
is moving. Each board states its age basis rather than inventing
timestamps the ledgers do not carry.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.errors import out_of_range
from stitchledger.render import BoardResult
from stitchledger.store import Session


def shade_lot_fragmentation(session: Session, *, as_of: date) -> BoardResult:
    """Shade lots split across small inspected remainders, by fabric.

    Many small lots of one fabric cannot sew one order without shade
    breaks; fragmentation counts lots under a usable lay length and
    the metres stranded in them, against total inspected metres.
    """
    return declared_board(
        session,
        as_of,
        "SELECT fabric_code, colour, COUNT(DISTINCT shade_lot) AS shade_lots,"
        " dec_sum(inspected_m) AS inspected_total,"
        " SUM(CASE WHEN inspected_m COLLATE DEC < '100' THEN 1 ELSE 0 END) AS small_lots,"
        " dec_sum(CASE WHEN inspected_m COLLATE DEC < '100'"
        "     THEN inspected_m ELSE '0' END) AS stranded_total"
        " FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted')"
        " AND inspected_m COLLATE DEC > '0'"
        " GROUP BY fabric_code, colour ORDER BY fabric_code, colour",
        (),
        "fabric_code; colour; shade_lots;"
        " inspected_m=q(dec(inspected_total), '0.001'); small_lots;"
        " stranded_m=q(dec(stranded_total), '0.001');"
        " stranded_pct=q(dec(stranded_total) * 100 / dec(inspected_total))"
        " if dec(inspected_total) else None;"
        " state='fragmented' if small_lots >= 3 else 'consolidated'",
        "'shade_fragmented' if n_state('fragmented') else 'shade_consolidated'",
        "fabric_colours=len(entries); fragmented=n_state('fragmented')",
    )


def trim_cover_days(session: Session, *, as_of: date, daily_pieces: int = 1000) -> BoardResult:
    """Trim stock cover in days at a stated daily piece rate.

    Labels, buttons and thread stop sewing as surely as fabric;
    cover divides on-hand quantity by daily consumption per piece
    from the BOM, naming items under seven days before they halt a
    line mid-order.
    """
    if daily_pieces <= 0:
        raise out_of_range("daily_pieces must be positive", field="daily_pieces")
    return declared_board(
        session,
        as_of,
        "SELECT ts.item_code, SUM(ts.quantity) AS on_hand, ts.unit,"
        " (SELECT dec_max(b.consumption) FROM bom_lines b"
        "   WHERE b.item_code = ts.item_code AND b.item_kind = 'trim') AS per_piece"
        " FROM trim_stock ts WHERE ts.status != 'exhausted'"
        " GROUP BY ts.item_code, ts.unit ORDER BY ts.item_code",
        (),
        "item_code; on_hand; unit;"
        " consumption_per_piece=q(dec(per_piece), '0.0001') if per_piece else None;"
        " _cover=on_hand / (dec(per_piece) * daily_pieces)"
        " if per_piece and dec(per_piece) > 0 else None;"
        " cover_days=q(_cover) if _cover is not None else None;"
        " state='no_bom_rate' if _cover is None"
        " else 'cover_low' if _cover < 7 else 'cover_ok'",
        "'trim_cover_low' if n_state('cover_low') else 'trim_cover_ok'",
        "daily_pieces=daily_pieces; trim_items=len(entries); cover_low=n_state('cover_low')",
        extra={"daily_pieces": daily_pieces},
    )


def bundle_ageing_board(session: Session, *, as_of: date) -> BoardResult:
    """Open bundles by stage with pieces waiting over fourteen days.

    Bundle age is measured from creation because bundles carry no
    stage-entry timestamp; the board states that basis instead of
    inventing precision, and flags stages holding aged work.
    """
    return declared_board(
        session,
        as_of,
        "SELECT stage, COUNT(*) AS bundles, SUM(quantity) AS pieces,"
        " SUM(CASE WHEN julianday(?) - julianday(substr(created_at, 1, 10)) > 14"
        "     THEN quantity ELSE 0 END) AS aged_pieces,"
        " MIN(substr(created_at, 1, 10)) AS oldest_created"
        " FROM bundles WHERE status = 'open'"
        " GROUP BY stage ORDER BY pieces DESC, stage",
        (as_of.isoformat(),),
        "stage; bundles; pieces; aged_pieces; oldest_created;"
        " state='aged_present' if aged_pieces else 'moving'",
        "'bundles_aged' if total('aged_pieces') else 'bundles_moving'",
        "stages=len(entries); aged_pieces=total('aged_pieces')",
    )


def sample_ageing_board(session: Session, *, as_of: date) -> BoardResult:
    """Samples awaiting buyer decision, aged against their due dates.

    A sample past due blocks PP approval and therefore cutting; the
    board groups sent samples by kind with overdue counts and the
    oldest due date, so merchandising chases the right buyer first.
    """
    return declared_board(
        session,
        as_of,
        "SELECT kind, COUNT(*) AS awaiting,"
        " SUM(CASE WHEN due_date < ? THEN 1 ELSE 0 END) AS overdue,"
        " MIN(due_date) AS oldest_due, MAX(round_no) AS highest_round"
        " FROM samples WHERE status = 'sent'"
        " GROUP BY kind ORDER BY overdue DESC, kind",
        (as_of.isoformat(),),
        "kind; awaiting; overdue; oldest_due; highest_round;"
        " state='overdue_present' if overdue else 'within_due'",
        "'samples_overdue' if total('overdue') else 'samples_current'",
        "sample_kinds=len(entries); overdue=total('overdue')",
    )
