"""LC exposure, certificate expiry and freight quote freshness outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def milestone(factory: Cli, code: str, pct_bp: int, due: str, po: str = "PO-1") -> None:
    factory.create("lc-milestone", code=code, po_id=po, name=code, pct_bp=pct_bp, due_date=due)


def certificate(factory: Cli, code: str, kind: str, expiry: str) -> None:
    factory.create(
        "certificate",
        code,
        kind=kind,
        issuer="Example Audits",
        issued_date="2025-01-01",
        expiry_date=expiry,
    )


def quote(
    factory: Cli,
    code: str,
    carrier: str,
    destination: str,
    rate: str,
    transit: int,
    valid_until: str,
) -> None:
    factory.create(
        "freight-quote",
        code,
        carrier=carrier,
        method="sea",
        origin="Alexandria",
        destination=destination,
        rate_cents_per_cbm=rate,
        transit_days=transit,
        valid_until=valid_until,
    )


def test_lc_exposure_under_scheduled_then_overdue_then_due_soon(factory: Cli) -> None:
    # Seeded PO-1 ships 2026-04-01 with no milestones scheduled.
    lc_exposure_payload = factory.negative("lc exposure", as_of="2026-03-31")
    assert lc_exposure_payload["verdict"] == "under_scheduled_present"
    (row,) = lc_exposure_payload["rows"]
    assert row["po"] == "PO-1"
    assert row["buyer"] == "B-01"
    assert row["po_value_cents"] == 625000
    assert row["allocated_bp"] == 0
    assert row["unscheduled_cents"] == 625000
    assert row["coverage_pct"] == "0.00"
    assert row["state"] == "under_scheduled"
    milestone(factory, "LC-1", 3000, "2026-03-01")
    milestone(factory, "LC-2", 7000, "2026-04-15")
    lc_exposure_payload = factory.negative("lc exposure", as_of="2026-03-31")
    assert lc_exposure_payload["verdict"] == "lc_overdue"
    (row,) = lc_exposure_payload["rows"]
    assert row["allocated_bp"] == 10000
    assert row["scheduled_cents"] == 625000
    assert row["coverage_pct"] == "100.00"
    # 30% of 625,000c overdue since 2026-03-01; 70% due inside horizon.
    assert row["overdue_cents"] == 187500
    assert row["due_soon_cents"] == 437500
    assert row["next_due"] == "2026-03-01"
    assert row["state"] == "overdue"
    factory.ok("lc-milestone transition", key="LC-1", to="overdue")
    factory.ok("lc-milestone claim", key="LC-1")
    factory.ok("lc-milestone pay", key="LC-1")
    factory.create("purchase-order", code="PO-2", quantity=500, ship_date="2026-08-01")
    milestone(factory, "LC-3", 4000, "2026-07-01", po="PO-2")
    lc_exposure_payload = factory.ok("lc exposure", as_of="2026-03-31")
    assert lc_exposure_payload["verdict"] == "due_soon_present"
    assert lc_exposure_payload["orders"] == 2
    assert lc_exposure_payload["total_po_value_cents"] == 937500
    assert lc_exposure_payload["total_scheduled_cents"] == 750000
    assert lc_exposure_payload["total_unscheduled_cents"] == 187500
    assert lc_exposure_payload["total_overdue_cents"] == 0
    assert lc_exposure_payload["total_due_soon_cents"] == 437500
    assert lc_exposure_payload["total_paid_cents"] == 187500
    first, second = lc_exposure_payload["rows"]
    assert first["state"] == "due_soon"
    assert first["paid_cents"] == 187500
    # PO-2 ships beyond the horizon: partial schedule is not yet risk.
    assert second["po"] == "PO-2"
    assert second["allocated_bp"] == 4000
    assert second["scheduled_cents"] == 125000
    assert second["coverage_pct"] == "40.00"
    assert second["state"] == "partial_future"
    lc_exposure_refused = factory.unusable(
        "lc", "exposure", "--as-of", "2026-03-31", "--horizon-days", "366"
    )
    assert lc_exposure_refused["error"] == "out_of_range"


def test_certificate_risk_expired_overrides_stored_status(factory: Cli) -> None:
    empty = factory.ok("certificate risk-board", as_of="2026-03-31")
    assert empty["verdict"] == "no_certificates"
    assert empty["at_risk"] == []
    certificate(factory, "CERT-SOCIAL", "social_audit", "2026-03-01")
    certificate(factory, "CERT-ORGANIC", "organic", "2026-05-15")
    certificate(factory, "CERT-QUALITY", "quality_system", "2027-03-31")
    certificate(factory, "CERT-CHEM", "chemical", "2026-04-15")
    factory.ok("certificate transition", key="CERT-CHEM", to="revoked")
    certificate_risk_payload = factory.negative("certificate risk-board", as_of="2026-03-31")
    assert certificate_risk_payload["verdict"] == "expired_present"
    assert certificate_risk_payload["kinds"] == 4
    assert certificate_risk_payload["expired"] == 1
    assert certificate_risk_payload["expiring_soon"] == 1
    assert certificate_risk_payload["current"] == 1
    assert certificate_risk_payload["revoked"] == 1
    by_kind = {row["kind"]: row for row in certificate_risk_payload["rows"]}
    assert by_kind["social_audit"]["state"] == "expired_present"
    assert by_kind["social_audit"]["expired"] == 1
    assert by_kind["organic"]["state"] == "expiring_soon"
    assert by_kind["organic"]["earliest_expiry"] == "2026-05-15"
    assert by_kind["quality_system"]["state"] == "current"
    assert by_kind["chemical"]["state"] == "revoked_only"
    assert by_kind["chemical"]["earliest_expiry"] is None
    social, organic = certificate_risk_payload["at_risk"]
    assert social["code"] == "CERT-SOCIAL"
    assert social["stored_status"] == "valid"
    assert social["state"] == "expired"
    assert social["days_to_expiry"] == -30
    assert organic["code"] == "CERT-ORGANIC"
    assert organic["state"] == "expiring_soon"
    assert organic["days_to_expiry"] == 45
    narrow = factory.negative("certificate risk-board", as_of="2026-03-31", horizon_days=30)
    assert narrow["expiring_soon"] == 0
    assert [row["code"] for row in narrow["at_risk"]] == ["CERT-SOCIAL"]


def test_certificate_risk_current_and_expiring(factory: Cli) -> None:
    certificate(factory, "CERT-ORGANIC", "organic", "2026-05-15")
    certificate_risk_payload = factory.ok("certificate risk-board", as_of="2026-03-31")
    assert certificate_risk_payload["verdict"] == "expiring_soon"
    assert certificate_risk_payload["expiring_soon"] == 1


def test_certificate_risk_all_current(factory: Cli) -> None:
    certificate(factory, "CERT-QUALITY", "quality_system", "2027-03-31")
    certificate_risk_payload = factory.ok("certificate risk-board", as_of="2026-03-31")
    assert certificate_risk_payload["verdict"] == "certificates_current"
    assert certificate_risk_payload["current"] == 1
    assert certificate_risk_payload["at_risk"] == []


def test_freight_quote_board_stale_and_dead_lane(factory: Cli) -> None:
    empty = factory.ok("freight quote-board", as_of="2026-03-31")
    assert empty["verdict"] == "no_quotes"
    assert empty["rows"] == []
    quote(factory, "Q-STALE", "Maersk", "Hamburg", "40.00", 20, "2026-03-01")
    quote(factory, "Q-LIVE", "Oceanic", "Hamburg", "60.00", 25, "2026-04-30")
    quote(factory, "Q-FAST", "Maersk", "Hamburg", "95.00", 10, "2026-04-10")
    quote(factory, "Q-OLD", "Hapag", "Rotterdam", "50.00", 18, "2026-02-28")
    factory.ok("freight-quote transition", key="Q-OLD", to="expired")
    freight_quote_payload = factory.negative("freight quote-board", as_of="2026-03-31")
    assert freight_quote_payload["verdict"] == "stale_quotes_present"
    assert freight_quote_payload["lanes"] == 2
    assert [row["code"] for row in freight_quote_payload["stale_quotes"]] == ["Q-STALE"]
    hamburg, rotterdam = freight_quote_payload["rows"]
    assert hamburg["destination"] == "Hamburg"
    assert hamburg["quotes"] == 3
    assert hamburg["carriers"] == 2
    assert hamburg["active"] == 3
    assert hamburg["stale"] == 1
    assert hamburg["expiring_soon"] == 1
    # Live spread excludes the stale 40.00 quote.
    assert hamburg["min_live_rate_cents"] == 6000
    assert hamburg["max_live_rate_cents"] == 9500
    assert hamburg["fastest_live_transit_days"] == 10
    assert hamburg["state"] == "stale_present"
    assert rotterdam["destination"] == "Rotterdam"
    assert rotterdam["expired"] == 1
    assert rotterdam["min_live_rate_cents"] is None
    assert rotterdam["state"] == "no_live_quote"


def test_freight_quote_board_current_and_expiring(factory: Cli) -> None:
    quote(factory, "Q-LIVE", "Oceanic", "Hamburg", "60.00", 25, "2026-06-30")
    freight_quote_payload = factory.ok("freight quote-board", as_of="2026-03-31")
    assert freight_quote_payload["verdict"] == "quotes_current"
    assert freight_quote_payload["rows"][0]["state"] == "current"
    quote(factory, "Q-SOON", "Maersk", "Hamburg", "55.00", 22, "2026-04-10")
    freight_quote_payload = factory.ok("freight quote-board", as_of="2026-03-31")
    assert freight_quote_payload["verdict"] == "expiring_soon"
    assert freight_quote_payload["rows"][0]["expiring_soon"] == 1
    assert freight_quote_payload["rows"][0]["min_live_rate_cents"] == 5500


def test_trade_risk_reports(factory: Cli) -> None:
    milestone(factory, "LC-1", 3000, "2026-03-01")
    milestone(factory, "LC-2", 7000, "2026-04-15")
    factory.create("purchase-order", code="PO-2", quantity=500, ship_date="2026-08-01")
    milestone(factory, "LC-3", 4000, "2026-07-01", po="PO-2")
    coverage = factory.ok("report run", name="lc-coverage-by-buyer", as_of="2026-03-31")
    (row,) = coverage["rows"]
    assert row["buyer"] == "B-01"
    assert row["open_orders"] == 2
    assert row["po_value_cents"] == 937500
    assert row["scheduled_cents"] == 750000
    assert row["unscheduled_cents"] == 187500
    assert row["coverage_pct"] == 80.0
    assert row["overdue_cents"] == 187500
    certificate(factory, "CERT-SOCIAL", "social_audit", "2026-03-01")
    certificate(factory, "CERT-ORGANIC", "organic", "2026-05-15")
    certificate(factory, "CERT-QUALITY", "quality_system", "2027-03-31")
    certificate(factory, "CERT-CHEM", "chemical", "2026-04-15")
    factory.ok("certificate transition", key="CERT-CHEM", to="revoked")
    issuers = factory.ok("report run", name="certificate-expiry-by-issuer", as_of="2026-03-31")
    (row,) = issuers["rows"]
    assert row["issuer"] == "Example Audits"
    assert row["certificates"] == 4
    assert row["kinds"] == 4
    assert row["expired"] == 1
    assert row["expiring_90d"] == 1
    assert row["current"] == 1
    assert row["revoked"] == 1
    assert row["earliest_expiry"] == "2026-03-01"
    quote(factory, "Q-STALE", "Maersk", "Hamburg", "40.00", 20, "2026-03-01")
    quote(factory, "Q-LIVE", "Oceanic", "Hamburg", "60.00", 25, "2026-04-30")
    quote(factory, "Q-FAST", "Maersk", "Hamburg", "95.00", 10, "2026-04-10")
    quote(factory, "Q-OLD", "Hapag", "Rotterdam", "50.00", 18, "2026-02-28")
    factory.ok("freight-quote transition", key="Q-OLD", to="expired")
    carriers = factory.ok(
        "report run", name="freight-quote-staleness-by-carrier", as_of="2026-03-31"
    )
    maersk, hapag, oceanic = carriers["rows"]
    assert maersk["carrier"] == "Maersk"
    assert maersk["quotes"] == 2
    assert maersk["active"] == 2
    assert maersk["stale"] == 1
    assert maersk["expiring_30d"] == 1
    assert maersk["live_lanes"] == 1
    assert maersk["min_live_rate_cents"] == 9500
    assert hapag["expired"] == 1
    assert hapag["live_lanes"] == 0
    assert hapag["min_live_rate_cents"] is None
    assert oceanic["expiring_30d"] == 1
    assert oceanic["min_live_rate_cents"] == 6000
