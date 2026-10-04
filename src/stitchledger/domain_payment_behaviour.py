"""Buyer payment-behaviour scoring and DSO forecast, as a mode of
an existing leaf.

This is the ``--behaviour-forecast-days`` mode of ``buyer
payment-profile``, not a new command.  Without it the leaf answers
exactly as before (ageing buckets, weighted days overdue, debit-note
recovery); with it the leaf scores how this buyer actually pays and
forecasts when the money now outstanding should land, so credit
control can tell a slow-but-steady buyer from one drifting into
default before the ageing buckets alone would say so.

Semantics, stated once so every figure reconciles:

* Point in time and currency: invoices count when issued on or
  before ``--as-of`` and not void; future and void invoices are
  counted as excluded.  Every cent is the buyer's own currency,
  named in the payload; no other currency ever enters a total.
  No payment dates are stored, so ``paid_cents`` is the amount
  recorded to date against each counted invoice -- the score reads
  the book as it stands at the stated date, it does not pretend to
  replay when each payment arrived.
* Behaviour score, 100 is exemplary, deductions stated beside it:
  overdue share of outstanding (30), matured collection shortfall
  -- paid over invoiced for invoices already due (25), overdue
  severity -- cents-weighted days overdue on the overdue balance,
  capped at 90 days (20), untouched overdue share -- overdue cents
  on invoices with nothing paid at all (15), and terms stretch --
  invoiced cents issued on terms longer than the buyer's agreed
  ``payment_terms_days`` (10).  Bands at 85/70/50/30 are
  exemplary/steady/watch/poor, below that critical.  A buyer with
  no counted invoices answers ``payment_no_history`` with no score
  invented.
* DSO: outstanding over invoiced in the trailing
  ``--behaviour-window-days`` (default 365) times the window, with
  best-possible DSO (only not-yet-due outstanding) and the overdue
  component stated beside it, plus the gap against agreed terms.
  No invoicing inside the window means no DSO is stated (``None``),
  never a division dressed up as zero.
* Forecast: each open balance is expected on its due date plus an
  expected delay.  Derived delay is overdue cent-days over matured
  invoiced cents -- the unconditional lateness of a typical cent,
  paid-on-time cents counting as zero -- rounded up to whole days;
  ``--expected-delay-days`` states a scenario delay instead and the
  source is named either way.  An invoice already past its expected
  date is expected immediately.  Balances land whole in 30-day
  legs from ``--as-of``; legs plus the beyond-horizon remainder
  foot exactly to outstanding, in exact cents.  Forecast DSO at
  the horizon assumes no new invoicing and says so by construction:
  it is the beyond-horizon remainder on the same trailing base.

Nothing here writes.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.domain_buyer_econ import buyer_payment_profile as _profile
from stitchledger.errors import out_of_range
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult
from stitchledger.store import Session, row_int

_MAX_FORECAST, _MAX_WINDOW, _DEFAULT_WINDOW = 365, 730, 365
_MIN_WINDOW, _MAX_DELAY, _LEG_DAYS = 30, 365, 30


def _int(value: object) -> int:
    assert isinstance(value, int) and not isinstance(value, bool)
    return value


def _day(value: object) -> date:
    assert isinstance(value, date)
    return value


def _text(value: Decimal, places: str = "0.1") -> str:
    return str(v.quantize(value, places))


def _ratio(part: int, whole: int) -> Decimal:
    return Decimal(0) if not whole else Decimal(part) / Decimal(whole)


def _invoices(
    session: Session, buyer_id: int, as_of: date
) -> tuple[list[dict[str, object]], int, int]:
    """Counted invoices enriched once; future/void counted apart."""
    rows = session.fetchall(
        "SELECT code, amount_cents, paid_cents, issued_date, due_date, status"
        " FROM invoices WHERE buyer_id = ? ORDER BY issued_date, code",
        (buyer_id,),
    )
    counted: list[dict[str, object]] = []
    excluded_future = excluded_void = 0
    for row in rows:
        issued = v.parse_date(row["issued_date"], "issued_date")
        if issued > as_of:
            excluded_future += 1
            continue
        if str(row["status"]) == "void":
            excluded_void += 1
            continue
        due = v.parse_date(row["due_date"], "due_date")
        amount, paid = row_int(row, "amount_cents"), row_int(row, "paid_cents")
        balance = amount - paid
        counted.append(
            {
                "code": str(row["code"]),
                "status": str(row["status"]),
                "issued": issued,
                "due": due,
                "amount_cents": amount,
                "paid_cents": paid,
                "balance_cents": balance,
                "term_days": (due - issued).days,
                "days_overdue": max(0, (as_of - due).days),
                "matured": due <= as_of,
                "open": balance > 0,
            }
        )
    return counted, excluded_future, excluded_void


def _sum(rows: list[dict[str, object]], key: str) -> int:
    return sum(_int(row[key]) for row in rows)


def _window(
    invoices: list[dict[str, object]], as_of: date, window: int, back: int
) -> dict[str, object]:
    """Invoices issued in one trailing window, ``back`` windows ago."""
    end = as_of - timedelta(days=back * window)
    start = end - timedelta(days=window)
    rows = [r for r in invoices if start < _day(r["issued"]) <= end]
    invoiced, paid = _sum(rows, "amount_cents"), _sum(rows, "paid_cents")
    return {
        "from_date": (start + timedelta(days=1)).isoformat(),
        "to_date": end.isoformat(),
        "invoices": len(rows),
        "invoiced_cents": invoiced,
        "paid_cents": paid,
        "outstanding_cents": invoiced - paid,
        "collection_pct": None if not invoiced else v.percent_text(paid, invoiced),
    }


def _cohorts(invoices: list[dict[str, object]]) -> list[dict[str, object]]:
    """Issued-month cohorts; their cents foot to the totals."""
    cohorts: dict[str, list[dict[str, object]]] = {}
    for row in invoices:
        cohorts.setdefault(_day(row["issued"]).strftime("%Y-%m"), []).append(row)
    result = []
    for month in sorted(cohorts):
        rows = cohorts[month]
        invoiced, paid = _sum(rows, "amount_cents"), _sum(rows, "paid_cents")
        overdue = sum(_int(r["balance_cents"]) for r in rows if r["matured"] and r["open"])
        result.append(
            {
                "month": month,
                "invoices": len(rows),
                "settled_invoices": sum(1 for r in rows if not r["open"]),
                "invoiced_cents": invoiced,
                "paid_cents": paid,
                "outstanding_cents": invoiced - paid,
                "overdue_cents": overdue,
                "collection_pct": None if not invoiced else v.percent_text(paid, invoiced),
            }
        )
    return result


def _score(
    invoices: list[dict[str, object]], terms: int
) -> tuple[Decimal, list[dict[str, object]]]:
    """Deductions from 100; see the module docstring for weights."""
    invoiced = _sum(invoices, "amount_cents")
    outstanding = _sum(invoices, "balance_cents")
    matured = [r for r in invoices if r["matured"]]
    overdue_rows = [r for r in matured if r["open"]]
    overdue = _sum(overdue_rows, "balance_cents")
    matured_invoiced = _sum(matured, "amount_cents")
    matured_paid = _sum(matured, "paid_cents")
    cent_days = sum(_int(r["balance_cents"]) * _int(r["days_overdue"]) for r in overdue_rows)
    severity_days = _ratio(cent_days, overdue)
    untouched = sum(_int(r["balance_cents"]) for r in overdue_rows if not _int(r["paid_cents"]))
    stretched = sum(_int(r["amount_cents"]) for r in invoices if _int(r["term_days"]) > terms)
    deductions = [
        ("overdue_share", 30, Decimal(30) * _ratio(overdue, outstanding)),
        (
            "matured_collection",
            25,
            Decimal(25) * (1 - _ratio(matured_paid, matured_invoiced))
            if matured_invoiced
            else Decimal(0),
        ),
        ("overdue_severity", 20, Decimal(20) * min(severity_days, Decimal(90)) / Decimal(90)),
        ("untouched_overdue", 15, Decimal(15) * _ratio(untouched, overdue)),
        ("terms_stretch", 10, Decimal(10) * _ratio(stretched, invoiced)),
    ]
    components = [
        {"signal": name, "max_deduction": cap, "deduction": _text(amount)}
        for name, cap, amount in deductions
    ]
    score = Decimal(100) - sum(amount for _, _, amount in deductions)
    return score, components


def _forecast(
    invoices: list[dict[str, object]], as_of: date, forecast_days: int, delay: int
) -> dict[str, object]:
    """Open balances in 30-day expected-collection legs, exact cents."""
    open_rows = [r for r in invoices if r["open"]]
    outstanding = _sum(open_rows, "balance_cents")
    legs = []
    cumulative = 0
    for start in range(0, forecast_days, _LEG_DAYS):
        end = min(start + _LEG_DAYS, forecast_days)
        rows = []
        for row in open_rows:
            expected = max(as_of, _day(row["due"]) + timedelta(days=delay))
            if start <= (expected - as_of).days < end:
                rows.append(row)
        cents = _sum(rows, "balance_cents")
        cumulative += cents
        legs.append(
            {
                "from_date": (as_of + timedelta(days=start)).isoformat(),
                "to_date": (as_of + timedelta(days=end - 1)).isoformat(),
                "invoices": len(rows),
                "expected_cents": cents,
                "expected_amount": v.format_money(cents),
                "cumulative_cents": cumulative,
                "cumulative_pct": (
                    None if not outstanding else v.percent_text(cumulative, outstanding)
                ),
            }
        )
    beyond_rows = [
        r
        for r in open_rows
        if (max(as_of, _day(r["due"]) + timedelta(days=delay)) - as_of).days >= forecast_days
    ]
    beyond = _sum(beyond_rows, "balance_cents")
    expected_dates = [max(as_of, _day(r["due"]) + timedelta(days=delay)) for r in open_rows]
    return {
        "legs": legs,
        "within_horizon_cents": cumulative,
        "within_horizon_amount": v.format_money(cumulative),
        "beyond_horizon_cents": beyond,
        "beyond_horizon_invoices": len(beyond_rows),
        "remaining_cents": beyond,
        "next_expected_date": (min(expected_dates).isoformat() if expected_dates else None),
        "last_expected_date": (max(expected_dates).isoformat() if expected_dates else None),
    }


def _behaviour(
    session: Session,
    buyer_id: int,
    as_of: date,
    forecast_days: int,
    window: int,
    delay_override: int,
) -> BoardResult:
    buyer = fetch_record(session, "buyer", buyer_id)
    currency, status = str(buyer["currency"]), str(buyer["status"])
    terms = _int(buyer["payment_terms_days"])
    invoices, excluded_future, excluded_void = _invoices(session, buyer_id, as_of)

    invoiced, paid = _sum(invoices, "amount_cents"), _sum(invoices, "paid_cents")
    outstanding = invoiced - paid
    matured = [r for r in invoices if r["matured"]]
    current_rows = [r for r in invoices if not r["matured"] and r["open"]]
    overdue_rows = [r for r in matured if r["open"]]
    matured_invoiced = _sum(matured, "amount_cents")
    matured_paid = _sum(matured, "paid_cents")
    current_cents = _sum(current_rows, "balance_cents")
    overdue_cents = _sum(overdue_rows, "balance_cents")
    cent_days = sum(_int(r["balance_cents"]) * _int(r["days_overdue"]) for r in overdue_rows)
    derived_delay = _ratio(cent_days, matured_invoiced)
    if delay_override >= 0:
        delay, delay_source = delay_override, "stated"
    else:
        delay = int(derived_delay.to_integral_value(rounding=ROUND_CEILING))
        delay_source = "derived"

    score, components = _score(invoices, terms)
    band = (
        "exemplary"
        if score >= 85
        else "steady"
        if score >= 70
        else "watch"
        if score >= 50
        else "poor"
        if score >= 30
        else "critical"
    )
    verdict = "payment_no_history" if not invoices else f"payment_{band}"

    trailing = _window(invoices, as_of, window, 0)
    prior = _window(invoices, as_of, window, 1)
    trailing_invoiced = _int(trailing["invoiced_cents"])
    prior_invoiced = _int(prior["invoiced_cents"])

    def dso(cents: int) -> str | None:
        if not trailing_invoiced:
            return None
        return _text(Decimal(cents * window) / Decimal(trailing_invoiced))

    forecast = _forecast(invoices, as_of, forecast_days, delay)
    remaining = _int(forecast["remaining_cents"])
    forecast["forecast_dso_days"] = dso(remaining)
    forecast["assumes_no_new_invoicing"] = True

    open_rows = [r for r in invoices if r["open"]]
    largest = max(open_rows, key=lambda r: _int(r["balance_cents"]), default=None)
    stretched = [r for r in invoices if _int(r["term_days"]) > terms]
    weighted_term = _ratio(
        sum(_int(r["amount_cents"]) * _int(r["term_days"]) for r in invoices), invoiced
    )
    settled = [r for r in invoices if not r["open"]]
    part_paid = [r for r in invoices if 0 < _int(r["paid_cents"]) < _int(r["amount_cents"])]
    untouched = [r for r in invoices if not _int(r["paid_cents"])]

    return verdict, {
        "mode": "payment_behaviour",
        "buyer": buyer["code"],
        "buyer_status": status,
        "currency": currency,
        "as_of": as_of.isoformat(),
        "payment_terms_days": terms,
        "forecast_days": forecast_days,
        "window_days": window,
        "expected_delay": {
            "days": delay,
            "source": delay_source,
            "derived_days": _text(derived_delay, "0.01"),
            "overdue_cent_days": cent_days,
            "matured_invoiced_cents": matured_invoiced,
        },
        "totals": {
            "invoices": len(invoices),
            "invoiced_cents": invoiced,
            "invoiced_amount": v.format_money(invoiced),
            "paid_cents": paid,
            "paid_amount": v.format_money(paid),
            "outstanding_cents": outstanding,
            "outstanding_amount": v.format_money(outstanding),
            "collection_pct": None if not invoiced else v.percent_text(paid, invoiced),
            "excluded_future": excluded_future,
            "excluded_void": excluded_void,
        },
        "matured": {
            "invoices": len(matured),
            "invoiced_cents": matured_invoiced,
            "paid_cents": matured_paid,
            "outstanding_cents": matured_invoiced - matured_paid,
            "collection_pct": (
                None if not matured_invoiced else v.percent_text(matured_paid, matured_invoiced)
            ),
        },
        "open": {
            "invoices": len(open_rows),
            "current_cents": current_cents,
            "overdue_cents": overdue_cents,
            "overdue_invoices": len(overdue_rows),
            "weighted_days_overdue": _text(_ratio(cent_days, overdue_cents)),
            "oldest_overdue_days": max(
                (_int(r["days_overdue"]) for r in overdue_rows), default=None
            ),
            "largest_invoice": None if largest is None else largest["code"],
            "largest_cents": None if largest is None else largest["balance_cents"],
            "largest_share_pct": (
                None
                if largest is None or not outstanding
                else v.percent_text(_int(largest["balance_cents"]), outstanding)
            ),
        },
        "pattern": {
            "settled_invoices": len(settled),
            "part_paid_invoices": len(part_paid),
            "untouched_invoices": len(untouched),
            "untouched_overdue_cents": sum(
                _int(r["balance_cents"]) for r in overdue_rows if not _int(r["paid_cents"])
            ),
        },
        "terms": {
            "weighted_term_days": _text(weighted_term) if invoiced else None,
            "beyond_terms_invoices": len(stretched),
            "beyond_terms_cents": _sum(stretched, "amount_cents"),
        },
        "score": {
            "score": None if not invoices else _text(score),
            "band": None if not invoices else band,
            "components": components,
        },
        "cohorts": _cohorts(invoices),
        "windows": {
            "trailing": trailing,
            "prior": prior,
            "invoiced_change_pct": (
                None
                if not prior_invoiced
                else v.percent_text(trailing_invoiced - prior_invoiced, prior_invoiced)
            ),
        },
        "dso": {
            "dso_days": dso(outstanding),
            "best_possible_dso_days": dso(current_cents),
            "overdue_dso_days": dso(overdue_cents),
            "terms_gap_days": (
                None
                if not trailing_invoiced
                else _text(Decimal(outstanding * window) / Decimal(trailing_invoiced) - terms)
            ),
            "trailing_invoiced_cents": trailing_invoiced,
        },
        "forecast": forecast,
    }


def buyer_payment_profile(
    session: Session,
    buyer_id: int,
    *,
    as_of: date,
    behaviour_forecast_days: int = 0,
    behaviour_window_days: int = 0,
    expected_delay_days: int = -1,
) -> BoardResult:
    """Invoice ageing, weighted days overdue and penalty recovery.

    With ``behaviour_forecast_days`` the same leaf instead answers
    buyer payment-behaviour scoring and a DSO forecast at ``as_of``;
    the plain ageing answer delegates unchanged.  Behaviour
    arguments without a forecast horizon refuse rather than being
    silently ignored.  See the module docstring.
    """
    forecast = v.int_range(behaviour_forecast_days, "behaviour_forecast_days", 0, _MAX_FORECAST)
    window = v.int_range(behaviour_window_days, "behaviour_window_days", 0, _MAX_WINDOW)
    delay = v.int_range(expected_delay_days, "expected_delay_days", -1, _MAX_DELAY)
    if not forecast:
        if window or delay >= 0:
            raise out_of_range(
                "--behaviour-window-days/--expected-delay-days need --behaviour-forecast-days",
                field="behaviour_forecast_days",
            )
        return _profile(session, buyer_id, as_of=as_of)
    if window and window < _MIN_WINDOW:
        raise out_of_range(
            f"behaviour_window_days must be at least {_MIN_WINDOW} when stated",
            field="behaviour_window_days",
        )
    return _behaviour(session, buyer_id, as_of, forecast, window or _DEFAULT_WINDOW, delay)
