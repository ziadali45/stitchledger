"""Order-book summary by buyer, status and ship month, as a mode of
an existing leaf.

This is the ``--order-book-months`` mode of ``planning order-board``,
not a new command.  Without it the leaf answers exactly as before
(every open order with stage percentages); with it the leaf instead
summarises the forward book -- what is due to ship, for whom, in
what state, month by month -- so a merchandiser can see where the
value sits before opening any single order.

Semantics, stated once so every figure reconciles:

* Window and month: the book covers ``--order-book-months`` whole
  calendar months starting with the month of ``--as-of``.  An order
  belongs to the month of its ``ship_date``; orders shipping before
  or after the window are counted as excluded, never silently
  dropped, and cancelled orders inside the window are excluded and
  counted apart.  Every other status counts, open or shipped, so
  the summary is the whole book due in the window, not only what
  is still to make.
* Exact cents per currency: an order is worth ``quantity`` times
  ``unit_price_cents`` in its buyer's currency, in exact integer
  cents.  Currencies are never mixed and never converted: every
  total, group and share is stated inside one currency, and there
  is deliberately no cross-currency grand total.  The buyer,
  status and month groupings of one currency each foot exactly to
  that currency's total, in orders, pieces and cents.
* Open and overdue: ``confirmed``/``in_production`` orders are
  open; an open order whose ship date is before ``--as-of`` is
  overdue.  Both are stated beside every group, so a shipped
  order's cents never inflate what is still owed.
* Concentration: the largest buyer share of each currency's book
  is named; at or over half the book the verdict says so, unless
  overdue open orders already claim the verdict.  An empty window
  answers ``order_book_empty`` with no totals invented.  Months
  with no orders in a currency that trades elsewhere in the
  window still appear, at zero, so gaps in the book are visible.

Nothing here writes.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_schedule import order_board as _board
from stitchledger.errors import out_of_range
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int, row_text

_MAX_MONTHS = 36
_OPEN = ("confirmed", "in_production")
_STATUSES = ("confirmed", "in_production", "shipped", "closed")
_CONCENTRATED_BP = 5000


def _int(value: object) -> int:
    assert isinstance(value, int) and not isinstance(value, bool)
    return value


def _month_start(day: date, offset: int = 0) -> date:
    index = day.year * 12 + (day.month - 1) + offset
    return date(index // 12, index % 12 + 1, 1)


def _blank() -> dict[str, int]:
    return {
        "orders": 0,
        "quantity": 0,
        "value_cents": 0,
        "open_orders": 0,
        "open_cents": 0,
        "overdue_orders": 0,
        "overdue_cents": 0,
    }


def _add(bucket: dict[str, int], order: Payload) -> None:
    value = _int(order["value_cents"])
    bucket["orders"] += 1
    bucket["quantity"] += _int(order["quantity"])
    bucket["value_cents"] += value
    if order["status"] in _OPEN:
        bucket["open_orders"] += 1
        bucket["open_cents"] += value
        if order["overdue"]:
            bucket["overdue_orders"] += 1
            bucket["overdue_cents"] += value


def _shape(bucket: dict[str, int], currency_total: int) -> Payload:
    value = bucket["value_cents"]
    return {
        **bucket,
        "value_amount": v.format_money(value),
        "open_amount": v.format_money(bucket["open_cents"]),
        "share_pct": (None if not currency_total else v.percent_text(value, currency_total)),
        "weighted_unit_price_cents": (
            None
            if not bucket["quantity"]
            else str(v.quantize(Decimal(value) / Decimal(bucket["quantity"]), "0.01"))
        ),
    }


def _orders(session: Session, start: date, end: date, as_of: date) -> list[Payload]:
    rows = session.fetchall(
        "SELECT po.code, po.quantity, po.unit_price_cents, po.ship_date,"
        " po.status, b.code AS buyer, b.currency AS currency"
        " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
        " WHERE po.ship_date >= ? AND po.ship_date < ?"
        " AND po.status != 'cancelled' ORDER BY po.ship_date, po.code",
        (start.isoformat(), end.isoformat()),
    )
    orders: list[Payload] = []
    for row in rows:
        ship = v.parse_date(row["ship_date"], "ship_date")
        quantity = row_int(row, "quantity")
        orders.append(
            {
                "code": row_text(row, "code"),
                "buyer": row_text(row, "buyer"),
                "currency": row_text(row, "currency"),
                "status": row_text(row, "status"),
                "ship_date": ship.isoformat(),
                "month": ship.strftime("%Y-%m"),
                "quantity": quantity,
                "value_cents": quantity * row_int(row, "unit_price_cents"),
                "overdue": ship < as_of,
            }
        )
    return orders


def _excluded(session: Session, start: date, end: date) -> Payload:
    row = session.fetch_aggregate(
        "SELECT"
        " SUM(CASE WHEN status = 'cancelled' AND ship_date >= ?"
        "   AND ship_date < ? THEN 1 ELSE 0 END) AS cancelled,"
        " SUM(CASE WHEN status != 'cancelled' AND ship_date < ?"
        "   THEN 1 ELSE 0 END) AS before,"
        " SUM(CASE WHEN status != 'cancelled' AND ship_date >= ?"
        "   THEN 1 ELSE 0 END) AS after"
        " FROM purchase_orders",
        (start.isoformat(), end.isoformat(), start.isoformat(), end.isoformat()),
    )
    return {
        "cancelled_in_window": row_int(row, "cancelled"),
        "before_window": row_int(row, "before"),
        "after_window": row_int(row, "after"),
    }


def _group(orders: list[Payload], key: str, totals: dict[str, dict[str, int]]) -> list[Payload]:
    buckets: dict[tuple[str, str], dict[str, int]] = {}
    for order in orders:
        bucket = buckets.setdefault((str(order["currency"]), str(order[key])), _blank())
        _add(bucket, order)
    rows = [
        {key: name, "currency": currency, **_shape(bucket, totals[currency]["value_cents"])}
        for (currency, name), bucket in buckets.items()
    ]
    if key == "status":
        rows.sort(key=lambda r: (str(r["currency"]), _STATUSES.index(str(r["status"]))))
    elif key == "month":
        rows.sort(key=lambda r: (str(r["month"]), str(r["currency"])))
    else:
        rows.sort(key=lambda r: (str(r["currency"]), -_int(r["value_cents"]), str(r["buyer"])))
    return rows


def _summary(session: Session, as_of: date, months: int) -> BoardResult:
    start = _month_start(as_of)
    end = _month_start(as_of, months)
    orders = _orders(session, start, end, as_of)
    totals: dict[str, dict[str, int]] = {}
    buyers: dict[str, set[str]] = {}
    for order in orders:
        currency = str(order["currency"])
        _add(totals.setdefault(currency, _blank()), order)
        buyers.setdefault(currency, set()).add(str(order["buyer"]))

    by_buyer = _group(orders, "buyer", totals)
    by_status = _group(orders, "status", totals)
    by_month = _group(orders, "month", totals)
    # Zero rows for window months a trading currency skips.
    present = {(str(r["month"]), str(r["currency"])) for r in by_month}
    for offset in range(months):
        month = _month_start(as_of, offset).strftime("%Y-%m")
        for currency in totals:
            if (month, currency) not in present:
                by_month.append(
                    {
                        "month": month,
                        "currency": currency,
                        **_shape(_blank(), totals[currency]["value_cents"]),
                    }
                )
    by_month.sort(key=lambda r: (str(r["month"]), str(r["currency"])))

    concentration = []
    for currency in sorted(totals):
        top = next(r for r in by_buyer if r["currency"] == currency)
        share = top["share_pct"]
        concentration.append(
            {
                "currency": currency,
                "buyer": top["buyer"],
                "value_cents": top["value_cents"],
                "share_pct": share,
                "concentrated": _int(top["value_cents"]) * 10_000
                >= _CONCENTRATED_BP * totals[currency]["value_cents"],
            }
        )
    overdue = sum(bucket["overdue_orders"] for bucket in totals.values())
    largest = []
    for currency in sorted(totals):
        top = max(
            (o for o in orders if o["currency"] == currency), key=lambda o: _int(o["value_cents"])
        )
        largest.append(
            {
                "code": top["code"],
                "buyer": top["buyer"],
                "currency": currency,
                "status": top["status"],
                "ship_date": top["ship_date"],
                "quantity": top["quantity"],
                "value_cents": top["value_cents"],
                "value_amount": v.format_money(_int(top["value_cents"])),
                "share_pct": v.percent_text(
                    _int(top["value_cents"]), totals[currency]["value_cents"]
                ),
            }
        )
    if not orders:
        verdict = "order_book_empty"
    elif overdue:
        verdict = "order_book_overdue"
    elif any(row["concentrated"] for row in concentration):
        verdict = "order_book_concentrated"
    else:
        verdict = "order_book_summarised"
    return verdict, {
        "mode": "order_book_summary",
        "as_of": as_of.isoformat(),
        "window": {
            "from_date": start.isoformat(),
            "to_date": (end - timedelta(days=1)).isoformat(),
            "months": months,
            "month_list": [_month_start(as_of, o).strftime("%Y-%m") for o in range(months)],
        },
        "orders": len(orders),
        "currencies": sorted(totals),
        "totals": [
            {
                "currency": currency,
                "buyers": len(buyers[currency]),
                **_shape(totals[currency], totals[currency]["value_cents"]),
            }
            for currency in sorted(totals)
        ],
        "by_buyer": by_buyer,
        "by_status": by_status,
        "by_month": by_month,
        "concentration": concentration,
        "largest_by_currency": largest,
        "next_ship_date": (min(str(o["ship_date"]) for o in orders) if orders else None),
        "last_ship_date": (max(str(o["ship_date"]) for o in orders) if orders else None),
        "excluded": _excluded(session, start, end),
    }


def order_board(
    session: Session, *, as_of: date, limit: int = 50, order_book_months: int = 0
) -> BoardResult:
    """Every open order with stage percentages, soonest ship first.

    With ``order_book_months`` the same leaf instead answers the
    order-book summary by buyer, status and ship month over that
    many calendar months from ``as_of``; the plain board delegates
    unchanged.  ``limit`` pages the plain board only, so stating it
    beside a summary refuses rather than being silently ignored.
    See the module docstring.
    """
    months = v.int_range(order_book_months, "order_book_months", 0, _MAX_MONTHS)
    if not months:
        return _board(session, as_of=as_of, limit=limit)
    if v.parse_int(limit, "limit") != 50:
        raise out_of_range(
            "--limit pages the plain board; it does not apply to --order-book-months", field="limit"
        )
    return _summary(session, as_of, months)
