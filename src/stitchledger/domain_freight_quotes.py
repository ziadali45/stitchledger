"""Freight quote board: quoted lanes against shipment demand.

LC exposure and certificate risk read trade instruments;
freight quotes price the lanes those instruments move on --
quote ageing, lane concentration and expiring rates."""

from __future__ import annotations

from datetime import date

from stitchledger.boards import board_row
from stitchledger.domain_trade_risk import horizon_date
from stitchledger.store import Session


def _freight_quote_derived(
    session: Session, *, as_of: date, horizon_days: int
) -> dict[str, object]:
    """Horizon date and the stale quotes the lane rows only count."""
    stale_rows = session.fetchall(
        "SELECT code, carrier, origin, destination, method, valid_until"
        " FROM freight_quotes WHERE status = 'active' AND valid_until < ?"
        " ORDER BY valid_until, code",
        (as_of.isoformat(),),
    )
    return {"horizon": horizon_date(as_of, horizon_days).isoformat(),
        "stale_quotes": [dict(row) for row in stale_rows]}


freight_quote_board = board_row(
    "freight_quote_board",
    "SELECT origin, destination, method, COUNT(*) AS quotes,"
    " COUNT(DISTINCT carrier) AS carriers,"
    " SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active,"
    " SUM(CASE WHEN status = 'active' AND valid_until < ? THEN 1 ELSE 0 END) AS stale,"
    " SUM(CASE WHEN status = 'active' AND valid_until >= ? AND valid_until <= ?"
    "   THEN 1 ELSE 0 END) AS expiring_soon,"
    " SUM(CASE WHEN status = 'expired' THEN 1 ELSE 0 END) AS expired,"
    " MIN(CASE WHEN status = 'active' AND valid_until >= ?"
    "   THEN rate_cents_per_cbm END) AS min_live_rate_cents,"
    " MAX(CASE WHEN status = 'active' AND valid_until >= ?"
    "   THEN rate_cents_per_cbm END) AS max_live_rate_cents,"
    " MIN(CASE WHEN status = 'active' AND valid_until >= ?"
    "   THEN transit_days END) AS fastest_live_transit_days"
    " FROM freight_quotes WHERE status != 'withdrawn'"
    " GROUP BY origin, destination, method ORDER BY origin, destination, method",
    "origin; destination; method; quotes; carriers; active; stale; expiring_soon; expired;"
    " min_live_rate_cents; max_live_rate_cents; fastest_live_transit_days;"
    " state='stale_present' if stale else 'expiring_soon' if expiring_soon"
    " else 'current' if min_live_rate_cents is not None else 'no_live_quote'",
    "'stale_quotes_present' if n_where('state', 'stale_present')"
    " else 'lane_without_live_quote' if n_where('state', 'no_live_quote')"
    " else 'expiring_soon' if n_where('state', 'expiring_soon')"
    " else 'quotes_current' if entries else 'no_quotes'",
    "horizon_days=horizon_days; lanes=len(entries); stale_quotes=stale_quotes",
    params=("as_of", "as_of", "horizon", "as_of", "as_of", "as_of"),
    board_params="horizon_days:int=14:0..365",
    derive_fn=_freight_quote_derived,
    doc="""Freight quote freshness and rate spread by lane.

    A quote still marked active whose validity has passed is stale
    paper: booking against it invites a requote at the cutoff. Lanes
    group origin, destination and method, with the rate spread and
    fastest transit a planner can actually choose between.
    """,
)
