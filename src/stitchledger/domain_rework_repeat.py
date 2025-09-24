"""Repeat rework board: defects that send the same bundles back twice.

Rework summary counts open pieces; repeat rework counts failure of
the fix itself -- bundles returning under the same defect code,
which is a process signal, not a volume signal. Repeat share by
defect decides where root-cause work belongs.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def rework_repeat_board(session: Session, *, as_of: date) -> BoardResult:
    """Rework orders, distinct bundles and repeat share by defect.

    Every rework order counts, open or closed, because a closed
    repeat is still evidence the first fix failed; a repeat share
    over twenty percent is named systemic.
    """
    repeat_rows = session.fetchall(
        "SELECT defect_code, COUNT(*) AS rework_orders,"
        " COUNT(DISTINCT bundle_id) AS bundles, SUM(quantity) AS pieces,"
        " SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_orders"
        " FROM rework_orders GROUP BY defect_code"
        " ORDER BY rework_orders DESC, defect_code",
        (),
    )
    repeat_entries: list[Payload] = []
    systemic = 0
    for repeat_row in repeat_rows:
        orders = row_int(repeat_row, "rework_orders")
        bundles = row_int(repeat_row, "bundles")
        repeats = orders - bundles
        repeat_share = Decimal(repeats) * 100 / orders if orders else Decimal(0)
        state = "systemic" if repeat_share > 20 else "isolated"
        systemic += state == "systemic"
        repeat_entries.append(
            {
                "defect_code": row_text(repeat_row, "defect_code"),
                "rework_orders": orders,
                "bundles": bundles,
                "repeat_orders": repeats,
                "repeat_share_pct": v.quantize(repeat_share),
                "pieces": row_int(repeat_row, "pieces"),
                "open_orders": row_int(repeat_row, "open_orders"),
                "state": state,
            }
        )
    return board_payload(
        as_of,
        repeat_entries,
        "rework_systemic" if systemic else "rework_isolated",
        defect_codes=len(repeat_entries),
        systemic_defects=systemic,
    )
