"""Certification outcomes: window validation, board, renewal."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli, report

from stitchledger.engine import run_calc


def cert(
    cli: Cli, code: str, operator: str, skill: str, level: str, issued: str, expiry: str
) -> dict:
    return cli.ok(
        "operator-certification create",
        code=code,
        operator_code=operator,
        skill=skill,
        level=level,
        issued_date=issued,
        expiry_date=expiry,
    )


def test_issue_window_validation(factory: Cli) -> None:
    issued = cert(factory, "CERT-1", "OP-1", "sewing", "advanced", "2026-01-01", "2027-01-01")
    assert issued["valid_days"] == 365
    assert issued["status"] == "active"
    refused = factory.refused(
        "operator-certification create",
        code="CERT-2",
        operator_code="OP-2",
        skill="sewing",
        level="basic",
        issued_date="2026-06-01",
        expiry_date="2026-06-01",
    )
    assert refused["error"] == "certification_window"


def test_board_expired_expiring_coverage(factory: Cli) -> None:
    cert(factory, "CERT-1", "OP-1", "sewing", "advanced", "2025-03-01", "2026-03-01")
    cert(factory, "CERT-2", "OP-2", "sewing", "basic", "2025-04-01", "2026-04-01")
    cert(factory, "CERT-3", "OP-3", "quality", "intermediate", "2026-01-01", "2027-01-01")
    code, board, _ = factory.run("certification", "board", "--as-of", "2026-03-20")
    assert code == 1
    assert board["verdict"] == "action_needed"
    assert [row["code"] for row in board["expired"]] == ["CERT-1"]
    assert board["expired"][0]["days_left"] == -19
    assert [row["code"] for row in board["expiring_soon"]] == ["CERT-2"]
    assert board["expiring_soon"][0]["days_left"] == 12
    assert board["current"] == 1
    coverage = {row["skill"]: row for row in board["coverage"]}
    assert coverage["sewing"]["certified"] == 1
    assert coverage["quality"]["certified"] == 1
    rows = report(factory, "certifications-expiring")["rows"]
    assert rows[0]["code"] == "CERT-1"
    rows = report(factory, "certifications-by-skill")["rows"]
    assert {row["skill"] for row in rows} == {"sewing", "quality"}


def test_renewal_reactivates_and_revoked_stays(factory: Cli) -> None:
    cert(factory, "CERT-1", "OP-1", "sewing", "advanced", "2025-03-01", "2026-03-01")
    renewed = factory.ok(
        "operator-certification renew",
        key="CERT-1",
        issued_date="2026-03-20",
        expiry_date="2027-03-20",
    )
    assert renewed["status"] == "active"
    assert renewed["expiry_date"] == "2027-03-20"
    board = factory.ok("certification board", as_of="2026-03-20")
    assert board["verdict"] == "covered"
    refused = factory.refused(
        "operator-certification renew",
        key="CERT-1",
        issued_date="2026-01-01",
        expiry_date="2027-01-01",
    )
    assert refused["error"] == "renewal_backdated"
    factory.ok("operator-certification transition", key="CERT-1", to="revoked")
    refused = factory.refused(
        "operator-certification renew",
        key="CERT-1",
        issued_date="2026-04-01",
        expiry_date="2027-04-01",
    )
    assert refused["error"] == "certification_revoked"
    code, _payload, _ = factory.run(
        "operator-certification", "transition", "--key", "CERT-1", "--to", "active"
    )
    assert code == 2


def test_certification_coverage_calculator() -> None:
    result = run_calc("certification-coverage", {"operators": 25, "certified_current": 18})
    assert result["coverage_pct"] == Decimal("72.00")
    assert result["required_certified"] == 20
    assert result["shortfall"] == 2
    assert result["verdict"] == "certify_more"
