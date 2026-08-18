"""Compliance dependency graph: blocking chains, ranking, simulation."""

from __future__ import annotations

from tests.conftest import Cli


def _certificate(factory: Cli, code: str, kind: str, issued: str, expiry: str) -> None:
    factory.certificate(
        code, kind=kind, issuer="Example Audits", issued_date=issued, expiry_date=expiry
    )


def test_certificate_lapse_blocks_only_orders_shipping_after_cover(factory: Cli) -> None:
    _certificate(factory, "CERT-1", "social_audit", "2025-01-01", "2026-03-15")
    _certificate(factory, "CERT-2", "organic", "2025-01-01", "2026-12-31")
    factory.purchase_order("PO-2", quantity=500, ship_date="2026-03-10")

    graph = factory.negative("compliance blocking-graph", as_of="2026-03-01")
    assert graph["verdict"] == "shipment_blocked"
    assert graph["open_orders"] == 2
    assert graph["blocked_orders"] == 1
    assert graph["pieces_blocked"] == 1000
    chains = {chain["order"]: chain for chain in graph["chains"]}
    assert chains["PO-2"]["blocked"] is False
    blocker = chains["PO-1"]["blockers"][0]
    assert blocker["reason"] == "expired_before_shipment"
    assert blocker["chain"] == ["order:PO-1", "certificate_kind:social_audit", "certificate:CERT-1"]
    assert blocker["cover_until"] == "2026-03-15"
    assert blocker["days_short"] == 17
    assert graph["ranked_blockers"][0]["rank"] == 1
    assert graph["ranked_blockers"][0]["orders_affected"] == 1
    # Cover includes the expiry day, so the factory first becomes
    # non-compliant the day after, not on the expiry date itself.
    assert graph["factory"] == {
        "already_noncompliant": False,
        "earliest_noncompliant_date": "2026-03-16",
        "earliest_date_exact": True,
        "reasons": [
            {
                "type": "certificate_kind",
                "code": "social_audit",
                "date": "2026-03-16",
                "reason": "certificate_cover_lapses",
            }
        ],
    }

    # Simulation: at 2026-03-20 the early order is late and would ship
    # under the lapsed certificate, so it joins the blocked set.
    later = factory.negative("compliance blocking-graph", as_of="2026-03-20")
    assert later["blocked_orders"] == 2
    assert later["ranked_blockers"][0]["orders_affected"] == 2
    assert later["ranked_blockers"][0]["pieces_affected"] == 1500
    assert later["factory"]["already_noncompliant"] is True
    assert later["factory"]["earliest_noncompliant_date"] == "2026-03-16"
    late_chain = next(chain for chain in later["chains"] if chain["order"] == "PO-2")
    assert late_chain["ship_date_passed"] is True
    assert late_chain["effective_ship_date"] == "2026-03-20"

    # An adjacent renewal is continuous cover: no gap, no blocker.
    _certificate(factory, "CERT-3", "social_audit", "2026-03-16", "2027-03-15")
    renewed = factory.ok("compliance blocking-graph", as_of="2026-03-20")
    assert renewed["verdict"] == "compliant"
    assert renewed["ranked_blockers"] == []
    assert renewed["factory"]["earliest_noncompliant_date"] == "2027-01-01"


def test_finding_chains_rank_by_orders_affected_and_scope(factory: Cli) -> None:
    _certificate(factory, "CERT-1", "social_audit", "2025-01-01", "2027-01-01")
    factory.buyer("B-02", name="Second Buyer")
    factory.purchase_order("PO-9", buyer_id="B-02", quantity=200, ship_date="2026-04-05")
    factory.audit_finding(
        "FND-1",
        category="safety",
        severity="critical",
        description="Blocked fire exit",
        due_date="2026-03-15",
    )
    factory.capa_action(
        "CAPA-1", action="Clear exit corridor", owner="Rahim", due_date="2026-03-10"
    )
    factory.capa_action("CAPA-2", action="Monthly exit drill", owner="Rahim", due_date="2026-04-10")
    factory.ok(
        "audit-finding create",
        code="FND-FW",
        category="safety",
        severity="critical",
        description="Fire alarm untested",
        due_date="2026-03-25",
    )
    factory.audit_finding(
        "FND-2",
        buyer_id="B-02",
        category="documentation",
        severity="major",
        description="Missing training record",
        due_date="2026-04-15",
    )

    graph = factory.negative("compliance blocking-graph", as_of="2026-03-20")
    assert graph["blocked_orders"] == 2
    # The factory-wide finding blocks both buyers' orders, so it
    # outranks the buyer-scoped one.
    assert [
        (row["rank"], row["code"], row["orders_affected"]) for row in graph["ranked_blockers"]
    ] == [(1, "FND-FW", 2), (2, "FND-1", 1)]
    chains = {chain["order"]: chain for chain in graph["chains"]}
    finding = next(row for row in chains["PO-1"]["blockers"] if row["code"] == "FND-1")
    assert finding["chain"] == [
        "order:PO-1",
        "buyer:B-01",
        "finding:FND-1",
        "capa:CAPA-1",
        "capa:CAPA-2",
    ]
    assert finding["days_overdue"] == 5
    assert finding["capa_overdue"] == ["CAPA-1"]
    assert finding["capa"][0]["days_overdue"] == 10
    assert finding["closable"] is False
    # The major finding warns on its buyer's order; it does not block.
    assert [row["code"] for row in chains["PO-9"]["warnings"]] == ["FND-2"]
    assert [row["code"] for row in chains["PO-9"]["blockers"]] == ["FND-FW"]
    # No opened date is stored for a finding, so the start of factory
    # non-compliance is unknown, never invented from the due date.
    assert graph["factory"]["already_noncompliant"] is True
    assert graph["factory"]["earliest_noncompliant_date"] is None
    assert graph["factory"]["earliest_date_exact"] is False

    scoped = factory.negative("compliance blocking-graph", as_of="2026-03-20", buyer_code="B-02")
    assert [chain["order"] for chain in scoped["chains"]] == ["PO-9"]
    assert scoped["ranked_blockers"][0]["orders_affected"] == 1
    one = factory.negative("compliance blocking-graph", as_of="2026-03-20", order_code="PO-1")
    assert [chain["order"] for chain in one["chains"]] == ["PO-1"]


def test_closable_critical_still_blocks_until_closed(factory: Cli, capa_finding: Cli) -> None:
    _certificate(factory, "CERT-1", "social_audit", "2025-01-01", "2027-01-01")
    for code in ("CAPA-1", "CAPA-2"):
        factory.ok("capa-action transition", key=code, to="in_progress")
        factory.ok("capa-action transition", key=code, to="done")
        factory.ok("capa-action update", key=code, evidence="photo and drill log")
        factory.ok("capa-action verify", key=code)
    graph = factory.negative("compliance blocking-graph", as_of="2026-03-20")
    blocker = graph["chains"][0]["blockers"][0]
    assert blocker["code"] == "FND-1"
    assert blocker["closable"] is True
    assert blocker["capa"] == []

    factory.ok("audit-finding close", key="FND-1")
    factory.audit_finding(
        "FND-2",
        category="documentation",
        severity="major",
        description="Missing training record",
        due_date="2026-04-15",
    )
    attention = factory.ok("compliance blocking-graph", as_of="2026-03-20")
    assert attention["verdict"] == "attention"
    assert attention["blocked_orders"] == 0
    assert attention["chains"][0]["warnings"][0]["code"] == "FND-2"


def test_coverage_gap_revoked_and_typed_refusals(factory: Cli) -> None:
    _certificate(factory, "CERT-1", "social_audit", "2025-01-01", "2026-03-15")
    _certificate(factory, "CERT-2", "social_audit", "2026-04-10", "2027-04-09")
    _certificate(factory, "CERT-3", "chemical", "2025-01-01", "2027-01-01")
    factory.ok("certificate transition", key="CERT-3", to="revoked")

    graph = factory.negative("compliance blocking-graph", as_of="2026-03-01")
    blockers = {row["code"]: row for row in graph["chains"][0]["blockers"]}
    assert blockers["social_audit"]["reason"] == "coverage_gap"
    assert blockers["social_audit"]["next_cover_from"] == "2026-04-10"
    assert blockers["chemical"]["reason"] == "revoked_only"
    assert blockers["chemical"]["cover_until"] is None
    kinds = {row["kind"]: row for row in graph["certificate_kinds"]}
    assert kinds["social_audit"]["first_uncovered_date"] == "2026-03-16"
    assert kinds["social_audit"]["next_cover_from"] == "2026-04-10"
    # The graph is a simulation: repeating it changes nothing.
    assert factory.negative("compliance blocking-graph", as_of="2026-03-01") == graph

    factory.refused(
        "compliance blocking-graph", as_of="2026-03-01", order_code="PO-404", error="not_found"
    )
    factory.buyer("B-02", name="Second Buyer")
    factory.refused(
        "compliance blocking-graph",
        as_of="2026-03-01",
        buyer_code="B-02",
        order_code="PO-1",
        error="scope_mismatch",
    )
    factory.ok("purchase-order transition", key="PO-1", to="in_production")
    factory.ok("purchase-order transition", key="PO-1", to="shipped")
    factory.refused(
        "compliance blocking-graph", as_of="2026-03-01", order_code="PO-1", error="order_not_open"
    )
    empty = factory.ok("compliance blocking-graph", as_of="2026-03-01")
    assert empty["verdict"] == "no_open_orders"
    assert empty["chains"] == []
