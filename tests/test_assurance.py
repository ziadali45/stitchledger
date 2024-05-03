"""Certificate expiry, buyer compliance and cash forecast outcomes."""

from __future__ import annotations

from tests.conftest import Cli, make_invoice
from tests.test_compliance import finding_with_capa
from tests.test_trade import milestone


def certificate(factory: Cli, code: str, kind: str, expiry: str) -> None:
    factory.ok(
        "certificate create",
        code=code,
        kind=kind,
        issuer="Example Audits",
        issued_date="2025-01-01",
        expiry_date=expiry,
    )


def test_certificate_expiry_states(factory: Cli) -> None:
    certificate(factory, "CERT-1", "social_audit", "2026-04-15")
    certificate(factory, "CERT-2", "quality_system", "2026-03-01")
    certificate(factory, "CERT-3", "organic", "2027-01-01")
    result = factory.refused("certificate expiry", as_of="2026-03-20")
    assert result["verdict"] == "expired_present"
    assert result["expired"] == 1
    assert result["expiring"] == 1
    by_code = {row["code"]: row for row in result["certificates"]}
    assert by_code["CERT-1"]["days_to_expiry"] == 26
    assert by_code["CERT-1"]["state"] == "expiring"
    assert by_code["CERT-2"]["days_to_expiry"] == -19
    assert by_code["CERT-2"]["state"] == "expired"
    assert by_code["CERT-3"]["state"] == "valid"
    # Sorted by expiry: the lapsed certificate leads.
    assert result["certificates"][0]["code"] == "CERT-2"


def test_certificate_expiry_warn_window(factory: Cli) -> None:
    certificate(factory, "CERT-1", "social_audit", "2026-04-15")
    soon = factory.refused("certificate expiry", as_of="2026-03-20", warn_days=90)
    assert soon["verdict"] == "expiring_soon"
    narrow = factory.ok("certificate expiry", as_of="2026-03-20", warn_days=10)
    assert narrow["verdict"] == "all_valid"
    assert narrow["expiring"] == 0


def test_buyer_compliance_blocked_by_critical(factory: Cli) -> None:
    finding_with_capa(factory)
    result = factory.refused("buyer compliance", key="B-01", as_of="2026-03-20")
    assert result["verdict"] == "blocked"
    assert result["open_orders"] == 1
    assert result["open_findings"] == 1
    assert result["critical_open"] == 1
    assert result["overdue_findings"] == 1
    assert result["capa_open_actions"] == 2
    assert result["capa_overdue_actions"] == 1
    assert result["findings_by_severity"] == [
        {"severity": "critical", "status": "open", "findings": 1, "overdue": 1}
    ]


def test_buyer_compliance_ready_and_attention(factory: Cli) -> None:
    ready = factory.ok("buyer compliance", key="B-01", as_of="2026-03-20")
    assert ready["verdict"] == "audit_ready"
    assert ready["open_findings"] == 0
    factory.ok(
        "audit-finding create",
        code="FND-1",
        buyer_id="B-01",
        category="documentation",
        severity="major",
        description="Training records incomplete",
        due_date="2026-05-01",
    )
    attention = factory.ok("buyer compliance", key="B-01", as_of="2026-03-20")
    assert attention["verdict"] == "attention"
    assert attention["critical_open"] == 0
    assert attention["overdue_findings"] == 0


def test_cash_forecast_buckets_overdue_first(factory: Cli) -> None:
    make_invoice(factory)  # 625000 due 2026-05-20
    milestone(factory, "LC-1", 3000, due="2026-03-01")  # 187500, overdue
    result = factory.refused("finance cash-forecast", as_of="2026-03-20", weeks=10)
    assert result["verdict"] == "overdue_receivables"
    assert result["overdue_cents"] == 187500
    assert result["forecast_total_cents"] == 812500
    assert result["forecast_total_usd"] == "8125.00"
    assert result["beyond_horizon_cents"] == 0
    first = result["rows"][0]
    assert first["week_start"] == "2026-03-16"
    assert first["lc_cents"] == 187500
    assert first["total_cents"] == 187500
    invoice_week = next(row for row in result["rows"] if row["invoices_cents"])
    assert invoice_week["week_start"] == "2026-05-18"
    assert invoice_week["invoices_cents"] == 625000
    assert invoice_week["cumulative_cents"] == 812500


def test_cash_forecast_beyond_horizon(factory: Cli) -> None:
    make_invoice(factory)
    result = factory.ok("finance cash-forecast", as_of="2026-03-20", weeks=2)
    assert result["verdict"] == "scheduled"
    assert result["forecast_total_cents"] == 0
    assert result["beyond_horizon_cents"] == 625000
    assert result["collection_share_pct"] == "0.00"
    assert len(result["rows"]) == 2
