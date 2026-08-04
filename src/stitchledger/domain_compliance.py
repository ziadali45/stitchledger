"""Compliance rules: chemical limits, composition labels, CAPA closure.

A chemical result is judged against the active restriction for that
substance and unit; no restriction on file is a negative answer, not a
silent pass. A composition label must sum to 100 percent within
rounding tolerance and list fibres in descending order. An audit
finding closes only when every CAPA action is verified.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import cast

from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.errors import StitchError, bad_transition, refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int

CARE_SYMBOLS = frozenset(
    {
        "wash_30",
        "wash_40",
        "wash_60",
        "do_not_bleach",
        "tumble_low",
        "tumble_medium",
        "iron_low",
        "iron_medium",
        "iron_high",
        "dry_clean",
        "do_not_dry_clean",
        "line_dry",
    }
)


def chemical_check(
    session: Session, *, substance: str, result: object, unit: str = "mg/kg") -> BoardResult:
    """Judge one lab result against the active restriction on file."""
    substance = v.require_text(substance, "substance", max_len=100)
    chemical_check_value = v.decimal_range(result, "result", "0", "1000000")
    chemical_row = session.fetchone(
        "SELECT code, limit_value, applies_to FROM chemical_restrictions"
        " WHERE substance = ? AND unit = ? AND status = 'active' ORDER BY id DESC",
        (substance, unit),
    )
    if chemical_row is None:
        return "no_restriction", Payload(
            {
                "substance": substance,
                "result": str(chemical_check_value),
                "unit": unit,
                "restriction": None,
            }
        )
    chemical_check_limit = row_decimal(chemical_row, "limit_value")
    return ("pass" if chemical_check_value <= chemical_check_limit else "fail"), {
        "substance": substance,
        "result": str(chemical_check_value),
        "unit": unit,
        "restriction": chemical_row["code"],
        "limit": str(chemical_check_limit),
        "applies_to": chemical_row["applies_to"],
        "margin": str(v.quantize(chemical_check_limit - chemical_check_value, "0.0001")),
        "utilisation_pct": str(
            v.quantize(chemical_check_value * 100 / chemical_check_limit, "0.01")
        )
        if chemical_check_limit
        else "0",
    }


def composition_label(
    session: Session, style_id: int, *, components: str, origin: str, care: str = ""
) -> BoardResult:
    """Validate a fibre-composition label for one style.

    Components arrive as ``cotton:60,polyester:40``. The label is
    printable only when shares sum to 100 within 0.5, fibres descend by
    share, an origin country is present and every care symbol is known.
    Problems are listed, not raised, so a merchandiser sees all fixes
    in one pass; the verdict drives the exit code.
    """
    label_style = fetch_record(session, "style", style_id)
    problems: list[str] = []
    fibres: list[tuple[str, Decimal]] = []
    seen: set[str] = set()
    for part in components.split(","):
        name, _, composition_label_share = part.partition(":")
        name = name.strip().lower()
        if not name or name in seen:
            problems.append(f"duplicate or blank fibre in {part!r}")
            continue
        seen.add(name)
        try:
            composition_label_value = v.parse_decimal(composition_label_share.strip(), "share")
        except StitchError:
            problems.append(f"share for {name} is not a number")
            continue
        if composition_label_value <= 0 or composition_label_value > 100:
            problems.append(f"share for {name} must be positive and at most 100")
        fibres.append((name, composition_label_value))
    composition_label_total = sum(
        (composition_label_share for _, composition_label_share in fibres), Decimal(0)
    )
    if abs(composition_label_total - Decimal(100)) > Decimal("0.5"):
        problems.append(f"shares sum to {composition_label_total}, not 100")
    shares = [composition_label_share for _, composition_label_share in fibres]
    if shares != sorted(shares, reverse=True):
        problems.append("fibres must list in descending share order")
    origin = origin.strip()
    if not origin:
        problems.append("country of origin is required")
    care_symbols = [symbol.strip() for symbol in care.split(",") if symbol.strip()]
    unknown = [symbol for symbol in care_symbols if symbol not in CARE_SYMBOLS]
    if unknown:
        problems.append(f"unknown care symbols: {', '.join(unknown)}")
    label = ", ".join(
        f"{composition_label_share}% {name}" for name, composition_label_share in fibres
    )
    return ("printable" if not problems else "fix_label"), { "style": label_style["code"],
        "label": label,
        "origin": origin,
        "care": care_symbols,
        "total_pct": str(composition_label_total),
        "problems": problems,
    }


def capa_status(session: Session, finding_id: int, *, as_of: date) -> BoardResult:
    """CAPA actions for one finding: progress, overdue, closability."""
    finding = fetch_record(session, "audit-finding", finding_id)
    capa_status_rows = session.fetchall(
        "SELECT code, action, owner, due_date, status, evidence FROM capa_actions"
        " WHERE finding_id = ? ORDER BY due_date, id",
        (finding_id,),
    )
    overdue = [ row["code"]
        for row in capa_status_rows
        if row["status"] not in {"done", "verified"}
        and v.parse_date(row["due_date"], "due_date") < as_of
    ]
    verified = sum(1 for row in capa_status_rows if row["status"] == "verified")
    return ("closable" if capa_status_rows and verified == len(capa_status_rows) else "open"), {
        "finding": finding["code"],
        "finding_status": finding["status"],
        "severity": finding["severity"],
        "actions": len(capa_status_rows),
        "verified": verified,
        "overdue": overdue,
        "rows": capa_status_rows,
        "closable": bool(capa_status_rows) and verified == len(capa_status_rows),
    }


capa_overdue = board_row(
    "capa_overdue",
    "SELECT c.code, c.action, c.owner, c.due_date, c.status,"
    " f.code AS finding, f.severity FROM capa_actions c"
    " JOIN audit_findings f ON f.id = c.finding_id"
    " WHERE c.status NOT IN ('done', 'verified') AND c.due_date < ?"
    " ORDER BY CASE f.severity WHEN 'critical' THEN 0"
    "   WHEN 'major' THEN 1 ELSE 2 END, c.due_date",
    "code; action; owner; due_date; status; finding; severity;"
    " days_overdue=days_since(due_date)",
    "'overdue' if entries else 'clear'",
    "overdue=len(entries)",
    doc="Every overdue CAPA action across findings, worst severity first.",
)


def close_finding(session: Session, key: object, *, actor: str) -> Payload:
    """Close an audit finding only when all CAPA actions are verified."""
    with session.transaction():
        finding = fetch_record(session, "audit-finding", key)
        if finding["status"] == "closed":
            raise bad_transition("audit-finding is already closed")
        close_finding_rows = session.fetchall(
            "SELECT status FROM capa_actions WHERE finding_id = ?", (row_int(finding, "id"),)
        )
        if close_finding_rows and any(row["status"] != "verified" for row in close_finding_rows):
            open_actions = sum(1 for row in close_finding_rows if row["status"] != "verified")
            refuse("capa_incomplete",
                f"{open_actions} CAPA action(s) are not verified; finding stays open",
                open_actions=open_actions,
            )
        session.transition("audit_findings", row_int(finding, "id"), "closed",
            action="audit-finding.close", expect_status=str(finding["status"]),
        )
        result = fetch_record(session, "audit-finding", row_int(finding, "id"))
        result["capa_actions"] = len(close_finding_rows)
        return result


def verify_capa(session: Session, key: object, *, actor: str) -> Payload:
    """Verify a CAPA action only from done with recorded evidence."""
    with session.transaction():
        action = fetch_record(session, "capa-action", key)
        if action["status"] != "done":
            raise bad_transition(f"capa-action cannot move {action['status']} -> verified",
                **{"from": str(action["status"]), "to": "verified"},
            )
        if not str(action["evidence"] or "").strip():
            refuse("evidence_required",
                "CAPA verification needs recorded evidence; update evidence first",
                capa_action=str(action["code"]),
            )
        session.transition("capa_actions", row_int(action, "id"), "verified",
            action="capa-action.verify", expect_status="done",
        )
        return fetch_record(session, "capa-action", row_int(action, "id"))


# --- Compliance dependency graph -------------------------------------------
# Certificates carry no buyer, so a kind on file gates every open order
# factory-wide; findings gate their buyer, or every buyer when buyer_id
# is null; CAPA actions are the leaves under a finding. Only kinds on
# file gate: no required-kind list is stored, so a kind never recorded
# is not invented as a requirement.

_OPEN_ORDER_STATUSES = ("confirmed", "in_production")
# A certificate covers [issued_date, expiry_date] inclusive only while
# its stored status is live: revoked evidence is withdrawn, and an
# expired status is not revived by a future expiry date someone left.
_COVERING_STATUSES = frozenset({"valid", "expiring"})
_SEVERITY_RANK = {"critical": 0, "major": 1, "minor": 2}


def _merged_cover(certs: list[Payload]) -> list[tuple[date, date]]:
    """Continuous cover intervals for one kind, adjacent days merged."""
    intervals = sorted(
        (
            v.parse_date(cert["issued_date"], "issued_date"),
            v.parse_date(cert["expiry_date"], "expiry_date"),
        )
        for cert in certs
        if cert["status"] in _COVERING_STATUSES
    )
    merged: list[tuple[date, date]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _kind_summary(kind: str, certs: list[Payload], as_of: date) -> Payload:
    """One kind's cover at as_of and its first uncovered date.

    The first uncovered date is the start of the gap containing as_of,
    or of the next gap when as_of is covered: the exact day cover
    lapses if nothing renews, which may already be past. It is null
    when no covering interval ever started (revoked-only, expired
    status, or only future-issued), because no lapse date is stored.
    """
    merged = _merged_cover(certs)
    covering = next((iv for iv in merged if iv[0] <= as_of <= iv[1]), None)
    previous = [iv for iv in merged if iv[1] < as_of]
    if covering is not None:
        first_uncovered: date | None = covering[1] + timedelta(days=1)
    elif previous:
        first_uncovered = previous[-1][1] + timedelta(days=1)
    else:
        first_uncovered = None
    # The renewal after the gap, whether the gap is current or the
    # next one: an interval starting after the first uncovered day.
    renewal = next(
        (iv[0] for iv in merged if first_uncovered is not None and iv[0] > first_uncovered),
        None,
    )
    if renewal is None and first_uncovered is None and merged:
        renewal = merged[0][0]
    return {
        "kind": kind,
        "certificates": [cert["code"] for cert in certs],
        "covers_as_of": covering is not None,
        "continuous_cover_until": covering[1].isoformat() if covering else None,
        "next_cover_from": renewal.isoformat() if renewal else None,
        "first_uncovered_date": first_uncovered.isoformat() if first_uncovered else None,
    }


def _certificate_blocker(
    kind: str, certs: list[Payload], order_code: str, effective: date
) -> Payload | None:
    """Blocker when no certificate of this kind covers the ship date."""
    live = [cert for cert in certs if cert["status"] in _COVERING_STATUSES]
    issued = [
        cert for cert in live if v.parse_date(cert["issued_date"], "issued_date") <= effective
    ]
    if any(v.parse_date(cert["expiry_date"], "expiry_date") >= effective for cert in issued):
        return None
    issued_codes = {cert["code"] for cert in issued}
    future = [cert for cert in live if cert["code"] not in issued_codes]
    cover_until = max(
        (v.parse_date(cert["expiry_date"], "expiry_date") for cert in issued), default=None
    )
    if not live and all(cert["status"] == "revoked" for cert in certs):
        reason = "revoked_only"
    elif not live:
        reason = "certificate_status_expired"
    elif cover_until is not None and future:
        reason = "coverage_gap"
    elif cover_until is not None:
        reason = "expired_before_shipment"
    else:
        reason = "not_yet_issued"
    # The nearest certificate is the one whose lapse (or late issue)
    # the renewal has to beat, so the chain names it, not the kind.
    if issued:
        nearest = max(issued, key=lambda cert: str(cert["expiry_date"]))
    elif future:
        nearest = min(future, key=lambda cert: str(cert["issued_date"]))
    else:
        nearest = max(certs, key=lambda cert: str(cert["expiry_date"]))
    return {
        "type": "certificate_kind",
        "code": kind,
        "blocking": True,
        "reason": reason,
        "chain": [
            f"order:{order_code}",
            f"certificate_kind:{kind}",
            f"certificate:{nearest['code']}",
        ],
        "nearest_certificate": nearest["code"],
        "certificates": [
            {
                "code": cert["code"],
                "issuer": cert["issuer"],
                "issued_date": cert["issued_date"],
                "expiry_date": cert["expiry_date"],
                "status": cert["status"],
            }
            for cert in certs
        ],
        "cover_until": cover_until.isoformat() if cover_until else None,
        "days_short": (effective - cover_until).days if cover_until else None,
        "next_cover_from": min((str(cert["issued_date"]) for cert in future), default=None),
    }


def _finding_entry(
    finding: Payload, actions: list[Payload], order: Payload, as_of: date
) -> Payload:
    """One finding in an order's chain, with its CAPA leaves.

    Critical findings block shipment (the buyer-compliance rule);
    major/minor findings warn. A finding whose CAPA actions are all
    verified still blocks until it is closed, but says so: closable
    is a different next step from chasing an owner.
    """
    unverified = [action for action in actions if action["status"] != "verified"]
    capa_rows = []
    for action in unverified:
        due = v.parse_date(action["due_date"], "due_date")
        # Done-but-unverified is awaiting a verifier, not overdue,
        # matching the capa overdue board.
        overdue = action["status"] != "done" and due < as_of
        capa_rows.append(
            {
                "code": action["code"],
                "action": action["action"],
                "owner": action["owner"],
                "due_date": action["due_date"],
                "status": action["status"],
                "overdue": overdue,
                "days_overdue": (as_of - due).days if overdue else 0,
            }
        )
    factory_wide = finding["buyer_id"] is None
    scope_node = "factory" if factory_wide else f"buyer:{order['buyer_code']}"
    chain = [f"order:{order['code']}", scope_node, f"finding:{finding['code']}"]
    chain.extend(f"capa:{row['code']}" for row in capa_rows)
    due = v.parse_date(finding["due_date"], "due_date")
    return {
        "type": "audit_finding",
        "code": finding["code"],
        "blocking": finding["severity"] == "critical",
        "reason": "critical_finding_open" if finding["severity"] == "critical" else "finding_open",
        "chain": chain,
        "severity": finding["severity"],
        "category": finding["category"],
        "status": finding["status"],
        "scope": "factory" if factory_wide else "buyer",
        "buyer": None if factory_wide else order["buyer_code"],
        "due_date": finding["due_date"],
        "days_overdue": max((as_of - due).days, 0),
        "capa_actions": len(actions),
        "capa_unverified": len(unverified),
        "capa_overdue": [row["code"] for row in capa_rows if row["overdue"]],
        "closable": bool(actions) and not unverified,
        "capa": capa_rows,
    }


def compliance_graph(
    session: Session, *, as_of: date, buyer_code: str = "", order_code: str = ""
) -> BoardResult:
    """Blocking chains from open orders to certificates, findings, CAPA.

    Each open order (confirmed/in production) must ship under a live
    certificate of every kind on file covering the effective ship
    date, max(as_of, ship_date): a late order cannot ship today under
    a certificate that lapsed after its planned date. Critical open
    findings for the order's buyer, or factory-wide, block; lesser
    findings warn. Blockers are also ranked across the scoped orders
    by orders affected, then pieces, then earliest date.

    --as-of simulates: dates move, stored statuses are held as they
    are, nothing is written and no renewal or closure is assumed.
    The factory block is factory-wide regardless of scope: certificate
    kinds plus factory-wide critical findings, with the earliest date
    cover lapses; a critical finding has no stored opened date, so
    its start is stated unknown rather than invented.
    """
    buyer_code = buyer_code.strip()
    order_code = order_code.strip()
    buyer_id: int | None = None
    if buyer_code:
        buyer_id = row_int(fetch_record(session, "buyer", buyer_code), "id")
    order_id: int | None = None
    if order_code:
        order = fetch_record(session, "purchase-order", order_code)
        if order["status"] not in _OPEN_ORDER_STATUSES:
            refuse(
                "order_not_open",
                f"purchase-order {order['code']} is {order['status']};"
                " only an open order can be blocked from shipping",
                order=str(order["code"]),
                status=str(order["status"]),
            )
        if buyer_id is not None and row_int(order, "buyer_id") != buyer_id:
            refuse(
                "scope_mismatch",
                f"purchase-order {order['code']} does not belong to buyer {buyer_code}",
                order=str(order["code"]),
                buyer=buyer_code,
            )
        order_id = row_int(order, "id")

    # Four batched reads build the whole graph; no per-order query.
    orders = session.fetchall(
        "SELECT po.id, po.code, po.buyer_id, b.code AS buyer_code, po.quantity,"
        " po.ship_date, po.status FROM purchase_orders po"
        " JOIN buyers b ON b.id = po.buyer_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " AND (? IS NULL OR po.buyer_id = ?) AND (? IS NULL OR po.id = ?)"
        " ORDER BY po.ship_date, po.code",
        (buyer_id, buyer_id, order_id, order_id),
    )
    certificates = session.fetchall(
        "SELECT code, kind, issuer, issued_date, expiry_date, status"
        " FROM certificates ORDER BY kind, expiry_date, code"
    )
    findings = session.fetchall(
        "SELECT id, code, buyer_id, category, severity, due_date, status"
        " FROM audit_findings WHERE status IN ('open', 'corrective_action')"
        " ORDER BY severity, due_date, code"
    )
    actions = session.fetchall(
        "SELECT c.finding_id, c.code, c.action, c.owner, c.due_date, c.status"
        " FROM capa_actions c JOIN audit_findings f ON f.id = c.finding_id"
        " WHERE f.status IN ('open', 'corrective_action') ORDER BY c.due_date, c.id"
    )
    certs_by_kind: dict[str, list[Payload]] = {}
    for cert in certificates:
        certs_by_kind.setdefault(str(cert["kind"]), []).append(cert)
    actions_by_finding: dict[int, list[Payload]] = {}
    for action in actions:
        actions_by_finding.setdefault(row_int(action, "finding_id"), []).append(action)
    findings.sort(
        key=lambda f: (_SEVERITY_RANK[str(f["severity"])], str(f["due_date"]), str(f["code"]))
    )

    chains: list[Payload] = []
    ranked: dict[tuple[str, str], Payload] = {}
    for order in orders:
        ship_date = v.parse_date(order["ship_date"], "ship_date")
        effective = max(as_of, ship_date)
        entries: list[Payload] = []
        for kind in sorted(certs_by_kind):
            blocker = _certificate_blocker(kind, certs_by_kind[kind], str(order["code"]), effective)
            if blocker is not None:
                entries.append(blocker)
        for finding in findings:
            if finding["buyer_id"] is None or finding["buyer_id"] == order["buyer_id"]:
                entries.append(
                    _finding_entry(
                        finding,
                        actions_by_finding.get(row_int(finding, "id"), []),
                        order,
                        as_of,
                    )
                )
        blockers = [entry for entry in entries if entry["blocking"]]
        warnings = [entry for entry in entries if not entry["blocking"]]
        chains.append(
            {
                "order": order["code"],
                "buyer": order["buyer_code"],
                "status": order["status"],
                "quantity": row_int(order, "quantity"),
                "ship_date": order["ship_date"],
                "ship_date_passed": ship_date < as_of,
                "effective_ship_date": effective.isoformat(),
                "blocked": bool(blockers),
                "blockers": blockers,
                "warnings": warnings,
            }
        )
        for blocker in blockers:
            key = (str(blocker["type"]), str(blocker["code"]))
            aggregate = ranked.setdefault(
                key,
                {
                    **{k: val for k, val in blocker.items() if k != "chain"},
                    "orders_affected": 0,
                    "order_codes": [],
                    "buyers_affected": [],
                    "pieces_affected": 0,
                    "earliest_effective_ship_date": effective.isoformat(),
                },
            )
            aggregate["orders_affected"] = int(str(aggregate["orders_affected"])) + 1
            cast("list[object]", aggregate["order_codes"]).append(order["code"])
            buyers = cast("list[object]", aggregate["buyers_affected"])
            if order["buyer_code"] not in buyers:
                buyers.append(order["buyer_code"])
            aggregate["pieces_affected"] = int(str(aggregate["pieces_affected"])) + row_int(
                order, "quantity"
            )
            aggregate["earliest_effective_ship_date"] = min(
                str(aggregate["earliest_effective_ship_date"]), effective.isoformat()
            )

    def _rank_key(entry: Payload) -> tuple[int, int, str, str]:
        # Earliest known date breaks ties: cover lapse for a kind, the
        # finding's due date for a finding; unknown dates rank last.
        known = entry.get("cover_until") or entry.get("due_date") or "9999-12-31"
        return (
            -int(str(entry["orders_affected"])),
            -int(str(entry["pieces_affected"])),
            str(known),
            str(entry["code"]),
        )

    ranked_blockers = [
        {"rank": rank, **entry}
        for rank, entry in enumerate(sorted(ranked.values(), key=_rank_key), start=1)
    ]

    kind_summaries = [
        _kind_summary(kind, certs_by_kind[kind], as_of) for kind in sorted(certs_by_kind)
    ]
    factory_reasons: list[Payload] = []
    for summary in kind_summaries:
        if not summary["covers_as_of"]:
            factory_reasons.append(
                {
                    "type": "certificate_kind",
                    "code": summary["kind"],
                    "date": summary["first_uncovered_date"],
                    "reason": "certificate_cover_lapsed"
                    if summary["first_uncovered_date"]
                    else "no_covering_certificate",
                }
            )
    for finding in findings:
        if finding["buyer_id"] is None and finding["severity"] == "critical":
            factory_reasons.append(
                {
                    "type": "audit_finding",
                    "code": finding["code"],
                    "date": None,
                    "reason": "factory_wide_critical_finding_open",
                }
            )
    already = bool(factory_reasons)
    known_dates = [str(r["date"]) for r in factory_reasons if r["date"]]
    if already:
        earliest: str | None = min(known_dates) if known_dates else None
        earliest_exact = len(known_dates) == len(factory_reasons)
    else:
        future = [
            str(s["first_uncovered_date"]) for s in kind_summaries if s["first_uncovered_date"]
        ]
        earliest = min(future) if future else None
        earliest_exact = True
        factory_reasons = [
            {
                "type": "certificate_kind",
                "code": s["kind"],
                "date": s["first_uncovered_date"],
                "reason": "certificate_cover_lapses",
            }
            for s in kind_summaries
            if s["first_uncovered_date"] == earliest
        ]

    blocked_orders = sum(1 for chain in chains if chain["blocked"])
    if blocked_orders:
        verdict = "shipment_blocked"
    elif not chains:
        verdict = "no_open_orders"
    elif already or any(chain["warnings"] for chain in chains):
        verdict = "attention"
    else:
        verdict = "compliant"
    return verdict, {
        "as_of": as_of.isoformat(),
        "scope": {"buyer": buyer_code or None, "order": order_code or None},
        "simulation": (
            "dates evaluated at as_of; stored statuses held as recorded;"
            " no renewal, closure or write is assumed"
        ),
        "open_orders": len(chains),
        "blocked_orders": blocked_orders,
        "pieces_blocked": sum(
            int(str(chain["quantity"])) for chain in chains if chain["blocked"]
        ),
        "chains": chains,
        "ranked_blockers": ranked_blockers,
        "certificate_kinds": kind_summaries,
        "factory": {
            "already_noncompliant": already,
            "earliest_noncompliant_date": earliest,
            "earliest_date_exact": earliest_exact,
            "reasons": factory_reasons,
        },
    }
