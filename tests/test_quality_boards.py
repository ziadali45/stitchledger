"""Quality and stock board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, inspect_roll_ok, make_bundle, trim_stock


def _closed_inspection(factory: Cli, code: str, inspector: str, defects: int = 0) -> None:
    factory.create("inspection", code=code, po_id="PO-1", kind="final", lot_size=1000, aql="2.5")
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
    payload = factory.negative("quality inspector-workload", as_of="2026-03-25", days=30)
    assert payload["verdict"] == "inspector_concentrated"
    assert payload["closed_lots"] == 3
    top = payload["rows"][0]
    assert top["inspector"] == "Nadia"
    assert top["closed_lots"] == 2
    assert top["share_pct"] == "66.67"


def test_defect_severity_mix_weighted_categories(factory: Cli) -> None:
    _closed_inspection(factory, "INS-A", "Nadia", defects=12)
    factory.create(
        "defect-record",
        inspection_id="INS-A",
        defect_code="NEEDLE-FRAGMENT",
        category="fabric",
        severity="critical",
        count=2,
    )
    factory.create(
        "defect-record",
        inspection_id="INS-A",
        defect_code="OPEN-SEAM",
        category="stitching",
        severity="major",
        count=10,
    )
    payload = factory.negative("quality severity-mix", as_of="2026-03-25", days=90)
    assert payload["verdict"] == "critical_present"
    assert payload["critical_defects"] == 2
    by_category = {entry["category"]: entry for entry in payload["rows"]}
    assert by_category["fabric"]["weighted_score"] == 20
    assert by_category["stitching"]["weighted_score"] == 30
    assert payload["rows"][0]["category"] == "stitching"


def test_rework_ageing_cost_prices_queue(factory: Cli) -> None:
    make_bundle(factory)
    factory.create(
        "rework-order",
        code="RW-OLD",
        bundle_id="BND-1",
        defect_code="OPEN-SEAM",
        quantity=120,
        opened_date="2026-02-01",
    )
    factory.create(
        "rework-order",
        code="RW-NEW",
        bundle_id="BND-1",
        defect_code="OPEN-SEAM",
        quantity=30,
        opened_date="2026-03-20",
    )
    payload = factory.negative(
        "quality rework-ageing-cost", as_of="2026-03-25", cost_cents_per_piece=100
    )
    assert payload["verdict"] == "rework_aged"
    assert payload["open_pieces"] == 150
    assert payload["pieces_over_month"] == 120
    assert payload["total_rework_cost_cents"] == 15000
    (entry,) = payload["rows"]
    assert entry["oldest_opened"] == "2026-02-01"


def test_final_audit_readiness_uninspected_urgent_then_ready(factory: Cli) -> None:
    payload = factory.negative("quality audit-readiness", as_of="2026-03-25")
    assert payload["verdict"] == "audit_not_ready"
    (entry,) = payload["rows"]
    assert entry["state"] == "uninspected_urgent"
    assert entry["days_to_ship"] == 7
    accept_final(factory)
    ready = factory.ok("quality audit-readiness", as_of="2026-03-25")
    assert ready["verdict"] == "audit_ready"
    assert ready["ready"] == 1


def test_shade_lot_fragmentation_small_lots(factory: Cli) -> None:
    inspect_roll_ok(factory)
    result = factory.ok("fabric shade-fragmentation", as_of="2026-03-25")
    assert result["verdict"] == "shade_consolidated"
    (entry,) = result["rows"]
    assert entry["shade_lots"] == 1
    assert entry["inspected_m"] == "1500.000"
    assert entry["small_lots"] == 0


def test_trim_cover_days_low_cover(factory: Cli) -> None:
    trim_stock(factory, 3000)
    payload = factory.negative("fabric trim-cover", as_of="2026-03-25", daily_pieces=1000)
    assert payload["verdict"] == "trim_cover_low"
    (entry,) = payload["rows"]
    assert entry["item_code"] == "LBL-1"
    assert entry["cover_days"] == "3.00"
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
    factory.create(
        "sample",
        code="SMP-1",
        style_id="ST-100",
        po_id="PO-1",
        kind="fit",
        sent_date="2026-03-01",
        due_date="2026-03-15",
    )
    payload = factory.negative("planning sample-ageing", as_of="2026-03-25")
    assert payload["verdict"] == "samples_overdue"
    assert payload["overdue"] == 1
    (entry,) = payload["rows"]
    assert entry["kind"] == "fit"
    assert entry["oldest_due"] == "2026-03-15"
