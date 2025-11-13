"""Cut-plan efficiency board: marker efficiency distribution by status.

One marker plan states its own efficiency; the board states the
distribution -- how many plans sit under the efficiency floor and
how many planned pieces they carry, which is fabric money left in
the marker room every week it goes unexamined.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def cut_efficiency_board(session: Session, *, as_of: date) -> BoardResult:
    """Cut plans, planned pieces and efficiency spread by status.

    Cancelled plans never cut and stay out; a status group whose
    mean efficiency sits under eighty percent is named wasteful
    rather than hidden inside a factory average.
    """
    return declared_board(
        session,
        as_of,
        "SELECT status, COUNT(*) AS plans, SUM(planned_qty) AS planned_pieces,"
        " MIN(efficiency_bp) AS min_bp, MAX(efficiency_bp) AS max_bp,"
        " CAST(AVG(efficiency_bp) AS INTEGER) AS mean_bp,"
        " SUM(CASE WHEN efficiency_bp < 8000 THEN 1 ELSE 0 END) AS below_floor"
        " FROM cut_plans WHERE status != 'cancelled'"
        " GROUP BY status ORDER BY mean_bp, status",
        (),
        "status=status; plans=plans; planned_pieces=planned_pieces;"
        " min_efficiency_bp=min_bp; max_efficiency_bp=max_bp;"
        " mean_efficiency_bp=mean_bp; mean_efficiency_pct=q(dec(mean_bp) / 100);"
        " below_floor=below_floor;"
        " state='wasteful' if mean_bp < 8000 else 'efficient'",
        "'markers_wasteful' if n_state('wasteful') else 'markers_efficient'",
        "status_groups=len(entries); plans=total('plans');"
        " wasteful_groups=n_state('wasteful')",
    )
