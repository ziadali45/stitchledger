"""LC milestone, cost variance and buyer scorecard outcomes."""

from __future__ import annotations

from tests.conftest import Cli, make_invoice


def milestone(factory: Cli, code: str, pct_bp: int, due: str = "2026-03-01") -> dict:
    return factory.create("lc-milestone", code=code, name=code, pct_bp=pct_bp, due_date=due)


def test_lc_milestone_amount_derived_and_exact(factory: Cli) -> None:
    first = milestone(factory, "LC-1", 3000)
    assert first["amount_cents"] == 187500  # 30% of 625000
    assert first["po_value_cents"] == 625000
    assert first["status"] == "pending"
    second = milestone(factory, "LC-2", 7000, due="2026-04-15")
    assert second["amount_cents"] == 437500
    assert second["allocated_bp"] == 10000
    lc_milestone_refused = factory.refused_create(
        "lc-milestone", code="LC-3", name="extra", pct_bp=1, due_date="2026-05-01"
    )
    assert lc_milestone_refused["error"] == "lc_over_allocated"
    schedule = factory.ok("purchase-order lc-schedule", key="PO-1", as_of="2026-02-01")
    assert schedule["scheduled_cents"] == 625000
    assert schedule["unscheduled_cents"] == 0
    assert schedule["verdict"] == "scheduled"


def test_lc_final_milestone_absorbs_rounding(factory: Cli) -> None:
    factory.create("purchase-order", code="PO-9", quantity=3, unit_price_cents="3.33")
    amounts = []
    for index, pct in enumerate((3333, 3333, 3334), start=1):
        created = factory.create(
            "lc-milestone",
            f"LC-9{index}",
            po_id="PO-9",
            name=f"stage {index}",
            pct_bp=pct,
            due_date="2026-03-01",
        )
        amounts.append(created["amount_cents"])
    assert amounts == [333, 333, 333]
    assert sum(amounts) == 999


def test_lc_claim_pay_and_overdue(factory: Cli) -> None:
    milestone(factory, "LC-1", 5000, due="2026-03-01")
    lc_claim_payload = factory.negative(
        "purchase-order lc-schedule", key="PO-1", as_of="2026-03-10"
    )
    assert lc_claim_payload["verdict"] == "overdue"
    assert lc_claim_payload["overdue"] == ["LC-1"]
    lc_claim_refused = factory.refused("lc-milestone claim", key="LC-1")
    assert lc_claim_refused["error"] == "bad_transition"  # pending must become due/overdue first
    factory.ok("lc-milestone transition", key="LC-1", to="overdue")
    claimed = factory.ok("lc-milestone claim", key="LC-1")
    assert claimed["status"] == "claimed"
    factory.refused("lc-milestone claim", key="LC-1", error="bad_transition")
    paid = factory.ok("lc-milestone pay", key="LC-1")
    assert paid["status"] == "paid"
    schedule = factory.ok("purchase-order lc-schedule", key="PO-1", as_of="2026-03-10")
    assert schedule["paid_cents"] == 312500
    assert schedule["outstanding_cents"] == 0
    assert schedule["unscheduled_cents"] == 312500


def test_cost_variance_over_target(factory: Cli) -> None:
    for category, cost_variance_amount in (
        ("fabric", "3000.00"),
        ("labour", "1200.00"),
        ("overhead", "500.00"),
    ):
        factory.create("cost-actual", category=category, amount_cents=cost_variance_amount)
    cost_variance_payload = factory.negative("purchase-order cost-variance", key="PO-1")
    assert cost_variance_payload["verdict"] == "over_target"
    assert cost_variance_payload["target_total_cents"] == 450000
    assert cost_variance_payload["actual_total_cents"] == 470000
    assert cost_variance_payload["actual_per_garment_cents"] == "470.00"
    assert cost_variance_payload["variance_cents"] == 20000
    assert cost_variance_payload["variance_pct"] == "4.44"
    assert cost_variance_payload["margin_cents"] == 155000
    assert cost_variance_payload["margin_pct"] == "24.80"
    rows = {row["category"]: row["total"] for row in cost_variance_payload["rows"]}
    assert rows == {"fabric": 300000, "labour": 120000, "overhead": 50000}


def test_cost_variance_within_target(factory: Cli) -> None:
    factory.create("cost-actual", amount_cents="4000.00")
    cost_variance_result = factory.ok("purchase-order cost-variance", key="PO-1")
    assert cost_variance_result["verdict"] == "within_target"
    assert cost_variance_result["variance_cents"] == -50000


def test_buyer_scorecard_attention_and_healthy(factory: Cli) -> None:
    healthy = factory.ok("buyer scorecard", key="B-01", as_of="2026-03-01")
    assert healthy["verdict"] == "healthy"
    assert healthy["orders"] == 1
    assert healthy["order_value_cents"] == 625000
    make_invoice(factory, amount="1000.00")
    factory.create(
        "audit-finding",
        "FND-1",
        category="safety",
        severity="critical",
        description="Blocked fire exit",
        due_date="2026-03-15",
    )
    buyer_scorecard_payload = factory.negative("buyer scorecard", key="B-01", as_of="2026-06-01")
    assert buyer_scorecard_payload["verdict"] == "attention"
    assert buyer_scorecard_payload["late_open_orders"] == ["PO-1"]
    assert buyer_scorecard_payload["invoiced_cents"] == 100000
    assert buyer_scorecard_payload["outstanding_cents"] == 100000
    assert buyer_scorecard_payload["overdue_invoices"] == 1
    assert buyer_scorecard_payload["critical_open_findings"] == 1
    factory.ok("invoice pay", key="INV-1", amount="1000.00")
    factory.ok("purchase-order transition", key="PO-1", to="in_production")
    factory.ok("purchase-order transition", key="PO-1", to="shipped")
    for target in ("corrective_action", "verified"):
        factory.ok("audit-finding transition", key="FND-1", to=target)
    factory.ok("audit-finding close", key="FND-1")
    recovered = factory.ok("buyer scorecard", key="B-01", as_of="2026-06-01")
    assert recovered["verdict"] == "healthy"
    assert recovered["paid_cents"] == 100000
    assert recovered["open_findings"] == 0
