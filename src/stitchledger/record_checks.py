"""Cross-entity update validators for the generic record engine.

Each validator receives one :class:`UpdateCheck` and states only
its own invariant; the floor and reassignment guard shapes live on
that value once. The registry must agree with the declared
validator set in the entity specs.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import NoReturn

from stitchledger.errors import refuse
from stitchledger.spec_types import UPDATE_VALIDATORS, Entity
from stitchledger.store import Row, Session, row_decimal, row_int, row_text


@dataclass(frozen=True)
class UpdateCheck:
    """One proposed update: stored row, merged row and changed fields.

    Validators receive this single value instead of five positional
    arguments, and the guard shapes they repeat (a floor the merged
    row may not cross, a reassignment locked by dependent records)
    live here once; each validator states only its own invariant.
    """

    session: Session
    entity: Entity
    current: Row
    merged: Row
    changed: frozenset[str]

    def guard(self, field_name: str, message: str, floor: object) -> NoReturn:
        refuse("update_guard",
            f"{self.entity.name} {field_name} {message}",
            entity=self.entity.name,
            field=field_name,
            floor=str(floor),
        )

    def floor(self, field_name: str, floor: int, label: str) -> None:
        if row_int(self.merged, field_name) < floor:
            self.guard(field_name, f"is below {label} {floor}", floor)

    def sql_floor(self, field_name: str, sql: str, label: str) -> int:
        """Floor from a dependent-row aggregate; returns the floor."""
        floor = self.session.scalar_int(sql, (row_int(self.current, "id"),))
        self.floor(field_name, floor, label)
        return floor

    def reassign(self, fields: tuple[str, ...], reason: str) -> None:
        moved = [name for name in fields if name in self.changed]
        if moved:
            self.guard(moved[0], f"cannot change once {reason}", reason)


Validator = Callable[[UpdateCheck], None]


def _exists(session: Session, sql: str, row_id: int) -> bool:
    return session.scalar_int(sql, (row_id,) * sql.count("?")) > 0


def _buyer_currency(check: UpdateCheck) -> None:
    # Every buyer-money amount hangs off a purchase order or an
    # invoice (LC milestones, penalties, debit notes and price
    # amendments all reference the order), so either dependent
    # locks the currency: redenominating would silently rewrite
    # the meaning of historical amounts, cancelled orders included.
    if "currency" in check.changed and _exists(check.session,
        "SELECT (SELECT COUNT(*) FROM purchase_orders WHERE buyer_id = ?)"
        " + (SELECT COUNT(*) FROM invoices WHERE buyer_id = ?) AS n",
        row_int(check.current, "id"), ):
        check.guard("currency", "cannot change with orders or invoices", "buyer-money records")


def _po_floor(check: UpdateCheck) -> None:
    po_id = row_int(check.current, "id")
    quantity = row_int(check.merged, "quantity")
    check.sql_floor("quantity",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM shipments"
        " WHERE po_id = ? AND status != 'cancelled'",
        "shipped pieces",
    )
    invoiced = check.session.scalar_int(
        "SELECT COALESCE(SUM(amount_cents), 0) AS n FROM invoices"
        " WHERE po_id = ? AND status != 'void'",
        (po_id,),
    )
    if quantity * row_int(check.merged, "unit_price_cents") < invoiced:
        field_name = "unit_price_cents" if "unit_price_cents" in check.changed else "quantity"
        check.guard(field_name, f"takes order value below invoiced {invoiced}", invoiced)
    if row_text(check.merged, "ship_date") < row_text(check.merged, "order_date"):
        check.guard("ship_date", "precedes the order date", check.merged["order_date"])


def _po_reassign(check: UpdateCheck) -> None:
    if not check.changed & {"buyer_id", "style_id"}:
        return
    po_id = row_int(check.current, "id")
    dependents = (
        "SELECT (SELECT COUNT(*) FROM invoices WHERE po_id = ?)"
        " + (SELECT COUNT(*) FROM shipments WHERE po_id = ?)"
        " + (SELECT COUNT(*) FROM production_entries WHERE po_id = ?)"
        " + (SELECT COUNT(*) FROM inspections WHERE po_id = ?)"
        " + (SELECT COUNT(*) FROM cut_plans WHERE po_id = ?) AS n"
    )
    row = check.session.fetch_aggregate(dependents, (po_id, po_id, po_id, po_id, po_id))
    if row_int(row, "n") > 0 or row_text(check.current, "status") in (
        "shipped", "closed", "cancelled"
    ):
        check.reassign(("buyer_id", "style_id"), "dependent records exist")


def _roll_floor(check: UpdateCheck) -> None:
    length = row_decimal(check.merged, "length_m")
    inspected = check.merged.get("inspected_m")
    if inspected is not None and length < Decimal(str(inspected)):
        check.guard("length_m", f"is below inspected metres {inspected}", inspected)
    reserved_row = check.session.fetch_aggregate(
        "SELECT dec_sum(metres) AS total FROM reservations"
        " WHERE roll_id = ? AND status IN ('held', 'issued')",
        (row_int(check.current, "id"),),
    )
    reserved = reserved_row["total"]
    if reserved is not None and length < Decimal(str(reserved)):
        check.guard("length_m", f"is below reserved metres {reserved}", reserved)


def _invoice_floor(check: UpdateCheck) -> None:
    paid = row_int(check.merged, "paid_cents")
    check.floor("amount_cents", paid, "paid cents")
    if paid > 0 or row_text(check.current, "status") in ("part_paid", "paid"):
        check.reassign(("buyer_id", "po_id"), "payment has been recorded")
    order = check.session.fetchone(
        "SELECT buyer_id FROM purchase_orders WHERE id = ?", (row_int(check.merged, "po_id"),)
    )
    if order is not None and row_int(order, "buyer_id") != row_int(check.merged, "buyer_id"):
        check.guard("buyer_id", "does not match the order buyer", order["buyer_id"])
    if row_text(check.merged, "due_date") < row_text(check.merged, "issued_date"):
        check.guard("due_date", "precedes the issued date", check.merged["issued_date"])


def _subcontract_floor(check: UpdateCheck) -> None:
    accounted = row_int(check.merged, "received_qty") + row_int(check.merged, "rejected_qty")
    check.floor("quantity", accounted, "received plus rejected")
    if row_text(check.current, "status") not in ("sent", "cancelled"):
        check.reassign(("po_id", "vendor"), "goods have moved")


def _cutplan_floor(check: UpdateCheck) -> None:
    bundled = check.sql_floor("planned_qty",
        "SELECT COALESCE(SUM(quantity), 0) AS n FROM bundles WHERE cut_plan_id = ?",
        "bundled pieces",
    )
    if bundled > 0:
        check.reassign(("po_id",), "bundles are cut against it")


def _bundle_quantity(check: UpdateCheck) -> None:
    # Only live rework constrains the bundle: a done or scrapped
    # order is history, and shrinking below its pieces is honest.
    check.sql_floor("quantity",
        "SELECT COALESCE(MAX(quantity), 0) AS n FROM rework_orders"
        " WHERE bundle_id = ? AND status IN ('open', 'in_progress')",
        "open rework pieces",
    )
    if row_text(check.current, "stage") != "cut":
        check.reassign(("cut_plan_id",), "the bundle has left cutting")


def _line_roster(check: UpdateCheck) -> None:
    check.sql_floor("operators",
        "SELECT COUNT(*) AS n FROM line_operators WHERE line_id = ? AND status = 'active'",
        "active roster",
    )


def _inspection_floor(check: UpdateCheck) -> None:
    check.floor("lot_size", row_int(check.merged, "sample_size"), "sample size")
    if row_text(check.current, "result") != "pending":
        check.reassign(("po_id", "kind"), "a result is recorded")


def _carton_reassign(check: UpdateCheck) -> None:
    linked = _exists(
        check.session, "SELECT COUNT(*) AS n FROM shipment_cartons WHERE carton_id = ?",
        row_int(check.current, "id"),
    )
    if linked or row_text(check.current, "status") == "shipped":
        check.reassign(("po_id", "quantity"), "the carton is shipped")


def _shipment_floor(check: UpdateCheck) -> None:
    cartoned = check.sql_floor("quantity",
        "SELECT COALESCE(SUM(c.quantity), 0) AS n FROM shipment_cartons sc"
        " JOIN cartons c ON c.id = sc.carton_id WHERE sc.shipment_id = ?",
        "cartoned pieces",
    )
    if cartoned > 0 or row_text(check.current, "status") in ("in_transit", "delivered"):
        check.reassign(("po_id",), "cartons are loaded against it")


def _lc_terms(check: UpdateCheck) -> None:
    if row_text(check.current, "status") in ("claimed", "paid"):
        check.reassign(("po_id", "pct_bp"), "the milestone is claimed")
    others = check.session.scalar_int(
        "SELECT COALESCE(SUM(pct_bp), 0) AS n FROM lc_milestones WHERE po_id = ? AND id != ?",
        (row_int(check.merged, "po_id"), row_int(check.current, "id")),
    )
    if others + row_int(check.merged, "pct_bp") > 10000:
        check.guard("pct_bp", "takes LC shares over 100 percent", 10000 - others)


def _penalty_reassign(check: UpdateCheck) -> None:
    if row_text(check.current, "status") in ("invoiced", "settled", "waived"):
        check.reassign(("po_id", "week_no"), "the accrual is decided")


def _debit_reassign(check: UpdateCheck) -> None:
    if row_int(check.merged, "paid_cents") > 0 or row_text(check.current, "status") == "settled":
        check.reassign(("po_id",), "payment has been recorded")


def _sample_reassign(check: UpdateCheck) -> None:
    if row_text(check.current, "status") in ("approved", "rejected") or check.current.get(
        "decision_date"
    ):
        check.reassign(("style_id", "po_id"), "a decision is recorded")
    if row_text(check.merged, "due_date") < row_text(check.merged, "sent_date"):
        check.guard("due_date", "precedes the sent date", check.merged["sent_date"])


def other_active_admins(session: Session, actor_id: int) -> int:
    return session.scalar_int( "SELECT COUNT(*) AS n FROM actors WHERE role = 'admin'"
        " AND status = 'active' AND id != ?",
        (actor_id,),
    )


def _last_admin(check: UpdateCheck) -> None:
    """Demoting the last active admin would lock out administration."""
    if ( "role" in check.changed
        and row_text(check.current, "role") == "admin"
        and row_text(check.current, "status") == "active"
        and other_active_admins(check.session, row_int(check.current, "id")) == 0 ):
        refuse("last_admin", "the last active admin cannot be demoted",
            actor=check.current["code"])


UPDATE_VALIDATOR_FNS: dict[str, Validator] = {
    "buyer_currency": _buyer_currency,
    "bundle_quantity": _bundle_quantity,
    "carton_reassign": _carton_reassign,
    "cutplan_floor": _cutplan_floor,
    "debit_reassign": _debit_reassign,
    "inspection_floor": _inspection_floor,
    "invoice_floor": _invoice_floor,
    "last_admin": _last_admin,
    "lc_terms": _lc_terms,
    "line_roster": _line_roster,
    "penalty_reassign": _penalty_reassign,
    "po_floor": _po_floor,
    "po_reassign": _po_reassign,
    "roll_floor": _roll_floor,
    "sample_reassign": _sample_reassign,
    "shipment_floor": _shipment_floor,
    "subcontract_floor": _subcontract_floor,
}
if set(UPDATE_VALIDATOR_FNS) != set(UPDATE_VALIDATORS):
    raise RuntimeError("update validator registry disagrees with the declared set")
