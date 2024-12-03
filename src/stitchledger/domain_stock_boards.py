"""Stock and ageing boards: shade lots, trim cover, bundles, samples.

Fabric shade fragmentation and trim cover decide whether cutting can
start; bundle and sample ageing decide whether work already started
is moving. Each board states its age basis rather than inventing
timestamps the ledgers do not carry.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.render import Payload
from stitchledger.store import Session, row_int, row_text


def shade_lot_fragmentation(session: Session, *, as_of: date) -> Payload:
    """Shade lots split across small inspected remainders, by fabric.

    Many small lots of one fabric cannot sew one order without shade
    breaks; fragmentation counts lots under a usable lay length and
    the metres stranded in them, against total inspected metres.
    """
    fragmentation_rows = session.fetchall(
        "SELECT fabric_code, colour, COUNT(*) AS lots,"
        " SUM(CAST(inspected_m AS REAL)) AS inspected_m,"
        " SUM(CASE WHEN CAST(inspected_m AS REAL) < 100 THEN 1 ELSE 0 END) AS small_lots,"
        " SUM(CASE WHEN CAST(inspected_m AS REAL) < 100"
        "     THEN CAST(inspected_m AS REAL) ELSE 0 END) AS stranded_m,"
        " MAX(CAST(inspected_m AS REAL)) AS largest_lot_m"
        " FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted')"
        " AND CAST(inspected_m AS REAL) > 0"
        " GROUP BY fabric_code, colour, shade_lot"
        " ORDER BY fabric_code, colour, shade_lot",
        (),
    )
    by_fabric: dict[tuple[str, str], dict[str, Decimal]] = {}
    for fragmentation_row in fragmentation_rows:
        key = (row_text(fragmentation_row, "fabric_code"), row_text(fragmentation_row, "colour"))
        bucket = by_fabric.setdefault(
            key,
            {
                "lots": Decimal(0),
                "inspected": Decimal(0),
                "small": Decimal(0),
                "stranded": Decimal(0),
            },
        )
        bucket["lots"] += 1
        bucket["inspected"] += Decimal(str(fragmentation_row["inspected_m"] or 0))
        bucket["small"] += row_int(fragmentation_row, "small_lots")
        bucket["stranded"] += Decimal(str(fragmentation_row["stranded_m"] or 0))
    fragmentation_entries: list[Payload] = []
    for (fabric_code, colour), bucket in sorted(by_fabric.items()):
        fragmentation_entries.append(
            {
                "fabric_code": fabric_code,
                "colour": colour,
                "shade_lots": int(bucket["lots"]),
                "inspected_m": v.quantize(bucket["inspected"], "0.001"),
                "small_lots": int(bucket["small"]),
                "stranded_m": v.quantize(bucket["stranded"], "0.001"),
                "stranded_pct": v.quantize(bucket["stranded"] * 100 / bucket["inspected"])
                if bucket["inspected"]
                else None,
                "state": "fragmented" if bucket["small"] >= 3 else "consolidated",
            }
        )
    fragmented = sum(
        1 for shade_lot_entry in fragmentation_entries if shade_lot_entry["state"] == "fragmented"
    )
    return {
        "as_of": as_of.isoformat(),
        "fabric_colours": len(fragmentation_entries),
        "fragmented": fragmented,
        "rows": fragmentation_entries,
        "verdict": "shade_fragmented" if fragmented else "shade_consolidated",
    }


def trim_cover_days(session: Session, *, as_of: date, daily_pieces: int = 1000) -> Payload:
    """Trim stock cover in days at a stated daily piece rate.

    Labels, buttons and thread stop sewing as surely as fabric;
    cover divides on-hand quantity by daily consumption per piece
    from the BOM, naming items under seven days before they halt a
    line mid-order.
    """
    if daily_pieces <= 0:
        raise unusable("out_of_range", "daily_pieces must be positive", field="daily_pieces")
    trim_rows = session.fetchall(
        "SELECT ts.item_code, SUM(ts.quantity) AS on_hand, ts.unit,"
        " (SELECT MAX(CAST(b.consumption AS REAL)) FROM bom_lines b"
        "   WHERE b.item_code = ts.item_code AND b.item_kind = 'trim') AS per_piece"
        " FROM trim_stock ts WHERE ts.status != 'exhausted'"
        " GROUP BY ts.item_code, ts.unit ORDER BY ts.item_code",
        (),
    )
    trim_entries: list[Payload] = []
    for trim_row in trim_rows:
        on_hand = row_int(trim_row, "on_hand")
        per_piece = Decimal(str(trim_row["per_piece"])) if trim_row["per_piece"] else None
        trim_cover_value = (
            Decimal(on_hand) / (per_piece * daily_pieces) if per_piece and per_piece > 0 else None
        )
        trim_entries.append(
            {
                "item_code": trim_row["item_code"],
                "on_hand": on_hand,
                "unit": trim_row["unit"],
                "consumption_per_piece": v.quantize(per_piece, "0.0001") if per_piece else None,
                "cover_days": v.quantize(trim_cover_value)
                if trim_cover_value is not None
                else None,
                "state": "no_bom_rate"
                if trim_cover_value is None
                else "cover_low"
                if trim_cover_value < 7
                else "cover_ok",
            }
        )
    low = sum(1 for trim_cover_entry in trim_entries if trim_cover_entry["state"] == "cover_low")
    return {
        "as_of": as_of.isoformat(),
        "daily_pieces": daily_pieces,
        "trim_items": len(trim_entries),
        "cover_low": low,
        "rows": trim_entries,
        "verdict": "trim_cover_low" if low else "trim_cover_ok",
    }


def bundle_ageing_board(session: Session, *, as_of: date) -> Payload:
    """Open bundles by stage with pieces waiting over fourteen days.

    Bundle age is measured from creation because bundles carry no
    stage-entry timestamp; the board states that basis instead of
    inventing precision, and flags stages holding aged work.
    """
    bundle_rows = session.fetchall(
        "SELECT stage, COUNT(*) AS bundles, SUM(quantity) AS pieces,"
        " SUM(CASE WHEN julianday(?) - julianday(substr(created_at, 1, 10)) > 14"
        "     THEN quantity ELSE 0 END) AS aged_pieces,"
        " MIN(substr(created_at, 1, 10)) AS oldest_created"
        " FROM bundles WHERE status = 'open'"
        " GROUP BY stage ORDER BY pieces DESC, stage",
        (as_of.isoformat(),),
    )
    bundle_entries: list[Payload] = []
    for bundle_row in bundle_rows:
        aged = row_int(bundle_row, "aged_pieces")
        bundle_entries.append(
            {
                "stage": bundle_row["stage"],
                "bundles": row_int(bundle_row, "bundles"),
                "pieces": row_int(bundle_row, "pieces"),
                "aged_pieces": aged,
                "oldest_created": bundle_row["oldest_created"],
                "state": "aged_present" if aged else "moving",
            }
        )
    aged_total = sum(
        int(str(bundle_ageing_entry["aged_pieces"])) for bundle_ageing_entry in bundle_entries
    )
    return {
        "as_of": as_of.isoformat(),
        "stages": len(bundle_entries),
        "aged_pieces": aged_total,
        "rows": bundle_entries,
        "verdict": "bundles_aged" if aged_total else "bundles_moving",
    }


def sample_ageing_board(session: Session, *, as_of: date) -> Payload:
    """Samples awaiting buyer decision, aged against their due dates.

    A sample past due blocks PP approval and therefore cutting; the
    board groups sent samples by kind with overdue counts and the
    oldest due date, so merchandising chases the right buyer first.
    """
    sample_rows = session.fetchall(
        "SELECT kind, COUNT(*) AS awaiting,"
        " SUM(CASE WHEN due_date < ? THEN 1 ELSE 0 END) AS overdue,"
        " MIN(due_date) AS oldest_due, MAX(round_no) AS highest_round"
        " FROM samples WHERE status = 'sent'"
        " GROUP BY kind ORDER BY overdue DESC, kind",
        (as_of.isoformat(),),
    )
    sample_entries: list[Payload] = []
    for sample_row in sample_rows:
        overdue = row_int(sample_row, "overdue")
        sample_entries.append(
            {
                "kind": sample_row["kind"],
                "awaiting": row_int(sample_row, "awaiting"),
                "overdue": overdue,
                "oldest_due": sample_row["oldest_due"],
                "highest_round": row_int(sample_row, "highest_round"),
                "state": "overdue_present" if overdue else "within_due",
            }
        )
    overdue_total = sum(
        int(str(sample_ageing_entry["overdue"])) for sample_ageing_entry in sample_entries
    )
    return {
        "as_of": as_of.isoformat(),
        "sample_kinds": len(sample_entries),
        "overdue": overdue_total,
        "rows": sample_entries,
        "verdict": "samples_overdue" if overdue_total else "samples_current",
    }
