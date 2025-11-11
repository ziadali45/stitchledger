"""AQL pass-rate board: inspection outcomes by kind.

Inspection backlog counts waiting work; pass rate counts decided
work -- accept share by kind, with sample coverage, so a kind
that keeps failing is a process signal rather than inspector
strictness argued from anecdotes.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def aql_pass_rate_board(session: Session, *, as_of: date) -> BoardResult:
    """Decided inspections, accept share and defects by kind.

    Pending inspections are not outcomes and stay out of the
    rate; a kind accepting under ninety percent of decided lots
    is named failing rather than averaged into the factory rate.
    """
    return declared_board(
        session,
        as_of,
        "SELECT kind, COUNT(*) AS decided,"
        " SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted,"
        " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected,"
        " SUM(lot_size) AS lot_pieces, SUM(sample_size) AS sampled,"
        " SUM(defects_found) AS defects"
        " FROM inspections WHERE result IN ('accept', 'reject')"
        " GROUP BY kind ORDER BY kind",
        (),
        "kind=kind; decided=decided; accepted=accepted; rejected=rejected;"
        " accept_pct=pct_of(accepted, decided); lot_pieces=lot_pieces;"
        " sampled=sampled; defects=defects;"
        " state='failing' if accepted * 100 < 90 * decided else 'passing'",
        "'aql_failing' if n_state('failing') else 'aql_passing'",
        "kinds=len(entries); decided=total('decided'); failing_kinds=n_state('failing')",
    )
