"""Shipment delay risk: carrier/route history and penalty exposure.

The booking cutoff board judges a booking against its cutoff, ETD
and the order ship date. It cannot judge arrival: no table stores
an actual arrival date, so a carrier's realised delay distribution
cannot be read back from booking rows without faking a signal.
Delay-risk mode therefore takes the history as a caller-stated
series -- actual minus promised ETA in days per past shipment on
the same carrier and method, negative when early -- and treats it
as the empirical distribution for this booking's arrival. Stored
bookings still supply the route context (how much same-carrier,
same-method work the factory has booked and its promised transit
spread) and the order's penalty clause, so the exposure beside the
distribution is the ledger's own clause, priced with the accrual
ledger's exact-cent arithmetic and cap. Nothing is written.
"""

from __future__ import annotations

import math
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, localcontext

from stitchledger import validate as v
from stitchledger.domain_booking_risk import booking_cutoff_board
from stitchledger.domain_penalty import DEFAULT_CAP_BP, accrual_amount
from stitchledger.errors import fail, not_found, out_of_range, refuse
from stitchledger.render import Payload
from stitchledger.store import Session, row_int, row_text

_MIN_OBSERVATIONS = 3
_MAX_OBSERVATIONS = 60
# A realised delay beyond half a year, or arrival two months early,
# is a data error on any garment lane, not a distribution tail.
_MIN_DELAY_DAYS = -60
_MAX_DELAY_DAYS = 180
_MAX_GRACE_DAYS = 90
# Verdict policy, stated once: more likely late than not is risk on
# its own, as is a p90 arrival over two penalty weeks late; a one-
# in-five late chance, or any p90 lateness, is watch. A single late
# observation in a long clean history stays on track, because the
# tail is already priced in the expected penalty beside the verdict.
_RISK_LATE_PCT = Decimal(50)
_RISK_P90_LATE_DAYS = 14
_WATCH_LATE_PCT = Decimal(20)


def _q4(value: Decimal) -> str:
    return str(v.quantize(value, "0.0001"))


def _q2(value: Decimal) -> str:
    return str(v.quantize(value))


def _pct(part: int, whole: int) -> Decimal:
    return Decimal(part * 100) / Decimal(whole)


def _parse_delays(raw: object) -> tuple[int, ...]:
    """One comma-separated delay history, in days against promised ETA."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        fail(
            "missing_series", "delay_days series is required in delay-risk mode", field="delay_days"
        )
    text = v.require_text(raw, "delay_days", max_len=2000)
    delays: list[int] = []
    for entry in text.split(","):
        if not entry.strip():
            fail("bad_series", "delay_days contains an empty observation", field="delay_days")
        delay = v.parse_int(entry.strip(), "delay_days")
        if not _MIN_DELAY_DAYS <= delay <= _MAX_DELAY_DAYS:
            raise out_of_range(
                f"delay_days values must be in {_MIN_DELAY_DAYS}..{_MAX_DELAY_DAYS}, got {delay}",
                field="delay_days",
            )
        delays.append(delay)
    if not _MIN_OBSERVATIONS <= len(delays) <= _MAX_OBSERVATIONS:
        raise out_of_range(
            f"delay_days needs {_MIN_OBSERVATIONS}..{_MAX_OBSERVATIONS} observations, "
            f"got {len(delays)}",
            field="delay_days",
        )
    return tuple(delays)


def _quantile(sorted_delays: tuple[int, ...], pct: int) -> int:
    """Nearest-rank quantile: the observation at ceil(pct/100 * n).

    No interpolation: with a handful of past shipments an invented
    fractional day between two observed delays would claim a
    precision the history does not carry, and the arrival date and
    penalty week at the quantile stay those of a real observation.
    """
    rank = max(1, math.ceil(pct * len(sorted_delays) / 100))
    return sorted_delays[rank - 1]


def _cap_bp(session: Session) -> int:
    raw = session.get_setting("penalty_cap_bp")
    return v.bp_range(raw, "penalty_cap_bp") if raw else DEFAULT_CAP_BP


def _booking(session: Session, code: str) -> dict[str, object]:
    row = session.fetchone(
        "SELECT bk.id AS id, bk.code AS code, bk.carrier AS carrier,"
        " bk.method AS method, bk.etd AS etd, bk.eta AS eta,"
        " bk.cutoff_date AS cutoff_date, bk.status AS status,"
        " po.code AS po, po.ship_date AS ship_date, po.quantity AS quantity,"
        " po.unit_price_cents AS unit_price_cents,"
        " po.penalty_bp_per_week AS penalty_bp_per_week,"
        " b.code AS buyer, b.currency AS currency"
        " FROM shipment_bookings bk"
        " JOIN purchase_orders po ON po.id = bk.po_id"
        " JOIN buyers b ON b.id = po.buyer_id"
        " WHERE bk.code = ?",
        (code,),
    )
    if row is None:
        raise not_found("shipment-booking", code)
    status = row_text(row, "status")
    if status == "cancelled":
        refuse("booking_cancelled", f"booking {code} is cancelled; it will not arrive")
    if status == "arrived":
        refuse("booking_arrived", f"booking {code} has arrived; arrival risk is settled")
    return row


def _route_history(session: Session, booking: dict[str, object]) -> Payload:
    """Stored same-carrier context: promised transit, not realised delay.

    Cancelled bookings never sailed, so they are counted apart and
    kept out of the transit spread; the subject booking is excluded
    so the history is other work, not itself.
    """
    row = session.fetch_aggregate(
        "SELECT"
        " SUM(CASE WHEN method = ? AND status != 'cancelled' THEN 1 ELSE 0 END)"
        "   AS same_route_bookings,"
        " SUM(CASE WHEN method = ? AND status = 'arrived' THEN 1 ELSE 0 END)"
        "   AS same_route_arrived,"
        " SUM(CASE WHEN method = ? AND status IN ('sailed', 'arrived') THEN 1 ELSE 0 END)"
        "   AS same_route_sailed,"
        " SUM(CASE WHEN method = ? AND status != 'cancelled'"
        "   THEN CAST(julianday(eta) - julianday(etd) AS INTEGER) ELSE 0 END)"
        "   AS transit_total_days,"
        " MIN(CASE WHEN method = ? AND status != 'cancelled'"
        "   THEN CAST(julianday(eta) - julianday(etd) AS INTEGER) END)"
        "   AS transit_min_days,"
        " MAX(CASE WHEN method = ? AND status != 'cancelled'"
        "   THEN CAST(julianday(eta) - julianday(etd) AS INTEGER) END)"
        "   AS transit_max_days,"
        " SUM(CASE WHEN status != 'cancelled' THEN 1 ELSE 0 END) AS carrier_bookings,"
        " SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) AS carrier_cancelled"
        " FROM shipment_bookings WHERE carrier = ? AND id != ?",
        (
            row_text(booking, "method"),
            row_text(booking, "method"),
            row_text(booking, "method"),
            row_text(booking, "method"),
            row_text(booking, "method"),
            row_text(booking, "method"),
            row_text(booking, "carrier"),
            row_int(booking, "id"),
        ),
    )
    same_route = row_int(row, "same_route_bookings") if row else 0
    transit_mean = (
        _q4(Decimal(row_int(row, "transit_total_days")) / Decimal(same_route))
        if row and same_route
        else None
    )
    return {
        "carrier": row_text(booking, "carrier"),
        "method": row_text(booking, "method"),
        "same_route_bookings": same_route,
        "same_route_arrived": row_int(row, "same_route_arrived") if row else 0,
        "same_route_sailed": row_int(row, "same_route_sailed") if row else 0,
        "same_route_transit_days_mean": transit_mean,
        "same_route_transit_days_min": (
            row_int(row, "transit_min_days") if row and same_route else None
        ),
        "same_route_transit_days_max": (
            row_int(row, "transit_max_days") if row and same_route else None
        ),
        "carrier_bookings": row_int(row, "carrier_bookings") if row else 0,
        "carrier_cancelled": row_int(row, "carrier_cancelled") if row else 0,
    }


def booking_cutoff_delay_risk(
    session: Session,
    *,
    as_of: date,
    horizon_days: int = 14,
    mode: str = "cutoff",
    booking: str = "",
    delay_days: str = "",
    grace_days: int = 0,
    required_date: str = "",
) -> Payload:
    """Active bookings against cutoff, or one booking's arrival risk.

    ``mode=cutoff`` (default) is the stored cutoff board, unchanged.
    ``mode=delay-risk`` prices one booking's arrival from a
    caller-stated ``delay_days`` history (actual minus promised ETA
    in days, comma-separated, negative when early; a series starting
    early needs the ``--delay-days=-3,0,...`` form) for its carrier
    and method: the empirical arrival distribution, the chance of
    arriving past ``required_date`` (default the booking ETA) plus
    ``grace_days``, and the late-penalty exposure of each outcome
    under the order's clause and the factory cap, in exact cents.
    """
    chosen = v.require_choice(mode, "mode", ("cutoff", "delay-risk"))
    if chosen == "cutoff":
        # Delay inputs without delay-risk mode would otherwise be
        # silently ignored; refuse so the caller sees the mismatch.
        supplied = [
            name
            for name, raw in (
                ("booking", booking),
                ("delay_days", delay_days),
                ("required_date", required_date),
            )
            if str(raw).strip()
        ]
        if supplied or grace_days != 0:
            fail(
                "delay_requires_mode",
                "booking, delay_days, grace_days and required_date need mode=delay-risk",
                fields=supplied,
            )
        return booking_cutoff_board(session, as_of=as_of, horizon_days=horizon_days)

    if horizon_days != 14:
        fail(
            "horizon_requires_cutoff_mode",
            "horizon_days belongs to the cutoff board, not delay-risk mode",
            field="horizon_days",
        )
    grace = v.require_range(v.parse_int(grace_days, "grace_days"), "grace_days", 0, _MAX_GRACE_DAYS)
    delays = _parse_delays(delay_days)
    row = _booking(session, v.require_code(booking, "booking"))
    eta = v.parse_date(row_text(row, "eta"), "eta")
    required = v.parse_date(required_date, "required_date") if str(required_date).strip() else eta
    order_value = row_int(row, "quantity") * row_int(row, "unit_price_cents")
    penalty_bp = row_int(row, "penalty_bp_per_week")
    cap_bp = _cap_bp(session)
    # The cap alone, through the accrual path itself so its rounding
    # can never drift from the ledger's: one week at the cap rate.
    cap_cents = accrual_amount(order_value, cap_bp, 1, cap_bp)

    ordered = tuple(sorted(delays))
    n = len(ordered)
    deadline = required + timedelta(days=grace)

    def late_days(delay: int) -> int:
        return max(0, (eta + timedelta(days=delay) - deadline).days)

    def penalty_cents(delay: int) -> int:
        weeks = math.ceil(late_days(delay) / 7)
        return accrual_amount(order_value, penalty_bp, weeks, cap_bp)

    rows: list[Payload] = []
    cumulative = 0
    for delay, count in sorted(Counter(delays).items()):
        cumulative += count
        rows.append(
            {
                "delay_days": delay,
                "count": count,
                "probability_pct": _q4(_pct(count, n)),
                "cumulative_pct": _q4(_pct(cumulative, n)),
                "arrival_date": (eta + timedelta(days=delay)).isoformat(),
                "late_days": late_days(delay),
                "late_weeks": math.ceil(late_days(delay) / 7),
                "penalty_cents": penalty_cents(delay),
            }
        )

    late_count = sum(1 for delay in delays if late_days(delay) > 0)
    late_pct = _pct(late_count, n)
    total_penalty = sum(penalty_cents(delay) for delay in delays)
    capped_count = sum(1 for delay in delays if penalty_cents(delay) >= cap_cents > 0)
    with localcontext() as ctx:
        ctx.prec = 50
        mean = Decimal(sum(delays)) / Decimal(n)
        variance = sum((Decimal(delay) - mean) ** 2 for delay in delays) / Decimal(n)
        stddev = variance.sqrt()
        expected_late = Decimal(sum(late_days(delay) for delay in delays)) / Decimal(n)
        expected_penalty = Decimal(total_penalty) / Decimal(n)

    quantiles = {pct: _quantile(ordered, pct) for pct in (50, 80, 90)}
    if late_pct >= _RISK_LATE_PCT or late_days(quantiles[90]) > _RISK_P90_LATE_DAYS:
        verdict = "delay_risk"
    elif late_pct >= _WATCH_LATE_PCT or late_days(quantiles[90]) > 0:
        verdict = "delay_watch"
    else:
        verdict = "on_track"

    return {
        "mode": "delay-risk",
        "verdict": verdict,
        "as_of": as_of.isoformat(),
        "booking": row_text(row, "code"),
        "po": row_text(row, "po"),
        "buyer": row_text(row, "buyer"),
        "currency": row_text(row, "currency"),
        "carrier": row_text(row, "carrier"),
        "method": row_text(row, "method"),
        "status": row_text(row, "status"),
        "cutoff_date": row_text(row, "cutoff_date"),
        "etd": row_text(row, "etd"),
        "eta": eta.isoformat(),
        "ship_date": row_text(row, "ship_date"),
        "transit_days": (eta - v.parse_date(row_text(row, "etd"), "etd")).days,
        "required_date": required.isoformat(),
        "required_date_source": "stated" if str(required_date).strip() else "eta",
        "grace_days": grace,
        "route_history": _route_history(session, row),
        "history_source": "caller_stated",
        "observations": n,
        "delay_days": list(delays),
        "mean_delay_days": _q4(mean),
        "stddev_delay_days": _q4(stddev),
        "min_delay_days": ordered[0],
        "max_delay_days": ordered[-1],
        "median_delay_days": quantiles[50],
        "p80_delay_days": quantiles[80],
        "p90_delay_days": quantiles[90],
        "expected_arrival_p50": (eta + timedelta(days=quantiles[50])).isoformat(),
        "expected_arrival_p80": (eta + timedelta(days=quantiles[80])).isoformat(),
        "expected_arrival_p90": (eta + timedelta(days=quantiles[90])).isoformat(),
        "earliest_arrival": (eta + timedelta(days=ordered[0])).isoformat(),
        "latest_arrival": (eta + timedelta(days=ordered[-1])).isoformat(),
        "on_time_pct": _q4(_pct(n - late_count, n)),
        "late_pct": _q4(late_pct),
        "expected_late_days": _q4(expected_late),
        "order_value_cents": order_value,
        "penalty_bp_per_week": penalty_bp,
        "no_penalty_clause": penalty_bp == 0,
        "penalty_cap_bp": cap_bp,
        "penalty_cap_cents": cap_cents,
        "expected_penalty_cents": _q2(expected_penalty),
        "total_penalty_cents_over_history": total_penalty,
        "worst_penalty_cents": penalty_cents(ordered[-1]),
        "worst_penalty_amount": v.format_money(penalty_cents(ordered[-1])),
        "p90_penalty_cents": penalty_cents(quantiles[90]),
        "cap_binding_pct": _q4(_pct(capped_count, n)),
        "rows": rows,
    }
