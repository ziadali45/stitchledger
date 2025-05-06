"""AQL pass-rate board: inspection outcomes by kind.

Inspection backlog counts waiting work; pass rate counts decided
work -- accept share by kind, with sample coverage, so a kind
that keeps failing is a process signal rather than inspector
strictness argued from anecdotes.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def aql_pass_rate_board(session: Session, *, as_of: date) -> BoardResult:
    """Decided inspections, accept share and defects by kind.

    Pending inspections are not outcomes and stay out of the
    rate; a kind accepting under ninety percent of decided lots
    is named failing rather than averaged into the factory rate.
    """
    pass_rows = session.fetchall(
        "SELECT kind, COUNT(*) AS decided,"
        " SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted,"
        " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected,"
        " SUM(lot_size) AS lot_pieces, SUM(sample_size) AS sampled,"
        " SUM(defects_found) AS defects"
        " FROM inspections WHERE result IN ('accept', 'reject')"
        " GROUP BY kind ORDER BY kind",
        (),
    )
    pass_entries: list[Payload] = []
    failing = 0
    total_decided = 0
    for pass_row in pass_rows:
        decided = row_int(pass_row, "decided")
        accepted = row_int(pass_row, "accepted")
        total_decided += decided
        accept_share = Decimal(accepted) * 100 / decided if decided else Decimal(0)
        state = "failing" if accept_share < 90 else "passing"
        failing += state == "failing"
        pass_entries.append(
            {
                "kind": row_text(pass_row, "kind"),
                "decided": decided,
                "accepted": accepted,
                "rejected": row_int(pass_row, "rejected"),
                "accept_pct": v.quantize(accept_share),
                "lot_pieces": row_int(pass_row, "lot_pieces"),
                "sampled": row_int(pass_row, "sampled"),
                "defects": row_int(pass_row, "defects"),
                "state": state,
            }
        )
    return board_payload(
        as_of,
        pass_entries,
        "aql_failing" if failing else "aql_passing",
        kinds=len(pass_entries),
        decided=total_decided,
        failing_kinds=failing,
    )
