"""Tunable settings wired into domain rules, pipeline watches, search."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok
from tests.test_compliance import finding_with_capa
from tests.test_trade import milestone


def test_unknown_setting_refused(factory: Cli) -> None:
    refused = factory.refused("settings set", key="shift_pattern", value="two-shift", expect=2)
    assert refused["error"] == "unknown_setting"
    assert "four_point_limit" in refused["message"]


def test_setting_values_validated(factory: Cli) -> None:
    for key, value in (
        ("four_point_limit", "0"),
        ("four_point_limit", "abc"),
        ("aql_default", "3.0"),
        ("overhead_bp_default", "10001"),
        ("certificate_warn_days", "0"),
        ("certificate_warn_days", "366"),
    ):
        refused = factory.refused("settings set", key=key, value=value, expect=2)
        assert refused["error"] in {"out_of_range", "bad_choice", "bad_decimal", "bad_integer"}
    ok = factory.ok("settings set", key="aql_default", value="1.5")
    assert ok["value"] == "1.5"


def test_four_point_limit_setting_changes_verdict(factory: Cli) -> None:
    # Seeded inspection: 30 points over 1640yd x 71in scores under 40.
    result = inspect_roll_ok(factory)
    assert result["status"] == "inspected"
    factory.ok(
        "fabric-roll create",
        code="R-2",
        fabric_code="FAB-1",
        colour="navy",
        width_cm="180",
        gsm="180",
        length_m="1500",
    )
    factory.ok("settings set", key="four_point_limit", value="0.5")
    strict = factory.ok(
        "fabric-roll inspect",
        key="R-2",
        inspected_m="1500",
        points="30",
        length_yards="1640",
        width_inches="71",
    )
    assert strict["status"] == "rejected"
    assert strict["four_point"]["verdict"] == "reject"


def test_aql_default_setting_applies(factory: Cli) -> None:
    factory.ok("settings set", key="aql_default", value="1.0")
    created = factory.ok(
        "inspection create", code="INS-1", po_id="PO-1", kind="final", lot_size=1000
    )
    assert created["plan"]["aql"] == "1.0"
    explicit = factory.ok(
        "inspection create", code="INS-2", po_id="PO-1", kind="final", lot_size=1000, aql="4.0"
    )
    assert explicit["plan"]["aql"] == "4.0"
    assert explicit["accept_no"] > created["accept_no"]


def test_overhead_default_setting_applies(factory: Cli) -> None:
    baseline = factory.ok("style cost", key="ST-100", labour_rate_cents_per_minute=8)
    factory.ok("settings set", key="overhead_bp_default", value="2000")
    raised = factory.ok("style cost", key="ST-100", labour_rate_cents_per_minute=8)
    assert float(raised["overhead_cents"]) > float(baseline["overhead_cents"])
    explicit_zero = factory.ok(
        "style cost", key="ST-100", labour_rate_cents_per_minute=8, overhead_bp=0
    )
    assert explicit_zero["overhead_cents"] == "0.00"


def test_pipeline_new_watches_count(factory: Cli) -> None:
    finding_with_capa(factory)
    milestone(factory, "LC-1", 5000, due="2026-03-01")
    factory.ok(
        "fabric-test create",
        code="FT-1",
        roll_id="R-1",
        kind="shrinkage",
        result_value="-2",
        limit_value="4",
    )
    factory.ok(
        "finishing-entry create",
        code="FIN-1",
        po_id="PO-1",
        process="wash",
        quantity=100,
        entry_date="2026-03-20",
    )
    capa = factory.ok("pipeline run", kind="capa_watch", as_of="2026-03-20")
    assert capa["summary"]["capa_actions_overdue"] == 1
    lc = factory.ok("pipeline run", kind="lc_watch", as_of="2026-03-20")
    assert lc["summary"]["lc_milestones_overdue"] == 1
    tests_run = factory.ok("pipeline run", kind="fabric_test_watch", as_of="2026-03-20")
    assert tests_run["summary"]["fabric_tests_open"] == 1
    finishing = factory.ok("pipeline run", kind="finishing_watch", as_of="2026-03-20")
    assert finishing["summary"]["finishing_entries_open"] == 1


def test_certificate_warn_days_setting(factory: Cli) -> None:
    factory.ok(
        "certificate create",
        code="CERT-1",
        kind="social_audit",
        issuer="Example Audits",
        issued_date="2025-06-01",
        expiry_date="2026-08-01",
    )
    wide = factory.ok("pipeline run", kind="certificate_watch", as_of="2026-03-20")
    assert wide["summary"]["certificates_expiring"] == 0  # 134 days out, window 90
    factory.ok("settings set", key="certificate_warn_days", value="180")
    wider = factory.ok("pipeline run", kind="certificate_watch", as_of="2026-03-20")
    assert wider["summary"]["certificates_expiring"] == 1


def test_search_across_entities(factory: Cli) -> None:
    result = factory.ok("search", term="Northwind")
    assert result["total"] == 1
    assert result["groups"][0]["entity"] == "buyer"
    assert result["groups"][0]["matches"][0]["code"] == "B-01"
    by_code = factory.ok("search", term="PO-1")
    entities = {group["entity"] for group in by_code["groups"]}
    assert "purchase-order" in entities
    none = factory.ok("search", term="zzz-no-match")
    assert none["total"] == 0
    assert none["groups"] == []
    # LIKE wildcards in the term match literally, not as patterns.
    wildcard = factory.ok("search", term="%")
    assert wildcard["total"] == 0
