"""Rework aging, first-pass yield and defect profile outcomes."""

from __future__ import annotations

from tests.conftest import Cli, close, make_bundle, open_final


def rework(factory: Cli, code: str, quantity: int, opened: str) -> None:
    factory.ok(
        "rework-order create",
        code=code,
        bundle_id="BND-1",
        defect_code="OPEN-SEAM",
        quantity=quantity,
        opened_date=opened,
    )


def test_rework_summary_ages_backlog_and_scrap_share(factory: Cli) -> None:
    make_bundle(factory)
    rework(factory, "RW-1", 40, "2026-02-20")
    rework(factory, "RW-2", 10, "2026-03-18")
    rework(factory, "RW-3", 30, "2026-03-01")
    factory.ok("rework-order transition", key="RW-3", to="in_progress")
    factory.ok("rework-order transition", key="RW-3", to="done")
    rework(factory, "RW-4", 10, "2026-03-01")
    factory.ok("rework-order transition", key="RW-4", to="scrapped")
    result = factory.refused("quality rework-summary", as_of="2026-03-20")
    assert result["verdict"] == "aged_backlog"
    assert result["open_pieces"] == 50
    assert result["aged_over_14d_pieces"] == 40
    assert result["age_buckets"]["15_30_days"] == {"orders": 1, "pieces": 40}
    assert result["age_buckets"]["0_7_days"] == {"orders": 1, "pieces": 10}
    assert result["scrap_share_pct"] == "25.00"
    assert result["by_status"]["done"] == {"orders": 1, "pieces": 30}
    assert result["oldest_open"][0]["code"] == "RW-1"
    assert result["oldest_open"][0]["age_days"] == 28


def test_rework_summary_current_when_recent(factory: Cli) -> None:
    make_bundle(factory)
    rework(factory, "RW-1", 5, "2026-03-19")
    result = factory.ok("quality rework-summary", as_of="2026-03-20")
    assert result["verdict"] == "current"
    assert result["scrap_share_pct"] == "0.00"


def test_first_pass_yield_by_kind(factory: Cli) -> None:
    factory.ok(
        "inspection create", code="INS-I", po_id="PO-1", kind="inline", lot_size=1000, aql="2.5"
    )
    close(factory, "INS-I", 3)
    open_final(factory, "INS-F")
    close(factory, "INS-F", 20)
    result = factory.ok("quality first-pass")
    assert result["lots"] == 2
    assert result["accepted"] == 1
    assert result["first_pass_yield_pct"] == "50.00"
    assert result["sampled"] == 160
    assert result["defects"] == 23
    assert result["defects_per_hundred"] == "14.38"
    by_kind = {row["kind"]: row for row in result["by_kind"]}
    assert by_kind["inline"]["first_pass_yield_pct"] == "100.00"
    assert by_kind["final"]["first_pass_yield_pct"] == "0.00"
    final_only = factory.ok("quality first-pass", kind="final")
    assert final_only["lots"] == 1
    assert final_only["kind_filter"] == "final"


def test_first_pass_no_closed_and_bad_kind(factory: Cli) -> None:
    result = factory.ok("quality first-pass")
    assert result["verdict"] == "no_closed_inspections"
    assert result["lots"] == 0
    refused = factory.refused("quality first-pass", kind="dockside", expect=2)
    assert refused["error"] == "bad_choice"


def defect(factory: Cli, code: str, category: str, severity: str, count: int) -> None:
    factory.ok(
        "defect-record create",
        inspection_id="INS-1",
        defect_code=code,
        category=category,
        count=count,
        severity=severity,
    )


def test_defect_profile_critical_present(factory: Cli) -> None:
    open_final(factory, "INS-1")
    defect(factory, "OPEN-SEAM", "stitching", "critical", 2)
    defect(factory, "BROKEN-STITCH", "stitching", "major", 5)
    defect(factory, "CHEST-WIDTH", "measurement", "major", 3)
    defect(factory, "LABEL-POSITION", "labelling", "minor", 1)
    result = factory.refused("purchase-order defect-profile", key="PO-1")
    assert result["verdict"] == "critical_present"
    assert result["total_defects"] == 11
    assert result["critical_defects"] == 2
    assert result["critical_share_pct"] == "18.18"
    assert result["defects_per_thousand_pieces"] == "11.00"
    assert result["by_category"][0] == {"category": "stitching", "defects": 7, "share_pct": "63.64"}
    assert result["top_defect_codes"][0] == {"defect_code": "BROKEN-STITCH", "defects": 5}


def test_defect_profile_empty_and_minor_only(factory: Cli) -> None:
    empty = factory.ok("purchase-order defect-profile", key="PO-1")
    assert empty["total_defects"] == 0
    assert empty["verdict"] == "no_critical"
    open_final(factory, "INS-1")
    defect(factory, "LABEL-POSITION", "labelling", "minor", 4)
    result = factory.ok("purchase-order defect-profile", key="PO-1")
    assert result["total_defects"] == 4
    assert result["critical_share_pct"] == "0.00"
