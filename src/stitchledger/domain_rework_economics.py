"""Rework economics board: backlog cost against repair capacity.

Defect trend and inspector calibration read quality signals;
rework economics prices the backlog those signals create --
repair minutes, labour cost and scrap comparison for the open
rework queue."""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int


def rework_economics_board(
    session: Session,
    *,
    as_of: date,
    rework_cents_per_piece: int,
    scrap_cents_per_piece: int,
    daily_capacity_pieces: int = 100,
) -> BoardResult:
    """Open rework queue by defect code: cost, scrap alternative, clearance.

    Codes clear oldest-first at the stated daily capacity, so each
    row states the day its pieces finish if nothing new arrives.
    Rework cost is compared with scrapping the same pieces at the
    stated garment value, code by code and in total.
    """
    rework_rate = v.require_range(
        v.parse_int(rework_cents_per_piece, "rework_cents_per_piece"),
        "rework_cents_per_piece",
        0,
        10_000_000,
    )
    scrap_rate = v.require_range(
        v.parse_int(scrap_cents_per_piece, "scrap_cents_per_piece"),
        "scrap_cents_per_piece",
        0,
        10_000_000,
    )
    rework_economics_capacity = v.require_range(
        v.parse_int(daily_capacity_pieces, "daily_capacity_pieces"),
        "daily_capacity_pieces",
        1,
        10_000_000,
    )
    rework_economics_rows = session.fetchall(
        "SELECT defect_code, COUNT(*) AS orders, SUM(quantity) AS pieces,"
        " MIN(opened_date) AS oldest_opened, MAX(opened_date) AS newest_opened"
        " FROM rework_orders WHERE status IN ('open', 'in_progress')"
        " GROUP BY defect_code ORDER BY oldest_opened, defect_code",
        (),
    )
    rework_economics_entries: list[Payload] = []
    cumulative = 0
    for row in rework_economics_rows:
        rework_economics_pieces = row_int(row, "pieces")
        cumulative += rework_economics_pieces
        oldest = v.parse_date(row["oldest_opened"], "opened_date")
        clear_days = -(-cumulative // rework_economics_capacity)
        rework_economics_entries.append(
            {
                "defect_code": row["defect_code"],
                "orders": row_int(row, "orders"),
                "pieces": rework_economics_pieces,
                "oldest_opened": row["oldest_opened"],
                "newest_opened": row["newest_opened"],
                "oldest_age_days": max((as_of - oldest).days, 0),
                "rework_cost_cents": rework_economics_pieces * rework_rate,
                "scrap_cost_cents": rework_economics_pieces * scrap_rate,
                "saving_vs_scrap_cents": rework_economics_pieces * (scrap_rate - rework_rate),
                "cumulative_pieces": cumulative,
                "clear_by_day": clear_days,
                "clear_by_date": (as_of + timedelta(days=clear_days)).isoformat(),
            }
        )
    total_pieces = cumulative
    total_rework = total_pieces * rework_rate
    total_scrap = total_pieces * scrap_rate
    clear_days = -(-total_pieces // rework_economics_capacity) if total_pieces else 0
    if not total_pieces:
        rework_economics_verdict = "queue_clear"
    elif clear_days > 7:
        rework_economics_verdict = "backlog_exceeds_week"
    elif scrap_rate < rework_rate:
        rework_economics_verdict = "scrap_cheaper"
    else:
        rework_economics_verdict = "rework_cheaper_than_scrap"
    return (
        as_of,
        rework_economics_entries,
        rework_economics_verdict,
        {
            "rework_cents_per_piece": rework_rate,
            "scrap_cents_per_piece": scrap_rate,
            "daily_capacity_pieces": rework_economics_capacity,
            "open_pieces": total_pieces,
            "total_rework_cost_cents": total_rework,
            "total_scrap_cost_cents": total_scrap,
            "saving_vs_scrap_cents": total_scrap - total_rework,
            "days_to_clear": clear_days,
        },
    )
