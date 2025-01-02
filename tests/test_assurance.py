"""Certificate expiry, buyer compliance and cash forecast outcomes."""

from __future__ import annotations

from tests.conftest import Cli, certificate, make_invoice
from tests.test_compliance import finding_with_capa
from tests.test_trade import milestone


def test_certificate_expiry_states(factory: Cli) -> None:
    certificate(factory, "CERT-1", "social_audit", "2026-04-15")
    certificate(factory, "CERT-2", "quality_system", "2026-03-01")
    certificate(factory, "CERT-3", "organic", "2027-01-01")
    certificate_expiry_result = factory.refused("certificate expiry", as_of="2026-03-20")
    assert certificate_expiry_result["verdict"] == "expired_present"
    assert certificate_expiry_result["expired"] == 1
    assert certificate_expiry_result["expiring"] == 1
    by_code = {row["code"]: row for row in certificate_expiry_result["certificates"]}
    assert by_code["CERT-1"]["days_to_expiry"] == 26
    assert by_code["CERT-1"]["state"] == "expiring"
    assert by_code["CERT-2"]["days_to_expiry"] == -19
    assert by_code["CERT-2"]["state"] == "expired"
    assert by_code["CERT-3"]["state"] == "valid"
    # Sorted by expiry: the lapsed certificate leads.
    assert certificate_expiry_result["certificates"][0]["code"] == "CERT-2"


def test_certificate_expiry_warn_window(factory: Cli) -> None:
    certificate(factory, "CERT-1", "social_audit", "2026-04-15")
    soon = factory.refused("certificate expiry", as_of="2026-03-20", warn_days=90)
    assert soon["verdict"] == "expiring_soon"
    narrow = factory.ok("certificate expiry", as_of="2026-03-20", warn_days=10)
    assert narrow["verdict"] == "all_valid"
    assert narrow["expiring"] == 0


def test_buyer_compliance_blocked_by_critical(factory: Cli) -> None:
    finding_with_capa(factory)
    buyer_compliance_result = factory.refused("buyer compliance", key="B-01", as_of="2026-03-20")
    assert buyer_compliance_result["verdict"] == "blocked"
    assert buyer_compliance_result["open_orders"] == 1
    assert buyer_compliance_result["open_findings"] == 1
    assert buyer_compliance_result["critical_open"] == 1
    assert buyer_compliance_result["overdue_findings"] == 1
    assert buyer_compliance_result["capa_open_actions"] == 2
    assert buyer_compliance_result["capa_overdue_actions"] == 1
    assert buyer_compliance_result["findings_by_severity"] == [
        {"severity": "critical", "status": "open", "findings": 1, "overdue": 1}
    ]


def test_buyer_compliance_ready_and_attention(factory: Cli) -> None:
    ready = factory.ok("buyer compliance", key="B-01", as_of="2026-03-20")
    assert ready["verdict"] == "audit_ready"
    assert ready["open_findings"] == 0
    factory.create(
        "audit-finding",
        "FND-1",
        category="documentation",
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
    cash_forecast_result = factory.refused("finance cash-forecast", as_of="2026-03-20", weeks=10)
    assert cash_forecast_result["verdict"] == "overdue_receivables"
    assert cash_forecast_result["overdue_cents"] == 187500
    assert cash_forecast_result["forecast_total_cents"] == 812500
    assert cash_forecast_result["forecast_total_usd"] == "8125.00"
    assert cash_forecast_result["beyond_horizon_cents"] == 0
    first = cash_forecast_result["rows"][0]
    assert first["week_start"] == "2026-03-16"
    assert first["lc_cents"] == 187500
    assert first["total_cents"] == 187500
    invoice_week = next(row for row in cash_forecast_result["rows"] if row["invoices_cents"])
    assert invoice_week["week_start"] == "2026-05-18"
    assert invoice_week["invoices_cents"] == 625000
    assert invoice_week["cumulative_cents"] == 812500


def test_cash_forecast_beyond_horizon(factory: Cli) -> None:
    make_invoice(factory)
    cash_forecast_result = factory.ok("finance cash-forecast", as_of="2026-03-20", weeks=2)
    assert cash_forecast_result["verdict"] == "scheduled"
    assert cash_forecast_result["forecast_total_cents"] == 0
    assert cash_forecast_result["beyond_horizon_cents"] == 625000
    assert cash_forecast_result["collection_share_pct"] == "0.00"
    assert len(cash_forecast_result["rows"]) == 2
