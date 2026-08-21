"""Inventory ageing depth: fabric and trim buckets, obsolescence provision.

The fabric ageing board prices rolls by receipt age, but the balance
sheet question is wider: trim lots age too, and both kinds need an
obsolescence provision stated in exact cents, not a share alone.
This module is the ``--ageing`` mode of ``fabric ageing``: without
the switch the original fabric-only board answers unchanged, with it
fabric rolls and trim lots share one bucket ladder and one provision
policy. Fabric provision runs ahead of trim at every age because
shade and width obsolesce faster than generic labels and zips, while
style-specific trim still provisions, just later.

Provision is rounded per lot, half-up to the cent, then summed: a
bucket-level rounding would let many small lots each escape a cent
the per-lot policy charges, and the total would not reconcile to the
lots an auditor samples. Gross, provision and net are stated per
kind and combined, so ``gross - provision = net`` holds exactly at
every level. Nothing here writes; the provision is a report figure,
never a posting.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_stock_ageing import fabric_ageing
from stitchledger.render import Payload, dated_payload
from stitchledger.store import Session, row_decimal, row_int

# One bucket ladder for both kinds: (oldest age in days, label). The
# final bucket is open-ended. Boundaries are inclusive at the top, so
# a lot exactly 30 days old is current and day 31 starts provisioning.
BUCKETS: tuple[tuple[int | None, str], ...] = (
    (30, "0_30_days"),
    (90, "31_90_days"),
    (180, "91_180_days"),
    (365, "181_365_days"),
    (None, "over_365_days"),
)

# Obsolescence provision per bucket, basis points of lot value,
# aligned with BUCKETS by position. Fabric leads trim at every rung.
PROVISION_BP: dict[str, tuple[int, ...]] = {
    "fabric": (0, 500, 1500, 4000, 7500),
    "trim": (0, 200, 1000, 2500, 5000),
}


def bucket_index(age_days: int) -> int:
    """Bucket position for an age; future-dated lots land in bucket 0.

    A negative age is a data problem, not a younger lot, so callers
    count future-dated lots separately instead of the clamp hiding
    them; the bucket itself stays the current one either way.
    """
    for index, (limit, _label) in enumerate(BUCKETS):
        if limit is None or age_days <= limit:
            return index
    raise AssertionError("open-ended final bucket always matches")


def provision_cents(value_cents: int, provision_bp: int) -> int:
    """Exact per-lot provision: half-up to the cent, integer arithmetic.

    ``(value * bp + 5000) // 10000`` is exact for the non-negative
    values inventory carries; no float or Decimal context can move
    a half-cent boundary.
    """
    if value_cents < 0 or provision_bp < 0:
        raise ValueError("provision inputs must be non-negative")
    return (value_cents * provision_bp + 5000) // 10000


@dataclass(frozen=True)
class _Lot:
    kind: str
    code: str
    item_code: str
    age_days: int
    quantity: Decimal
    value_cents: int
    priced: bool = True

    @property
    def bucket(self) -> int:
        return bucket_index(self.age_days)

    @property
    def provision_bp(self) -> int:
        return PROVISION_BP[self.kind][self.bucket]

    @property
    def provision(self) -> int:
        return provision_cents(self.value_cents, self.provision_bp)


def _lot_date(stored: object, created_at: object, field: str) -> date:
    """Receipt date when recorded, else the creation date.

    Trim lots carry no receipt date, and older fabric rolls may not
    either; creation is the earliest date the ledger can prove the
    lot existed, so ageing from it never overstates age.
    """
    text = str(stored or "")
    return v.parse_date(text if text else str(created_at)[:10], field)


def _fabric_lots(session: Session, as_of: date) -> list[_Lot]:
    prices = {
        str(row["item_code"]): row_int(row, "price")
        for row in session.fetchall(
            "SELECT item_code, MAX(unit_cost_cents) AS price FROM bom_lines"
            " WHERE item_kind = 'fabric' GROUP BY item_code"
        )
    }
    lots: list[_Lot] = []
    for row in session.fetchall(
        "SELECT code, fabric_code, length_m, received_date, created_at"
        " FROM fabric_rolls WHERE status NOT IN ('exhausted', 'rejected')"
        " ORDER BY code"
    ):
        metres = row_decimal(row, "length_m")
        price = prices.get(str(row["fabric_code"]))
        # An unpriced fabric code values at zero but is counted, so a
        # missing BOM price never silently understates the provision.
        value = int(v.quantize(metres * price, "1")) if price is not None else 0
        lots.append(
            _Lot(
                kind="fabric",
                code=str(row["code"]),
                item_code=str(row["fabric_code"]),
                age_days=(
                    as_of - _lot_date(row["received_date"], row["created_at"], "received_date")
                ).days,
                quantity=metres,
                value_cents=value,
                priced=price is not None,
            )
        )
    return lots


def _trim_lots(session: Session, as_of: date) -> list[_Lot]:
    lots: list[_Lot] = []
    for row in session.fetchall(
        "SELECT code, item_code, quantity, unit_cost_cents, created_at"
        " FROM trim_stock WHERE status != 'exhausted' ORDER BY code"
    ):
        units = row_int(row, "quantity")
        lots.append(
            _Lot(
                kind="trim",
                code=str(row["code"]),
                item_code=str(row["item_code"]),
                age_days=(as_of - _lot_date("", row["created_at"], "created_at")).days,
                quantity=Decimal(units),
                value_cents=units * row_int(row, "unit_cost_cents"),
            )
        )
    return lots


def _summarise(kind: str, unit: str, lots: list[_Lot]) -> Payload:
    """Bucket rows and totals for one kind, reconciling exactly."""
    rows: list[Payload] = []
    for index, (_limit, label) in enumerate(BUCKETS):
        in_bucket = [lot for lot in lots if lot.bucket == index]
        gross = sum(lot.value_cents for lot in in_bucket)
        provision = sum(lot.provision for lot in in_bucket)
        rows.append(
            {
                "bucket": label,
                "lots": len(in_bucket),
                "quantity": str(v.quantize(sum((lot.quantity for lot in in_bucket), Decimal(0)))),
                "gross_cents": gross,
                "provision_bp": PROVISION_BP[kind][index],
                "provision_cents": provision,
                "net_cents": gross - provision,
            }
        )
    gross = sum(lot.value_cents for lot in lots)
    provision = sum(lot.provision for lot in lots)
    weighted_age = (
        v.quantize(Decimal(sum(lot.age_days * lot.value_cents for lot in lots)) / gross)
        if gross
        else Decimal("0.00")
    )
    summary: Payload = {
        "unit": unit,
        "buckets": rows,
        "lots": len(lots),
        "gross_cents": gross,
        "provision_cents": provision,
        "net_cents": gross - provision,
        "provision_share_pct": v.percent_text(provision, gross),
        "value_weighted_age_days": str(weighted_age),
    }
    if kind == "fabric":
        summary["unpriced_lots"] = sum(1 for lot in lots if not lot.priced)
    return summary


def inventory_ageing(session: Session, *, as_of: date) -> Payload:
    """Combined fabric and trim ageing with obsolescence provision."""
    fabric_lots = _fabric_lots(session, as_of)
    trim_lots = _trim_lots(session, as_of)
    fabric = _summarise("fabric", "metre", fabric_lots)
    trim = _summarise("trim", "piece", trim_lots)
    gross = row_int(fabric, "gross_cents") + row_int(trim, "gross_cents")
    provision = row_int(fabric, "provision_cents") + row_int(trim, "provision_cents")
    oldest = sorted(
        fabric_lots + trim_lots,
        key=lambda lot: (-lot.age_days, -lot.value_cents, lot.kind, lot.code),
    )[:10]
    return dated_payload(
        as_of,
        mode="inventory_ageing",
        fabric=fabric,
        trim=trim,
        gross_cents=gross,
        provision_cents=provision,
        net_cents=gross - provision,
        provision_share_pct=v.percent_text(provision, gross),
        future_dated_lots=sum(1 for lot in fabric_lots + trim_lots if lot.age_days < 0),
        oldest_lots=[
            {
                "kind": lot.kind,
                "code": lot.code,
                "item_code": lot.item_code,
                "age_days": lot.age_days,
                "bucket": BUCKETS[lot.bucket][1],
                "gross_cents": lot.value_cents,
                "provision_cents": lot.provision,
                "net_cents": lot.value_cents - lot.provision,
            }
            for lot in oldest
        ],
        verdict="provision_required" if provision else "current",
    )


def fabric_ageing_board(session: Session, *, as_of: date, ageing: bool = False) -> Payload:
    """Fabric rolls and value by receipt-age bucket.

    With ``--ageing`` the board widens to the whole inventory:
    fabric and trim ageing buckets with an exact-cents obsolescence
    provision. Without it the fabric-only board answers as before.
    """
    if ageing:
        return inventory_ageing(session, as_of=as_of)
    return fabric_ageing(session, as_of=as_of)
