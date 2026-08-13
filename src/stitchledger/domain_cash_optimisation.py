"""Working-capital optimisation: payment timing and LC vs open account.

The calculators price one leg at a time (an early-payment discount, a
receivables funding cost).  This mode answers the treasury question
those legs feed: for each payable, is capturing the discount, paying
on the net date, or stretching past it the cheapest in exact cents,
and for each sale, does a letter of credit beat open account once
fees, waiting time and expected default are all priced?  A book of
both is then optimised together, totalled per currency only.

Semantics, stated once so every figure reconciles:

* Money is whole cents of the stated currency (USD/EUR/GBP, the
  buyer currencies the ledger knows).  Currencies never add together:
  there is no cross-currency total anywhere in the answer.
* Each money leg (discount, fee, expected loss, financing) is rounded
  half-up to whole cents exactly once, and totals sum the rounded
  legs, so rows reconcile to the cent.
* Financing is simple interest on the amount actually parted with or
  waited for, at ``annual_borrowing_bp`` over a 365-day year.  Paying
  early finances the discounted amount for the days accelerated, not
  the gross invoice; waiting for a buyer finances the gross invoice
  for the days until cash lands.
* Stretching past the net date is only an option when the caller
  states ``stretch_days`` and the ``late_penalty_bp`` it carries;
  unpriced supplier goodwill is never assumed to be free.
* Expected default on open account is ``open_default_bp`` of the
  invoice: an expectation, stated as such, not a provision.
* Ties prefer the least disruptive option: pay on the net date over
  capturing, capturing over stretching, open account over an LC.
  A tie is reported as a tie, never dressed up as a saving.

Nothing here writes: the mode reads stated terms and answers.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import out_of_range
from stitchledger.render import Payload

CURRENCIES = ("USD", "EUR", "GBP")
_MAX_CENTS = 10**15
_MAX_DAYS = 365


def _int(value: object, field: str, low: int, high: int) -> int:
    result = v.parse_int(value, field)
    if not low <= result <= high:
        raise out_of_range(f"{field} must be between {low} and {high}, got {result}", field=field)
    return result


def _currency(value: object) -> str:
    if value not in CURRENCIES:
        raise out_of_range(
            f"currency must be one of {', '.join(CURRENCIES)}, got {value!r}", field="currency"
        )
    return str(value)


def _bp_leg(cents: int, bp: int) -> int:
    """A basis-point share of cents, rounded half-up once."""
    return int(v.quantize(Decimal(cents) * bp / 10_000, "1"))


def _financing_cents(cents: int, annual_bp: int, days: int) -> int:
    """Simple-interest cost of parting with / waiting for cents."""
    exact = Decimal(cents) * annual_bp * days / (10_000 * 365)
    return int(v.quantize(exact, "1"))


def _bp_text(exact_bp: Decimal) -> str:
    return str(v.quantize(exact_bp))


def payment_timing(
    *,
    invoice_cents: object,
    currency: object,
    discount_bp: object,
    discount_days: object,
    net_days: object,
    annual_borrowing_bp: object,
    stretch_days: object = None,
    late_penalty_bp: object = None,
) -> Payload:
    """Cheapest of capture / pay-net / stretch for one payable.

    ``discount_days`` is the last day the discount is offered and
    ``net_days`` the contractual due date, both counted from invoice.
    The annualised discount rate is the break-even borrowing rate:
    capture pays exactly when borrowing costs less than it, before
    cent rounding.
    """
    invoice = _int(invoice_cents, "invoice_cents", 1, _MAX_CENTS)
    code = _currency(currency)
    discount_rate = _int(discount_bp, "discount_bp", 0, 9_999)
    early_day = _int(discount_days, "discount_days", 0, _MAX_DAYS)
    net_day = _int(net_days, "net_days", 1, _MAX_DAYS)
    borrowing = _int(annual_borrowing_bp, "annual_borrowing_bp", 0, 20_000)
    if net_day <= early_day:
        raise out_of_range(
            f"net_days must exceed discount_days, got {net_day} <= {early_day}", field="net_days"
        )
    if (stretch_days is None) != (late_penalty_bp is None):
        raise out_of_range(
            "stretch_days and late_penalty_bp must be stated together", field="stretch_days"
        )

    days_accelerated = net_day - early_day
    discount = _bp_leg(invoice, discount_rate)
    paid_early = invoice - discount
    early_financing = _financing_cents(paid_early, borrowing, days_accelerated)
    capture_cost = paid_early + early_financing
    annualised = (
        Decimal(discount_rate) / (10_000 - discount_rate) * 365 / days_accelerated * 10_000
        if discount_rate
        else Decimal(0)
    )

    stretch: Payload | None = None
    stretch_cost: int | None = None
    if stretch_days is not None:
        extra_days = _int(stretch_days, "stretch_days", 1, _MAX_DAYS)
        penalty_rate = _int(late_penalty_bp, "late_penalty_bp", 0, 10_000)
        penalty = _bp_leg(invoice, penalty_rate)
        financing_saved = _financing_cents(invoice, borrowing, extra_days)
        stretch_cost = invoice + penalty - financing_saved
        stretch = {
            "pay_day": net_day + extra_days,
            "stretch_days": extra_days,
            "late_penalty_cents": penalty,
            "financing_saved_cents": financing_saved,
            "total_cost_cents": stretch_cost,
            "saving_vs_net_cents": invoice - stretch_cost,
        }

    # Least disruptive wins a tie: net, then capture, then stretch.
    options = [("pay_net", invoice), ("capture_discount", capture_cost)]
    if stretch_cost is not None:
        options.append(("stretch", stretch_cost))
    best_cost = min(cost for _, cost in options)
    recommendation = next(name for name, cost in options if cost == best_cost)
    tied = [name for name, cost in options if cost == best_cost]

    return {
        "currency": code,
        "invoice_cents": invoice,
        "recommendation": recommendation,
        "tied_options": tied,
        "saving_vs_net_cents": invoice - best_cost,
        "annualised_discount_bp": _bp_text(annualised),
        "break_even_borrowing_bp": _bp_text(annualised),
        "capture": {
            "pay_day": early_day,
            "days_accelerated": days_accelerated,
            "discount_cents": discount,
            "paid_cents": paid_early,
            "financing_cost_cents": early_financing,
            "total_cost_cents": capture_cost,
            "net_gain_cents": invoice - capture_cost,
        },
        "pay_net": {"pay_day": net_day, "total_cost_cents": invoice},
        "stretch": stretch,
    }


def lc_vs_open_account(
    *,
    invoice_cents: object,
    currency: object,
    lc_fee_bp: object,
    lc_fixed_fee_cents: object,
    lc_days_to_cash: object,
    open_account_days: object,
    annual_borrowing_bp: object,
    open_default_bp: object = 0,
    open_collection_bp: object = 0,
    lc_discrepancy_bp: object = 0,
) -> Payload:
    """Letter of credit vs open account for one sale, seller's view.

    An LC charges a percentage fee plus a fixed fee and may carry an
    expected discrepancy cost, but cash lands in ``lc_days_to_cash``;
    open account charges no bank fee, waits ``open_account_days``,
    and carries expected default plus any collection/insurance rate.
    Both waits are financed at the borrowing rate.  The break-even
    default rate is where the two total costs cross: below it open
    account wins, above it the LC does, and a negative break-even
    means the LC wins even if the buyer never defaults.
    """
    invoice = _int(invoice_cents, "invoice_cents", 1, _MAX_CENTS)
    code = _currency(currency)
    fee_rate = _int(lc_fee_bp, "lc_fee_bp", 0, 10_000)
    fixed_fee = _int(lc_fixed_fee_cents, "lc_fixed_fee_cents", 0, _MAX_CENTS)
    lc_days = _int(lc_days_to_cash, "lc_days_to_cash", 0, _MAX_DAYS)
    open_days = _int(open_account_days, "open_account_days", 0, _MAX_DAYS)
    borrowing = _int(annual_borrowing_bp, "annual_borrowing_bp", 0, 20_000)
    default_rate = _int(open_default_bp, "open_default_bp", 0, 10_000)
    collection_rate = _int(open_collection_bp, "open_collection_bp", 0, 10_000)
    discrepancy_rate = _int(lc_discrepancy_bp, "lc_discrepancy_bp", 0, 10_000)

    lc_fee = _bp_leg(invoice, fee_rate)
    discrepancy = _bp_leg(invoice, discrepancy_rate)
    lc_financing = _financing_cents(invoice, borrowing, lc_days)
    lc_cost = lc_fee + fixed_fee + discrepancy + lc_financing

    expected_default = _bp_leg(invoice, default_rate)
    collection = _bp_leg(invoice, collection_rate)
    open_financing = _financing_cents(invoice, borrowing, open_days)
    open_cost = expected_default + collection + open_financing

    advantage = open_cost - lc_cost  # positive: the LC is cheaper
    recommendation = "lc" if advantage > 0 else "open_account"
    break_even_default = Decimal(lc_cost - collection - open_financing) * 10_000 / invoice

    return {
        "currency": code,
        "invoice_cents": invoice,
        "recommendation": recommendation,
        "tied": advantage == 0,
        "lc_advantage_cents": advantage,
        "saving_vs_open_account_cents": max(advantage, 0),
        "cash_days_saved_by_lc": open_days - lc_days,
        "break_even_default_bp": _bp_text(break_even_default),
        "break_even_default_feasible": Decimal(0) <= break_even_default <= 10_000,
        "lc": {
            "days_to_cash": lc_days,
            "fee_cents": lc_fee,
            "fixed_fee_cents": fixed_fee,
            "expected_discrepancy_cents": discrepancy,
            "financing_cost_cents": lc_financing,
            "total_cost_cents": lc_cost,
            "net_proceeds_cents": invoice - lc_cost,
        },
        "open_account": {
            "days_to_cash": open_days,
            "expected_default_cents": expected_default,
            "collection_cents": collection,
            "financing_cost_cents": open_financing,
            "total_cost_cents": open_cost,
            "net_proceeds_cents": invoice - open_cost,
        },
    }


_PAYABLE_KEYS = {
    "label",
    "invoice_cents",
    "currency",
    "discount_bp",
    "discount_days",
    "net_days",
    "annual_borrowing_bp",
    "stretch_days",
    "late_penalty_bp",
}
_SALE_KEYS = {
    "label",
    "invoice_cents",
    "currency",
    "lc_fee_bp",
    "lc_fixed_fee_cents",
    "lc_days_to_cash",
    "open_account_days",
    "annual_borrowing_bp",
    "open_default_bp",
    "open_collection_bp",
    "lc_discrepancy_bp",
}


def _item(
    raw: object, kind: str, allowed: set[str], seen: set[str]
) -> tuple[str, dict[str, object]]:
    if not isinstance(raw, Mapping):
        raise out_of_range(f"each {kind} must be a mapping of stated terms", field=kind)
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise out_of_range(f"unknown {kind} terms: {', '.join(unknown)}", field=kind)
    label = v.require_text(raw.get("label"), "label", max_len=64)
    if label in seen:
        raise out_of_range(f"duplicate label {label!r} in the book", field="label")
    seen.add(label)
    terms = {key: value for key, value in raw.items() if key != "label"}
    return label, terms


def _blank_currency(code: str) -> dict[str, object]:
    return {
        "currency": code,
        "payables": 0,
        "sales": 0,
        "capture_count": 0,
        "pay_net_count": 0,
        "stretch_count": 0,
        "lc_count": 0,
        "open_account_count": 0,
        "payable_saving_cents": 0,
        "sale_saving_cents": 0,
        "total_saving_cents": 0,
        "early_cash_out_cents": 0,
        "discount_captured_cents": 0,
        "early_financing_cents": 0,
        "cash_deferred_cents": 0,
        "lc_fees_cents": 0,
        "cash_accelerated_cents": 0,
        "cent_days_accelerated": 0,
        "cent_days_deferred": 0,
    }


def _add(bucket: dict[str, object], field: str, amount: int) -> None:
    bucket[field] = int(str(bucket[field])) + amount


def working_capital_optimisation(
    *, payables: Sequence[Mapping[str, object]] = (), sales: Sequence[Mapping[str, object]] = ()
) -> Payload:
    """Optimise a book of payables and sales terms, per currency.

    Each payable states :func:`payment_timing` terms plus a ``label``;
    each sale states :func:`lc_vs_open_account` terms plus a label.
    Baselines are paying on the net date and selling on open account,
    so a saving is only ever counted against doing nothing.  Totals
    group by currency and are never summed across currencies; the
    cash-timing fields state what the optimum does to the calendar:
    cents paid early (and the cent-days that accelerates), cents
    deferred by stretching, and LC fees the optimum commits to.
    """
    if not payables and not sales:
        raise out_of_range("the book states no payables and no sales", field="payables")

    seen: set[str] = set()
    buckets: dict[str, dict[str, object]] = {}
    payable_rows: list[Payload] = []
    sale_rows: list[Payload] = []

    for raw in payables:
        label, terms = _item(raw, "payable", _PAYABLE_KEYS, seen)
        try:
            row = payment_timing(**terms)
        except TypeError as exc:  # a required term was not stated
            raise out_of_range(f"payable {label!r}: {exc}", field="payables") from exc
        row = {"label": label, **row}
        payable_rows.append(row)
        bucket = buckets.setdefault(str(row["currency"]), _blank_currency(str(row["currency"])))
        _add(bucket, "payables", 1)
        count_field = {
            "capture_discount": "capture_count",
            "pay_net": "pay_net_count",
            "stretch": "stretch_count",
        }[str(row["recommendation"])]
        _add(bucket, count_field, 1)
        _add(bucket, "payable_saving_cents", int(str(row["saving_vs_net_cents"])))
        capture = row["capture"]
        assert isinstance(capture, dict)
        if row["recommendation"] == "capture_discount":
            _add(bucket, "early_cash_out_cents", int(str(capture["paid_cents"])))
            _add(bucket, "cash_accelerated_cents", int(str(capture["paid_cents"])))
            _add(bucket, "discount_captured_cents", int(str(capture["discount_cents"])))
            _add(bucket, "early_financing_cents", int(str(capture["financing_cost_cents"])))
            _add(
                bucket,
                "cent_days_accelerated",
                int(str(capture["paid_cents"])) * int(str(capture["days_accelerated"])),
            )
        elif row["recommendation"] == "stretch":
            stretch = row["stretch"]
            assert isinstance(stretch, dict)
            _add(bucket, "cash_deferred_cents", int(str(row["invoice_cents"])))
            _add(
                bucket,
                "cent_days_deferred",
                int(str(row["invoice_cents"])) * int(str(stretch["stretch_days"])),
            )

    for raw in sales:
        label, terms = _item(raw, "sale", _SALE_KEYS, seen)
        try:
            row = lc_vs_open_account(**terms)
        except TypeError as exc:
            raise out_of_range(f"sale {label!r}: {exc}", field="sales") from exc
        row = {"label": label, **row}
        sale_rows.append(row)
        bucket = buckets.setdefault(str(row["currency"]), _blank_currency(str(row["currency"])))
        _add(bucket, "sales", 1)
        _add(bucket, f"{row['recommendation']}_count", 1)
        _add(bucket, "sale_saving_cents", int(str(row["saving_vs_open_account_cents"])))
        if row["recommendation"] == "lc":
            lc = row["lc"]
            assert isinstance(lc, dict)
            fees = int(str(lc["fee_cents"])) + int(str(lc["fixed_fee_cents"]))
            _add(bucket, "lc_fees_cents", fees)
            _add(bucket, "cash_accelerated_cents", int(str(row["invoice_cents"])))
            _add(
                bucket,
                "cent_days_accelerated",
                int(str(row["invoice_cents"])) * int(str(row["cash_days_saved_by_lc"])),
            )

    by_currency: dict[str, Payload] = {}
    for code in sorted(buckets):
        bucket = buckets[code]
        total = int(str(bucket["payable_saving_cents"])) + int(str(bucket["sale_saving_cents"]))
        bucket["total_saving_cents"] = total
        accelerated = int(str(bucket["cash_accelerated_cents"]))
        bucket["weighted_days_accelerated"] = (
            str(v.quantize(Decimal(str(bucket["cent_days_accelerated"])) / accelerated))
            if accelerated
            else None
        )
        by_currency[code] = bucket

    any_saving = any(int(str(b["total_saving_cents"])) > 0 for b in by_currency.values())
    return {
        "mode": "working_capital_optimisation",
        "verdict": "optimisation_available" if any_saving else "already_optimal",
        "payables": payable_rows,
        "sales": sale_rows,
        "by_currency": by_currency,
    }
