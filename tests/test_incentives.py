"""Incentive outcomes: share arithmetic, gates, cap, payroll flow."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import Cli, produce

from stitchledger.engine import run_calc
from stitchledger.errors import StitchError


def scheme(cli: Cli, code: str = "INC-STD", **overrides: object) -> dict:
    fields: dict[str, object] = {
        "code": code,
        "name": "Standard piece incentive",
        "threshold_bp": 8000,
        "rate_cents_per_piece": "0.05",
        "dhu_limit": "2.0",
    }
    fields.update(overrides)
    return cli.ok("incentive-scheme create", **fields)


def operator(cli: Cli, code: str, efficiency: int) -> dict:
    return cli.ok(
        "line-operator create",
        line_id="L-1",
        operator_code=code,
        name=f"Operator {code}",
        skill_grade="A",
        efficiency_bp=efficiency,
    )


def seeded(cli: Cli) -> None:
    scheme(cli)
    operator(cli, "OP-1", 9000)
    operator(cli, "OP-2", 7000)
    produce(cli, 1000, entry_date="2026-03-20", defects=10)


def test_calculate_shares_and_threshold_gate(factory: Cli) -> None:
    seeded(factory)
    result = factory.ok("incentive calculate", key="INC-STD", line="L-1", period="2026-03")
    assert result["created_count"] == 2
    first, second = result["created"]
    # Shares: 1000 x 9000/16000 = 562 pieces; 1000 x 7000/16000 = 437.
    assert first["pieces"] == 562
    assert first["amount_cents"] == 562 * 5
    assert first["reason"] == "earned"
    assert second["pieces"] == 437
    assert second["amount_cents"] == 0
    assert second["reason"] == "below_efficiency_threshold"
    assert result["total_cents"] == 2810
    again = factory.ok("incentive calculate", key="INC-STD", line="L-1", period="2026-03")
    assert again["created_count"] == 0
    assert again["skipped_existing"] == 2
    assert again["verdict"] == "nothing_new"


def test_quality_gate_withholds_everyone(factory: Cli) -> None:
    scheme(factory)
    operator(factory, "OP-1", 9000)
    produce(factory, 1000, entry_date="2026-03-20", defects=30)  # DHU 3.0 > 2.0
    result = factory.ok("incentive calculate", key="INC-STD", line="L-1", period="2026-03")
    assert result["created"][0]["amount_cents"] == 0
    assert result["created"][0]["reason"] == "quality_gate_failed"
    assert result["total_cents"] == 0


def test_cap_bounds_payout(factory: Cli) -> None:
    scheme(factory, cap_cents_per_operator="10.00")
    operator(factory, "OP-1", 9000)
    produce(factory, 1000, entry_date="2026-03-20", defects=0)
    payout = factory.ok(
        "incentive-payout create",
        code="PAY-1",
        scheme_id="INC-STD",
        line_id="L-1",
        operator_code="OP-1",
        period="2026-03",
    )
    assert payout["pieces"] == 1000
    assert payout["amount_cents"] == 1000
    assert payout["reason"] == "capped"
    assert payout["line_dhu"] == "0.00"


def test_manual_payout_guards(factory: Cli) -> None:
    seeded(factory)
    payout = factory.ok(
        "incentive-payout create",
        code="PAY-1",
        scheme_id="INC-STD",
        line_id="L-1",
        operator_code="OP-1",
        period="2026-03",
    )
    assert payout["amount_usd"] == "28.10"
    duplicate = factory.refused(
        "incentive-payout create",
        code="PAY-2",
        scheme_id="INC-STD",
        line_id="L-1",
        operator_code="OP-1",
        period="2026-03",
    )
    assert duplicate["error"] == "payout_exists"
    stranger = factory.refused(
        "incentive-payout create",
        code="PAY-3",
        scheme_id="INC-STD",
        line_id="L-1",
        operator_code="OP-9",
        period="2026-03",
    )
    assert stranger["error"] == "operator_not_on_line"
    bad_period = factory.refused(
        "incentive-payout create",
        code="PAY-4",
        scheme_id="INC-STD",
        line_id="L-1",
        operator_code="OP-2",
        period="2026-13",
        expect=2,
    )
    assert bad_period["error"] == "bad_period"
    no_production = factory.refused(
        "incentive-payout create",
        code="PAY-5",
        scheme_id="INC-STD",
        line_id="L-1",
        operator_code="OP-2",
        period="2026-02",
    )
    assert no_production["error"] == "no_production"


def test_approve_then_pay_flow(factory: Cli) -> None:
    seeded(factory)
    factory.ok("incentive calculate", key="INC-STD", line="L-1", period="2026-03")
    code = "INC-L-1-2026-03-OP-1"
    early_pay = factory.refused("incentive-payout pay", key=code)
    assert early_pay["error"] == "bad_transition"
    factory.ok("actor create", code="merch", name="Merch", role="merchandiser")
    denied_code, denied, _ = factory.run(
        "incentive-payout", "approve", "--key", code, actor="merch"
    )
    assert denied_code == 1
    assert denied["error"] == "permission_denied"
    approved = factory.ok("incentive-payout approve", key=code)
    assert approved["status"] == "approved"
    paid = factory.ok("incentive-payout pay", key=code)
    assert paid["status"] == "paid"
    assert paid["amount_usd"] == "28.10"
    generic_code, _, _ = factory.run(
        "incentive-payout", "transition", "--key", code, "--to", "approved"
    )
    assert generic_code == 2


def test_summary_and_simulation(factory: Cli) -> None:
    seeded(factory)
    factory.ok("incentive calculate", key="INC-STD", line="L-1", period="2026-03")
    summary = factory.ok("incentive summary", period="2026-03")
    assert summary["total_cents"] == 2810
    assert summary["rows"][0]["zero_payouts"] == 1
    simulated = factory.ok(
        "incentive simulate", key="INC-STD", line="L-1", period="2026-03", rate_multiplier_bp=20000
    )
    assert simulated["simulated_rate_cents"] == 10
    assert simulated["total_cents"] == 5620
    # Simulation persists nothing: summary is unchanged.
    summary = factory.ok("incentive summary", period="2026-03")
    assert summary["total_cents"] == 2810
    empty_code, empty, _ = factory.run("incentive", "summary", "--period", "2026-01")
    assert empty_code == 1
    assert empty["verdict"] == "empty"


def test_incentive_reports(factory: Cli) -> None:
    seeded(factory)
    factory.ok("incentive calculate", key="INC-STD", line="L-1", period="2026-03")
    by_line = factory.ok("report run", name="payouts-by-line", as_of="2026-04-01")
    assert by_line["rows"][0]["amount_cents"] == 2810
    assert by_line["rows"][0]["zero_payouts"] == 1
    by_status = factory.ok("report run", name="payouts-by-status", as_of="2026-04-01")
    assert by_status["rows"][0]["status"] == "calculated"
    reasons = factory.ok("report run", name="zero-payout-reasons", as_of="2026-04-01")
    assert reasons["rows"] == [{"reason": "below_efficiency_threshold", "payouts": 1}]


def test_incentive_calculators() -> None:
    tier = run_calc(
        "incentive-tier",
        {"pieces": 1200, "threshold_pieces": 1000, "base_rate_cents": 5, "premium_rate_cents": 8},
    )
    assert tier["total_cents"] == 1000 * 5 + 200 * 8
    assert tier["verdict"] == "premium_reached"
    pool = run_calc(
        "bonus-pool-split",
        {"pool_cents": 10000, "weight_a": 9000, "weight_b": 7000, "weight_c": 4000},
    )
    assert pool["shares_cents"] == [4500, 3500, 2000]
    assert pool["remainder_cents"] == 0
    gate = run_calc("dhu-gate", {"produced": 1000, "defects": 25, "dhu_limit": "2.0"})
    assert gate["dhu"] == Decimal("2.50")
    assert gate["verdict"] == "gate_failed"
    assert gate["headroom_defects"] == -5
    share = run_calc(
        "operator-share",
        {"line_produced": 1000, "own_efficiency_bp": 9000, "total_efficiency_bp": 16000},
    )
    assert share["share_pieces"] == 562
    assert share["share_pct"] == Decimal("56.25")
    with pytest.raises(StitchError):
        run_calc(
            "operator-share",
            {"line_produced": 100, "own_efficiency_bp": 9000, "total_efficiency_bp": 8000},
        )
