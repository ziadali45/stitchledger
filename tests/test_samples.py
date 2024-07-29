"""Sample approval outcomes: stage order, decisions, gate, ageing."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import Cli

from stitchledger.engine import run_calc
from stitchledger.errors import StitchError


def submit(cli: Cli, code: str, kind: str = "fit", **overrides: object) -> dict:
    fields: dict[str, object] = {
        "code": code,
        "style_id": "ST-100",
        "kind": kind,
        "sent_date": "2026-02-01",
        "due_date": "2026-02-08",
    }
    fields.update(overrides)
    return cli.ok("sample create", **fields)


def decide(cli: Cli, code: str, decision: str = "approved", date: str = "2026-02-06") -> dict:
    return cli.ok(
        "sample decide", key=code, decision=decision, decided_by="Buyer QA", decision_date=date
    )


def approve_through_pp(cli: Cli) -> None:
    submit(cli, "SMP-FIT", "fit")
    decide(cli, "SMP-FIT")
    submit(cli, "SMP-PP", "pp", sent_date="2026-02-10", due_date="2026-02-17")
    decide(cli, "SMP-PP", date="2026-02-15")


def test_stage_order_enforced(factory: Cli) -> None:
    refused = factory.refused(
        "sample create",
        code="SMP-PP",
        style_id="ST-100",
        kind="pp",
        sent_date="2026-02-01",
        due_date="2026-02-08",
    )
    assert refused["error"] == "sample_stage_order"
    assert refused["details"]["prerequisite"] == "fit"
    submit(factory, "SMP-FIT", "fit")
    still = factory.refused(
        "sample create",
        code="SMP-PP",
        style_id="ST-100",
        kind="pp",
        sent_date="2026-02-03",
        due_date="2026-02-10",
    )
    assert still["error"] == "sample_stage_order"  # sent is not approved
    decide(factory, "SMP-FIT")
    pp = submit(factory, "SMP-PP", "pp", sent_date="2026-02-10", due_date="2026-02-17")
    assert pp["approval_window_days"] == 7


def test_due_before_sent_refused(factory: Cli) -> None:
    refused = factory.refused(
        "sample create",
        code="SMP-1",
        style_id="ST-100",
        kind="proto",
        sent_date="2026-02-08",
        due_date="2026-02-01",
    )
    assert refused["error"] == "due_before_sent"


def test_decision_records_who_and_when(factory: Cli) -> None:
    submit(factory, "SMP-FIT")
    decided = decide(factory, "SMP-FIT", "revise")
    assert decided["status"] == "revise"
    assert decided["decided_by"] == "Buyer QA"
    assert decided["days_to_decision"] == 5
    again = factory.refused(
        "sample decide",
        key="SMP-FIT",
        decision="approved",
        decided_by="Buyer QA",
        decision_date="2026-02-07",
    )
    assert again["error"] == "bad_transition"


def test_decision_before_sent_refused(factory: Cli) -> None:
    submit(factory, "SMP-FIT")
    refused = factory.refused(
        "sample decide",
        key="SMP-FIT",
        decision="approved",
        decided_by="Buyer QA",
        decision_date="2026-01-31",
    )
    assert refused["error"] == "decision_before_sent"


def test_critical_comment_blocks_approval_until_verified(factory: Cli) -> None:
    submit(factory, "SMP-FIT")
    factory.ok(
        "fit-comment create",
        code="FC-1",
        sample_id="SMP-FIT",
        area="neckline",
        comment="rib collar waves after wash",
        severity="critical",
    )
    blocked = factory.refused(
        "sample decide",
        key="SMP-FIT",
        decision="approved",
        decided_by="Buyer QA",
        decision_date="2026-02-06",
    )
    assert blocked["error"] == "critical_comments_open"
    assert blocked["details"]["critical_open"] == 1
    early_verify = factory.refused("fit-comment verify", key="FC-1")
    assert early_verify["error"] == "bad_transition"
    factory.ok("fit-comment transition", key="FC-1", to="addressed")
    verified = factory.ok("fit-comment verify", key="FC-1")
    assert verified["status"] == "verified"
    approved = decide(factory, "SMP-FIT")
    assert approved["status"] == "approved"


def test_resubmit_increments_round_and_clears_decision(factory: Cli) -> None:
    submit(factory, "SMP-FIT")
    decide(factory, "SMP-FIT", "revise")
    resent = factory.ok(
        "sample resubmit", key="SMP-FIT", sent_date="2026-02-12", due_date="2026-02-19"
    )
    assert resent["status"] == "sent"
    assert resent["round_no"] == 2
    assert resent["decision_date"] == ""
    assert resent["decided_by"] == ""
    approved = decide(factory, "SMP-FIT", date="2026-02-18")
    assert approved["round_no"] == 2
    refused = factory.refused(
        "sample resubmit", key="SMP-FIT", sent_date="2026-02-20", due_date="2026-02-27"
    )
    assert refused["error"] == "bad_transition"


def test_generic_transition_cannot_decide(factory: Cli) -> None:
    submit(factory, "SMP-FIT")
    code, _, _ = factory.run("sample", "transition", "--key", "SMP-FIT", "--to", "approved")
    assert code == 2
    withdrawn = factory.ok("sample transition", key="SMP-FIT", to="withdrawn")
    assert withdrawn["status"] == "withdrawn"


def test_approval_gate_stages(factory: Cli) -> None:
    code, gate, _ = factory.run("sample", "gate", "--key", "ST-100", "--as-of", "2026-02-01")
    assert code == 1
    assert gate["verdict"] == "blocked"
    assert gate["pending_stages"] == ["proto", "fit", "pp"]
    assert gate["stages"][0]["status"] == "missing"
    submit(factory, "SMP-FIT")
    code, gate, _ = factory.run("sample", "gate", "--key", "ST-100", "--as-of", "2026-02-10")
    assert code == 1
    fit = gate["stages"][1]
    assert fit["status"] == "sent"
    assert fit["overdue"] is True
    assert fit["age_days"] == 9
    decide(factory, "SMP-FIT")
    submit(factory, "SMP-PP", "pp", sent_date="2026-02-10", due_date="2026-02-17")
    decide(factory, "SMP-PP", date="2026-02-15")
    gate = factory.ok("sample gate", key="ST-100", as_of="2026-02-16")
    assert gate["verdict"] == "approved"
    assert gate["cutting_allowed"] is True
    assert gate["pending_stages"] == ["proto"]


def test_cutting_gate_setting(factory: Cli) -> None:
    factory.ok("settings set", key="require_pp_approval", value="on")
    refused = factory.refused(
        "cut-plan create",
        code="CP-1",
        po_id="PO-1",
        marker_length_m="6.5",
        plies=80,
        efficiency_bp=8200,
        planned_qty=1000,
    )
    assert refused["error"] == "pp_not_approved"
    approve_through_pp(factory)
    plan = factory.ok(
        "cut-plan create",
        code="CP-1",
        po_id="PO-1",
        marker_length_m="6.5",
        plies=80,
        efficiency_bp=8200,
        planned_qty=1000,
    )
    assert plan["code"] == "CP-1"


def test_sample_ageing(factory: Cli) -> None:
    submit(factory, "SMP-FIT")
    submit(factory, "SMP-PROTO", "proto", sent_date="2026-02-05", due_date="2026-02-20")
    code, ageing, _ = factory.run("sample", "ageing", "--as-of", "2026-02-10")
    assert code == 1
    assert ageing["awaiting"] == 2
    assert ageing["overdue"] == 1
    first = ageing["rows"][0]
    assert first["code"] == "SMP-FIT"
    assert first["days_overdue"] == 2
    assert first["days_waiting"] == 9
    decide(factory, "SMP-FIT", date="2026-02-10")
    code, ageing, _ = factory.run("sample", "ageing", "--as-of", "2026-02-10")
    assert code == 0
    assert ageing["verdict"] == "clear"


def test_sample_reports(factory: Cli) -> None:
    submit(factory, "SMP-FIT")
    factory.ok(
        "fit-comment create",
        code="FC-1",
        sample_id="SMP-FIT",
        area="sleeve",
        comment="cuff opening tight",
        severity="major",
    )
    by_stage = factory.ok("report run", name="samples-by-stage", as_of="2026-02-10")
    assert by_stage["rows"][0]["kind"] == "fit"
    assert by_stage["rows"][0]["samples"] == 1
    overdue = factory.ok("report run", name="overdue-samples", as_of="2026-02-10")
    assert overdue["rows"][0]["days_overdue"] == 2
    comments = factory.ok("report run", name="fit-comments-open", as_of="2026-02-10")
    assert comments["rows"][0]["still_open"] == 1


def test_sample_calculators() -> None:
    lead = run_calc(
        "sample-lead-time",
        {
            "making_days": 4,
            "courier_days": 2,
            "review_days": 5,
            "first_pass_bp": 5000,
            "available_days": 30,
        },
    )
    assert lead["days_per_round"] == 11
    assert lead["expected_rounds"] == Decimal("2.00")
    assert lead["expected_days"] == 22
    assert lead["verdict"] == "fits"
    buffer_result = run_calc(
        "approval-buffer",
        {"days_to_cutting": 10, "expected_approval_days": 12, "production_window_days": 40},
    )
    assert buffer_result["buffer_days"] == -2
    assert buffer_result["verdict"] == "cutting_at_risk"
    cost = run_calc(
        "fit-iteration-cost",
        {
            "sample_pieces": 3,
            "making_cents_per_piece": 2500,
            "courier_cents": 4500,
            "pattern_hours": "2.5",
            "pattern_rate_cents_per_hour": 3000,
        },
    )
    assert cost["total_cents"] == 7500 + 4500 + 7500
    coverage = run_calc(
        "size-set-coverage", {"ordered_sizes": 5, "sampled_sizes": 5, "extremes_sampled": 2}
    )
    assert coverage["coverage_pct"] == Decimal("100.00")
    assert coverage["verdict"] == "full"
    with pytest.raises(StitchError):
        run_calc(
            "size-set-coverage", {"ordered_sizes": 5, "sampled_sizes": 6, "extremes_sampled": 2}
        )
