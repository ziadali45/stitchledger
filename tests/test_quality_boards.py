"""Quality and stock board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, inspect_roll_ok, make_bundle, pack, trim_stock


def _closed_inspection(factory: Cli, code: str, inspector: str, defects: int = 0) -> None:
    factory.inspection(code=code, kind="final", lot_size=1000, aql="2.5")
    factory.ok(
        "inspection result",
        key=code,
        defects_found=defects,
        inspector=inspector,
        inspected_date="2026-03-20",
    )


def test_inspector_workload_concentration(factory: Cli) -> None:
    _closed_inspection(factory, "INS-A", "Nadia", defects=3)
    _closed_inspection(factory, "INS-B", "Nadia", defects=1)
    _closed_inspection(factory, "INS-C", "Omar", defects=0)
    inspector_workload_payload = factory.negative(
        "quality inspector-workload", as_of="2026-03-25", days=30
    )
    assert inspector_workload_payload["verdict"] == "inspector_concentrated"
    assert inspector_workload_payload["closed_lots"] == 3
    top = inspector_workload_payload["rows"][0]
    assert top["inspector"] == "Nadia"
    assert top["closed_lots"] == 2
    assert top["share_pct"] == "66.67"


def test_defect_severity_mix_weighted_categories(factory: Cli) -> None:
    _closed_inspection(factory, "INS-A", "Nadia", defects=12)
    factory.defect_record(
        inspection_id="INS-A",
        defect_code="NEEDLE-FRAGMENT",
        category="fabric",
        severity="critical",
        count=2,
    )
    factory.defect_record(
        inspection_id="INS-A",
        defect_code="OPEN-SEAM",
        category="stitching",
        severity="major",
        count=10,
    )
    defect_severity_payload = factory.negative("quality severity-mix", as_of="2026-03-25", days=90)
    assert defect_severity_payload["verdict"] == "critical_present"
    assert defect_severity_payload["critical_defects"] == 2
    by_category = {
        defect_severity_entry["category"]: defect_severity_entry
        for defect_severity_entry in defect_severity_payload["rows"]
    }
    assert by_category["fabric"]["weighted_score"] == 20
    assert by_category["stitching"]["weighted_score"] == 30
    assert defect_severity_payload["rows"][0]["category"] == "stitching"


def test_rework_ageing_cost_prices_queue(factory: Cli) -> None:
    make_bundle(factory)
    factory.rework_order(
        code="RW-OLD", defect_code="OPEN-SEAM", quantity=120, opened_date="2026-02-01"
    )
    factory.rework_order(
        code="RW-NEW", defect_code="OPEN-SEAM", quantity=30, opened_date="2026-03-20"
    )
    rework_ageing_payload = factory.negative(
        "quality rework-ageing-cost", as_of="2026-03-25", cost_cents_per_piece=100
    )
    assert rework_ageing_payload["verdict"] == "rework_aged"
    assert rework_ageing_payload["open_pieces"] == 150
    assert rework_ageing_payload["pieces_over_month"] == 120
    assert rework_ageing_payload["total_rework_cost_cents"] == 15000
    (rework_ageing_entry,) = rework_ageing_payload["rows"]
    assert rework_ageing_entry["oldest_opened"] == "2026-02-01"


def test_final_audit_readiness_uninspected_urgent_then_ready(factory: Cli) -> None:
    final_audit_payload = factory.negative("quality audit-readiness", as_of="2026-03-25")
    assert final_audit_payload["verdict"] == "audit_not_ready"
    (final_audit_entry,) = final_audit_payload["rows"]
    assert final_audit_entry["state"] == "uninspected_urgent"
    assert final_audit_entry["days_to_ship"] == 7
    accept_final(factory)
    ready = factory.ok("quality audit-readiness", as_of="2026-03-25")
    assert ready["verdict"] == "audit_ready"
    assert ready["ready"] == 1


def test_shade_lot_fragmentation_small_lots(factory: Cli) -> None:
    inspect_roll_ok(factory)
    shade_lot_result = factory.ok("fabric shade-fragmentation", as_of="2026-03-25")
    assert shade_lot_result["verdict"] == "shade_consolidated"
    (shade_lot_entry,) = shade_lot_result["rows"]
    assert shade_lot_entry["shade_lots"] == 1
    assert shade_lot_entry["inspected_m"] == "1500.000"
    assert shade_lot_entry["small_lots"] == 0


def test_trim_cover_days_low_cover(factory: Cli) -> None:
    trim_stock(factory, 3000)
    trim_cover_payload = factory.negative(
        "fabric trim-cover", as_of="2026-03-25", daily_pieces=1000
    )
    assert trim_cover_payload["verdict"] == "trim_cover_low"
    (trim_cover_entry,) = trim_cover_payload["rows"]
    assert trim_cover_entry["item_code"] == "LBL-1"
    assert trim_cover_entry["cover_days"] == "3.00"
    covered = factory.ok("fabric trim-cover", as_of="2026-03-25", daily_pieces=100)
    assert covered["verdict"] == "trim_cover_ok"
    assert covered["rows"][0]["cover_days"] == "30.00"


def test_bundle_ageing_and_sample_ageing_empty(factory: Cli) -> None:
    bundles = factory.ok("planning bundle-ageing", as_of="2026-03-25")
    assert bundles["verdict"] == "bundles_moving"
    assert bundles["rows"] == []
    samples = factory.ok("planning sample-ageing", as_of="2026-03-25")
    assert samples["verdict"] == "samples_current"
    assert samples["overdue"] == 0


def test_sample_ageing_overdue_sent_sample(factory: Cli) -> None:
    factory.sample(code="SMP-1", sent_date="2026-03-01", due_date="2026-03-15")
    sample_ageing_payload = factory.negative("planning sample-ageing", as_of="2026-03-25")
    assert sample_ageing_payload["verdict"] == "samples_overdue"
    assert sample_ageing_payload["overdue"] == 1
    (sample_ageing_entry,) = sample_ageing_payload["rows"]
    assert sample_ageing_entry["kind"] == "fit"
    assert sample_ageing_entry["oldest_due"] == "2026-03-15"


# Defect-escape seeded arithmetic: PO-1 lot 1000 at AQL 2.5 samples
# 80 pieces. Three defects in sample is a 3.75% rate; packed 1000
# leaves 920 unsampled, so expected escapes are 920 * 3.75% = 34.50
# even though the lot accepts (Ac 7).


def test_defect_escapes_clear_before_packing(factory: Cli) -> None:
    payload = factory.ok("quality defect-escapes", as_of="2026-03-25")
    assert payload["verdict"] == "clear"
    (row,) = payload["rows"]
    assert row["po"] == "PO-1"
    assert row["packed"] == 0
    assert row["expected_escapes"] is None
    assert row["state"] == "not_packed"
    assert payload["total_expected_escapes"] == "0.00"


def test_defect_escapes_packed_without_final_is_unknown_not_zero(factory: Cli) -> None:
    pack(factory, 1000)
    payload = factory.negative("quality defect-escapes", as_of="2026-03-25")
    assert payload["verdict"] == "uninspected_packed_present"
    assert payload["uninspected_packed_orders"] == ["PO-1"]
    (row,) = payload["rows"]
    assert row["packed"] == 1000
    assert row["sampled"] == 0
    assert row["defect_rate_pct"] is None
    assert row["expected_escapes"] is None
    assert row["state"] == "uninspected_packed"


def test_defect_escapes_accepted_lot_still_carries_exposure(factory: Cli) -> None:
    accept_final(factory)
    pack(factory, 1000)
    payload = factory.negative("quality defect-escapes", as_of="2026-03-25")
    assert payload["verdict"] == "escape_risk_present"
    assert payload["escape_risk_orders"] == ["PO-1"]
    assert payload["total_expected_escapes"] == "34.50"
    (row,) = payload["rows"]
    assert row["sampled"] == 80
    assert row["defects_found"] == 3
    assert row["defect_rate_pct"] == "3.75"
    assert row["unsampled_packed"] == 920
    assert row["expected_escapes"] == "34.50"
    assert row["state"] == "escape_risk"


def test_defect_escapes_watch_band_under_stated_threshold(factory: Cli) -> None:
    accept_final(factory)
    pack(factory, 1000)
    payload = factory.negative("quality defect-escapes", as_of="2026-03-25", escape_threshold="40")
    assert payload["verdict"] == "escape_watch_present"
    assert payload["escape_threshold"] == "40.00"
    (row,) = payload["rows"]
    assert row["state"] == "escape_watch"


def test_defect_escapes_clean_sample_contains(factory: Cli) -> None:
    _closed_inspection(factory, "INS-Z", "Nadia", defects=0)
    pack(factory, 1000)
    payload = factory.ok("quality defect-escapes", as_of="2026-03-25")
    assert payload["verdict"] == "escapes_contained"
    (row,) = payload["rows"]
    assert row["defect_rate_pct"] == "0.00"
    assert row["expected_escapes"] == "0.00"
    assert row["state"] == "contained"


def test_defect_escapes_refuses_nonpositive_threshold(factory: Cli) -> None:
    factory.refused(
        "quality defect-escapes",
        as_of="2026-03-25",
        escape_threshold="0",
        expect=2,
        error="out_of_range",
    )
