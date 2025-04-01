"""Cut-plan efficiency board: marker efficiency distribution by status.

One marker plan states its own efficiency; the board states the
distribution -- how many plans sit under the efficiency floor and
how many planned pieces they carry, which is fabric money left in
the marker room every week it goes unexamined.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int, row_text


def cut_efficiency_board(session: Session, *, as_of: date) -> BoardResult:
    """Cut plans, planned pieces and efficiency spread by status.

    Cancelled plans never cut and stay out; a status group whose
    mean efficiency sits under eighty percent is named wasteful
    rather than hidden inside a factory average.
    """
    efficiency_rows = session.fetchall(
        "SELECT status, COUNT(*) AS plans, SUM(planned_qty) AS planned_pieces,"
        " MIN(efficiency_bp) AS min_bp, MAX(efficiency_bp) AS max_bp,"
        " CAST(AVG(efficiency_bp) AS INTEGER) AS mean_bp,"
        " SUM(CASE WHEN efficiency_bp < 8000 THEN 1 ELSE 0 END) AS below_floor"
        " FROM cut_plans WHERE status != 'cancelled'"
        " GROUP BY status ORDER BY mean_bp, status",
        (),
    )
    efficiency_entries: list[Payload] = []
    wasteful = 0
    total_plans = 0
    for efficiency_row in efficiency_rows:
        mean_bp = row_int(efficiency_row, "mean_bp")
        plans = row_int(efficiency_row, "plans")
        total_plans += plans
        state = "wasteful" if mean_bp < 8000 else "efficient"
        wasteful += state == "wasteful"
        efficiency_entries.append(
            {
                "status": row_text(efficiency_row, "status"),
                "plans": plans,
                "planned_pieces": row_int(efficiency_row, "planned_pieces"),
                "min_efficiency_bp": row_int(efficiency_row, "min_bp"),
                "max_efficiency_bp": row_int(efficiency_row, "max_bp"),
                "mean_efficiency_bp": mean_bp,
                "mean_efficiency_pct": v.quantize(Decimal(mean_bp) / 100),
                "below_floor": row_int(efficiency_row, "below_floor"),
                "state": state,
            }
        )
    return (
        as_of,
        efficiency_entries,
        ("markers_wasteful" if wasteful else "markers_efficient"),
        {
            "status_groups": len(efficiency_entries),
            "plans": total_plans,
            "wasteful_groups": wasteful,
        },
    )
