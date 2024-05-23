"""Chemical limits, composition labels and CAPA closure outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def restriction(factory: Cli) -> None:
    factory.ok(
        "chemical-restriction create",
        code="CHEM-1",
        substance="formaldehyde",
        limit_value="75",
        unit="mg/kg",
        applies_to="babywear",
    )


def test_chemical_check_pass_fail_and_missing(factory: Cli) -> None:
    restriction(factory)
    passed = factory.ok("chemical check", substance="formaldehyde", result="60")
    assert passed["verdict"] == "pass"
    assert passed["margin"] == "15.0000"
    assert passed["utilisation_pct"] == "80.00"
    code, payload, _ = factory.run("chemical check", substance="formaldehyde", result="90")
    assert code == 1
    assert payload["verdict"] == "fail"
    assert payload["margin"] == "-15.0000"
    code, payload, _ = factory.run("chemical check", substance="azo_dyes", result="1")
    assert code == 1
    assert payload["verdict"] == "no_restriction"
    assert payload["restriction"] is None


def test_chemical_check_superseded_restriction_ignored(factory: Cli) -> None:
    restriction(factory)
    factory.ok("chemical-restriction transition", key="CHEM-1", to="superseded")
    factory.ok(
        "chemical-restriction create",
        code="CHEM-2",
        substance="formaldehyde",
        limit_value="20",
        unit="mg/kg",
    )
    code, payload, _ = factory.run("chemical check", substance="formaldehyde", result="60")
    assert code == 1
    assert payload["restriction"] == "CHEM-2"
    assert payload["limit"] == "20"


def test_composition_label_printable(factory: Cli) -> None:
    result = factory.ok(
        "style composition-label",
        key="ST-100",
        components="cotton:60,polyester:40",
        origin="Bangladesh",
        care="wash_30,do_not_bleach,iron_medium",
    )
    assert result["verdict"] == "printable"
    assert result["label"] == "60% cotton, 40% polyester"
    assert result["problems"] == []


def test_composition_label_problems_listed(factory: Cli) -> None:
    code, payload, _ = factory.run(
        "style composition-label",
        key="ST-100",
        components="polyester:30,cotton:60",
        origin="",
        care="wash_30,microwave",
    )
    assert code == 1
    assert payload["verdict"] == "fix_label"
    problems = " | ".join(payload["problems"])
    assert "sum to 90" in problems
    assert "descending" in problems
    assert "origin" in problems
    assert "microwave" in problems


def finding_with_capa(factory: Cli) -> None:
    factory.ok(
        "audit-finding create",
        code="FND-1",
        buyer_id="B-01",
        category="safety",
        severity="critical",
        description="Blocked fire exit",
        due_date="2026-03-15",
    )
    factory.ok(
        "capa-action create",
        code="CAPA-1",
        finding_id="FND-1",
        action="Clear exit corridor",
        owner="Rahim",
        due_date="2026-03-10",
    )
    factory.ok(
        "capa-action create",
        code="CAPA-2",
        finding_id="FND-1",
        action="Monthly exit drill",
        owner="Rahim",
        due_date="2026-04-10",
    )


def test_capa_status_and_closure_guard(factory: Cli) -> None:
    finding_with_capa(factory)
    status = factory.ok("audit-finding capa-status", key="FND-1", as_of="2026-03-20")
    assert status["actions"] == 2
    assert status["verified"] == 0
    assert status["overdue"] == ["CAPA-1"]
    assert status["closable"] is False
    refused = factory.refused("audit-finding close", key="FND-1")
    assert refused["error"] == "capa_incomplete"
    assert refused["details"]["open_actions"] == 2
    for code in ("CAPA-1", "CAPA-2"):
        factory.ok("capa-action transition", key=code, to="in_progress")
        factory.ok("capa-action transition", key=code, to="done")
        no_evidence = factory.refused("capa-action verify", key=code)
        assert no_evidence["error"] == "evidence_required"
        factory.ok("capa-action update", key=code, evidence="photo and drill log")
        factory.ok("capa-action verify", key=code)
    status = factory.ok("audit-finding capa-status", key="FND-1", as_of="2026-03-20")
    assert status["closable"] is True
    closed = factory.ok("audit-finding close", key="FND-1")
    assert closed["status"] == "closed"
    assert closed["capa_actions"] == 2
    refused = factory.refused("audit-finding close", key="FND-1")
    assert refused["error"] == "bad_transition"


def test_capa_overdue_worst_first(factory: Cli) -> None:
    finding_with_capa(factory)
    factory.ok(
        "audit-finding create",
        code="FND-2",
        category="documentation",
        severity="minor",
        description="Missing training record",
        due_date="2026-03-01",
    )
    factory.ok(
        "capa-action create",
        code="CAPA-9",
        finding_id="FND-2",
        action="File training records",
        due_date="2026-02-01",
    )
    code, payload, _ = factory.run("capa overdue", as_of="2026-03-20")
    assert code == 1
    assert payload["overdue"] == 2
    assert [row["code"] for row in payload["rows"]] == ["CAPA-1", "CAPA-9"]
    assert payload["rows"][0]["days_overdue"] == 10
    clear = factory.ok("capa overdue", as_of="2026-01-01")
    assert clear["verdict"] == "clear"
