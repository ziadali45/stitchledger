"""Repeat rework board: defects that send the same bundles back twice.

Rework summary counts open pieces; repeat rework counts failure of
the fix itself -- bundles returning under the same defect code,
which is a process signal, not a volume signal. Repeat share by
defect decides where root-cause work belongs.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def rework_repeat_board(session: Session, *, as_of: date) -> BoardResult:
    """Rework orders, distinct bundles and repeat share by defect.

    Every rework order counts, open or closed, because a closed
    repeat is still evidence the first fix failed; a repeat share
    over twenty percent is named systemic.
    """
    return declared_board(
        session,
        as_of,
        "SELECT defect_code, COUNT(*) AS rework_orders,"
        " COUNT(DISTINCT bundle_id) AS bundles, SUM(quantity) AS pieces,"
        " SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_orders"
        " FROM rework_orders GROUP BY defect_code"
        " ORDER BY rework_orders DESC, defect_code",
        (),
        "defect_code=defect_code;rework_orders=rework_orders;bundles=bundles;"
        "repeat_orders=rework_orders - bundles;"
        "repeat_share_pct=pct_of(repeat_orders, rework_orders);pieces=pieces;"
        "open_orders=open_orders;"
        "state='systemic' if repeat_orders * 100 > 20 * rework_orders else 'isolated'",
        "'rework_systemic' if n_state('systemic') else 'rework_isolated'",
        "defect_codes=len(entries);systemic_defects=n_state('systemic')",
    )
