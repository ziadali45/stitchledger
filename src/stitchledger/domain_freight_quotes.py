"""Freight quote board: quoted lanes against shipment demand.

LC exposure and certificate risk read trade instruments;
freight quotes price the lanes those instruments move on --
quote ageing, lane concentration and expiring rates."""

from __future__ import annotations

from datetime import date

from stitchledger.domain_trade_risk import horizon_date
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int


def freight_quote_board(session: Session, *, as_of: date, horizon_days: int = 14) -> BoardResult:
    """Freight quote freshness and rate spread by lane.

    A quote still marked active whose validity has passed is stale
    paper: booking against it invites a requote at the cutoff. Lanes
    group origin, destination and method, with the rate spread and
    fastest transit a planner can actually choose between.
    """
    horizon = horizon_date(as_of, horizon_days)
    day = as_of.isoformat()
    freight_quote_rows = session.fetchall(
        "SELECT origin, destination, method, COUNT(*) AS quotes,"
        " COUNT(DISTINCT carrier) AS carriers,"
        " SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active,"
        " SUM(CASE WHEN status = 'active' AND valid_until < ? THEN 1 ELSE 0 END)"
        "   AS stale,"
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
        " GROUP BY origin, destination, method"
        " ORDER BY origin, destination, method",
        (day, day, horizon.isoformat(), day, day, day),
    )
    freight_quote_entries: list[Payload] = []
    for row in freight_quote_rows:
        if row_int(row, "stale"):
            freight_quote_state = "stale_present"
        elif row_int(row, "expiring_soon"):
            freight_quote_state = "expiring_soon"
        elif row["min_live_rate_cents"] is not None:
            freight_quote_state = "current"
        else:
            freight_quote_state = "no_live_quote"
        freight_quote_entries.append(
            {
                "origin": row["origin"],
                "destination": row["destination"],
                "method": row["method"],
                "quotes": row_int(row, "quotes"),
                "carriers": row_int(row, "carriers"),
                "active": row_int(row, "active"),
                "stale": row_int(row, "stale"),
                "expiring_soon": row_int(row, "expiring_soon"),
                "expired": row_int(row, "expired"),
                "min_live_rate_cents": row["min_live_rate_cents"],
                "max_live_rate_cents": row["max_live_rate_cents"],
                "fastest_live_transit_days": row["fastest_live_transit_days"],
                "state": freight_quote_state,
            }
        )
    stale_rows = session.fetchall(
        "SELECT code, carrier, origin, destination, method, valid_until"
        " FROM freight_quotes WHERE status = 'active' AND valid_until < ?"
        " ORDER BY valid_until, code",
        (day,),
    )
    states = {str(row["state"]) for row in freight_quote_entries}
    if "stale_present" in states:
        freight_quote_verdict = "stale_quotes_present"
    elif "no_live_quote" in states:
        freight_quote_verdict = "lane_without_live_quote"
    elif "expiring_soon" in states:
        freight_quote_verdict = "expiring_soon"
    elif freight_quote_entries:
        freight_quote_verdict = "quotes_current"
    else:
        freight_quote_verdict = "no_quotes"
    return freight_quote_verdict, {
        "as_of": day,
        "horizon_days": horizon_days,
        "lanes": len(freight_quote_entries),
        "stale_quotes": [dict(row) for row in stale_rows],
        "rows": freight_quote_entries,
    }
