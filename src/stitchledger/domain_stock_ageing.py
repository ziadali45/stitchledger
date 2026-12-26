"""Stock ageing and cover: fabric value at risk, trim surplus, remnants.

Inventory value alone hides age: fabric received six months ago ties
up cash and risks shade obsolescence even though the ledger value is
unchanged. Ageing buckets price that risk from BOM fabric costs.
Trim cover nets stock against open-order BOM demand so surplus labels
and shortfall zips show in the same answer. Remnants are grouped into
usable lots so cutting can plan small orders from leftovers instead
of opening new rolls.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload, dated_payload
from stitchledger.store import Session, row_decimal, row_int

AGE_BUCKETS = ((30, "0_30_days"), (90, "31_90_days"), (180, "91_180_days"))


def _fabric_prices(session: Session) -> dict[str, int]:
    _fabric_prices_rows = session.fetchall(
        "SELECT item_code, MAX(unit_cost_cents) AS price FROM bom_lines"
        " WHERE item_kind = 'fabric' GROUP BY item_code"
    )
    return {str(row["item_code"]): row_int(row, "price") for row in _fabric_prices_rows}


def fabric_ageing(session: Session, *, as_of: date) -> Payload:
    """Fabric rolls and value by receipt-age bucket."""
    prices = _fabric_prices(session)
    fabric_ageing_rows = session.fetchall(
        "SELECT code, fabric_code, colour, length_m, received_date, status"
        " FROM fabric_rolls WHERE status != 'exhausted' AND received_date != ''"
        " ORDER BY received_date, code"
    )
    buckets: dict[str, dict[str, object]] = {
        name: {"bucket": name, "rolls": 0, "metres": Decimal(0), "value_cents": 0}
        for _, name in AGE_BUCKETS
    }
    buckets["over_180_days"] = {
        "bucket": "over_180_days",
        "rolls": 0,
        "metres": Decimal(0),
        "value_cents": 0,
    }
    oldest: list[Payload] = []
    for row in fabric_ageing_rows:
        age = max((as_of - v.parse_date(row["received_date"], "received_date")).days, 0)
        name = next(
            (label for fabric_ageing_limit, label in AGE_BUCKETS if age <= fabric_ageing_limit),
            "over_180_days",
        )
        metres = row_decimal(row, "length_m")
        fabric_ageing_value = int(
            (metres * prices.get(str(row["fabric_code"]), 0)).quantize(Decimal("1"))
        )
        bucket = buckets[name]
        bucket["rolls"] = row_int(bucket, "rolls") + 1
        bucket["metres"] = Decimal(str(bucket["metres"])) + metres
        bucket["value_cents"] = row_int(bucket, "value_cents") + fabric_ageing_value
        if age > 180 and len(oldest) < 10:
            oldest.append(
                {
                    "code": row["code"],
                    "fabric_code": row["fabric_code"],
                    "colour": row["colour"],
                    "age_days": age,
                    "metres": str(metres),
                    "value_cents": fabric_ageing_value,
                }
            )
    total_value = sum(row_int(bucket, "value_cents") for bucket in buckets.values())
    aged_value = row_int(buckets["over_180_days"], "value_cents")
    rendered = [
        {**bucket, "metres": str(v.quantize(Decimal(str(bucket["metres"])), "0.01"))}
        for bucket in buckets.values()
    ]
    return dated_payload(
        as_of,
        buckets=rendered,
        total_value_cents=total_value,
        aged_value_cents=aged_value,
        aged_share_pct=v.percent_text(aged_value, total_value),
        oldest=oldest,
        verdict="aged" if total_value and aged_value * 10 > total_value else "current",
    )


def trim_cover(session: Session) -> BoardResult:
    """Trim stock against open-order BOM demand, surplus and shortfall.

    Demand explodes BOM trim lines over open orders with wastage; the
    same item can be surplus for one buyer programme and short for the
    next, so both numbers are stated per item.
    """
    trim_cover_rows = session.fetchall(
        "SELECT b.item_code,"
        " dec_sum(dec_div(dec_mul(po.quantity, b.consumption,"
        "   10000 + b.wastage_bp), 10000)) AS demand,"
        " COALESCE((SELECT SUM(t.quantity) FROM trim_stock t"
        "   WHERE t.item_code = b.item_code AND t.status != 'depleted'), 0) AS stock,"
        " MAX(b.unit) AS unit, MAX(b.unit_cost_cents) AS unit_cost_cents"
        " FROM bom_lines b"
        " JOIN purchase_orders po ON po.style_id = b.style_id"
        " WHERE b.item_kind != 'fabric' AND po.status IN ('confirmed', 'in_production')"
        " GROUP BY b.item_code ORDER BY b.item_code"
    )
    items: list[Payload] = []
    for row in trim_cover_rows:
        demand = Decimal(str(row["demand"] or 0)).quantize(Decimal("0.01"))
        stock = row_int(row, "stock")
        shortfall = max(demand - stock, Decimal(0))
        surplus = max(Decimal(stock) - demand, Decimal(0))
        items.append(
            {
                "item_code": row["item_code"],
                "unit": row["unit"],
                "demand": str(demand),
                "stock": stock,
                "shortfall": str(shortfall),
                "surplus": str(surplus),
                "surplus_value_cents": int(
                    (surplus * row_int(row, "unit_cost_cents")).quantize(Decimal("1"))
                ),
                "verdict": "short" if shortfall > 0 else "covered",
            }
        )
    short = [str(item["item_code"]) for item in items if item["verdict"] == "short"]
    return ("short" if short else "covered"), {
        "items": items,
        "short_items": short,
        "surplus_value_cents": sum(row_int(item, "surplus_value_cents") for item in items),
    }


def remnant_plan(session: Session, *, min_metres: str) -> BoardResult:
    """Available remnants grouped into usable lots above a minimum length.

    Remnants below the minimum are waste unless a small order takes
    them; the plan states usable metres and the below-minimum share so
    cutting knows what leftovers can actually cover.
    """
    minimum = v.decimal_range(min_metres, "min_metres", "0", "100000", allow_zero=True)
    remnant_rows = session.fetchall(
        "SELECT fr.fabric_code, r.colour, r.shade_lot, r.metres, r.code"
        " FROM remnants r JOIN fabric_rolls fr ON fr.id = r.roll_id"
        " WHERE r.status = 'available'"
        " ORDER BY fr.fabric_code, r.colour, r.metres COLLATE DEC DESC"
    )
    groups: dict[tuple[str, str, str], dict[str, object]] = {}
    usable = Decimal(0)
    below = Decimal(0)
    for row in remnant_rows:
        metres = row_decimal(row, "metres")
        key = (str(row["fabric_code"]), str(row["colour"]), str(row["shade_lot"]))
        group = groups.setdefault(
            key,
            {
                "fabric_code": key[0],
                "colour": key[1],
                "shade_lot": key[2],
                "remnants": 0,
                "usable_metres": Decimal(0),
                "largest_metres": Decimal(0),
            },
        )
        group["remnants"] = row_int(group, "remnants") + 1
        if metres >= minimum:
            group["usable_metres"] = Decimal(str(group["usable_metres"])) + metres
            usable += metres
        else:
            below += metres
        if metres > Decimal(str(group["largest_metres"])):
            group["largest_metres"] = metres
    rendered = [
        {
            **group,
            "usable_metres": str(v.quantize(Decimal(str(group["usable_metres"])), "0.01")),
            "largest_metres": str(group["largest_metres"]),
        }
        for group in groups.values()
    ]
    remnant_plan_total = usable + below
    return ("usable" if usable > 0 else "none_usable"), Payload(
        {
            "min_metres": str(minimum),
            "groups": rendered,
            "usable_metres": str(v.quantize(usable, "0.01")),
            "below_minimum_metres": str(v.quantize(below, "0.01")),
            "below_minimum_pct": v.percent_text(int(below * 100), int(remnant_plan_total * 100))
            if remnant_plan_total
            else "0.00",
        }
    )
