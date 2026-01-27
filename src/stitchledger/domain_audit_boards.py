"""Audit boards: final-inspection readiness and defect escapes.

Shipment readiness is a different question from inspector load:
whether open orders have a closed, accepted final inspection and
what defect exposure the packed remainder carries. These boards
aggregate the inspection ledger by order for that decision."""

from __future__ import annotations

from datetime import date

from stitchledger import domain_dispatch as dd
from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.domain_dispatch import OPEN_PO_WHERE
from stitchledger.errors import out_of_range
from stitchledger.store import Session


@board(
    "SELECT po.code AS po, po.ship_date,"  # noqa: S608
    " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship,"
    " (SELECT COUNT(*) FROM inspections i WHERE i.po_id = po.id"
    "   AND i.kind = 'final' AND i.status = 'closed' AND i.result = 'accept')"
    "   AS accepted_finals,"
    " (SELECT COUNT(*) FROM inspections i WHERE i.po_id = po.id"
    "   AND i.kind = 'final' AND i.status = 'closed' AND i.result = 'reject')"
    "   AS rejected_finals,"
    " (SELECT COUNT(*) FROM inspections i WHERE i.po_id = po.id"
    "   AND i.kind = 'final' AND i.status = 'open') AS open_finals"
    + dd.ORDER_FROM + OPEN_PO_WHERE + dd.ORDER_BY_SHIP_DATE,
    "po; ship_date; days_to_ship; accepted_finals; rejected_finals;"
    " open_finals;"
    " state='ready' if accepted_finals else 'rejected_unresolved' if rejected_finals"
    " else 'uninspected_urgent' if days_to_ship <= 14 else 'uninspected'",
    "'audit_not_ready' if n_state('rejected_unresolved')"
    " + n_state('uninspected_urgent') else 'audit_ready'",
    "open_orders=len(entries);"
    " urgent=n_state('rejected_unresolved') + n_state('uninspected_urgent');"
    " ready=n_state('ready')",
    params=("as_of",),
)
def final_audit_readiness(session: Session, *, as_of: date) -> None:
    """Open orders by final-inspection state ahead of shipment.

    An order shipping inside fourteen days with no closed final
    inspection is not ready however complete sewing looks; rejected
    finals without a later pass are named separately from uninspected.
    """


@board(
    "SELECT po.code AS po, b.code AS buyer, po.ship_date,"  # noqa: S608
    " COALESCE((SELECT SUM(c.quantity) FROM cartons c"
    "   WHERE c.po_id = po.id AND c.status != 'held'), 0) AS packed,"
    " COALESCE((SELECT SUM(i.sample_size) FROM inspections i"
    "   WHERE i.po_id = po.id AND i.kind IN ('final', 'pre_shipment')"
    "   AND i.status = 'closed'), 0) AS sampled,"
    " COALESCE((SELECT SUM(i.defects_found) FROM inspections i"
    "   WHERE i.po_id = po.id AND i.kind IN ('final', 'pre_shipment')"
    "   AND i.status = 'closed'), 0) AS defects,"
    " COALESCE((SELECT SUM(d.count) FROM defect_records d"
    "   JOIN inspections i ON i.id = d.inspection_id"
    "   WHERE i.po_id = po.id AND i.kind IN ('final', 'pre_shipment')"
    "   AND d.severity = 'critical'), 0) AS critical_defects"
    " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id" + OPEN_PO_WHERE +
    dd.ORDER_BY_SHIP_DATE,
    "po; buyer; ship_date; packed; sampled; defects_found=defects;"
    " _rate=defects / sampled if sampled else None;"
    " defect_rate_pct=q(_rate * 100) if _rate is not None else None;"
    " unsampled_packed=max(packed - sampled, 0);"
    " _expected=unsampled_packed * _rate if _rate is not None else None;"
    " expected_escapes=q(_expected) if _expected is not None else None;"
    " critical_defects;"
    " state='uninspected_packed' if packed and not sampled"
    "   else 'escape_risk'"
    "     if _expected is not None and _expected >= threshold"
    "   else 'escape_watch'"
    "     if _expected is not None and _expected >= 1"
    "   else 'contained' if packed else 'not_packed'",
    "'escape_risk_present' if n_state('escape_risk')"
    " else 'uninspected_packed_present' if n_state('uninspected_packed')"
    " else 'escape_watch_present' if n_state('escape_watch')"
    " else 'escapes_contained' if total('packed') else 'clear'",
    "escape_threshold=str(q(threshold)); open_orders=len(entries);"
    " escape_risk_orders=names_where('state', 'escape_risk', 'po');"
    " uninspected_packed_orders="
    "   names_where('state', 'uninspected_packed', 'po');"
    " total_expected_escapes=str(q(dec(sum("
    "   item['_expected'] for item in intermediates"
    "   if item['_expected'] is not None))));"
    " critical_defects=total('critical_defects')",
    sort_by="(expected_escapes is None,"
    " -expected_escapes if expected_escapes is not None else dec(0), po)",
)
def defect_escape_board(
    session: Session, *, as_of: date, escape_threshold: str = "5"
) -> dict[str, object]:
    """Expected defect escapes in packed quantity, per open order.

    A final inspection samples; the packed remainder ships unsampled.
    Expected escapes apply the closed-final defect rate to packed
    pieces beyond the sampled count, so an accepted lot with defects
    in sample still carries a priced exposure instead of a clean
    verdict. Packed orders with no closed final sample are named
    separately: their exposure is unknown, not zero. Critical defect
    records on final inspections are counted alongside, because one
    critical escape outweighs the rate arithmetic. The estimate is
    stated as such: multiple finals pool their samples, and packed
    quantity excludes held cartons.
    """
    threshold = v.parse_decimal(escape_threshold, "escape_threshold")
    if threshold <= 0:
        raise out_of_range("escape_threshold must be positive", field="escape_threshold")
    return {"threshold": threshold}
