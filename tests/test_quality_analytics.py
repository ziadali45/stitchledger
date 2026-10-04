"""Defect trend, inspector calibration and rework-economics outcomes."""

from __future__ import annotations

from tests.conftest import Cli, index_by, make_bundle, outcome_run


def inspection(
    factory: Cli, code: str, inspected: str, defects_found: int = 0, inspector: str = "Nadia"
) -> None:
    factory.inspection(code, aql="2.5")
    factory.ok(
        "inspection result",
        key=code,
        defects_found=defects_found,
        inspector=inspector,
        inspected_date=inspected,
    )


def defect(
    factory: Cli, inspection_code: str, code: str, category: str, severity: str, count: int
) -> None:
    factory.defect_record(
        inspection_id=inspection_code,
        defect_code=code,
        category=category,
        severity=severity,
        count=count,
    )


def defects(
    factory: Cli, inspection_code: str, rows: tuple[tuple[str, str, str, int], ...]
) -> None:
    """Seed defect rows on one inspection: code, category, severity, count."""
    for code, category, severity, count in rows:
        defect(factory, inspection_code, code, category, severity, count)


def _leaf(factory: Cli, name: str, *, outcome: str = "ok", **fields: object) -> dict:
    """One quality leaf at 2026-03-31, in the stated outcome."""
    return outcome_run(factory, outcome)(f"quality {name}", as_of="2026-03-31", **fields)


def test_defect_trend_rising_falling_new_and_cleared(factory: Cli) -> None:
    empty = _leaf(factory, "defect-trend", window_days=30)
    assert empty["verdict"] == "no_defects"
    assert empty["rows"] == []
    inspection(factory, "INS-CUR", "2026-03-20")
    defects(
        factory,
        "INS-CUR",
        (
            ("OPEN-SEAM", "stitching", "major", 30),
            ("SHADE-BAND", "fabric", "critical", 5),
            ("SIZE-OFF", "measurement", "minor", 10),
        ),
    )
    inspection(factory, "INS-PRIOR", "2026-02-15")
    defects(
        factory,
        "INS-PRIOR",
        (
            ("OPEN-SEAM", "stitching", "major", 20),
            ("SIZE-OFF", "measurement", "minor", 20),
            ("BUTTON-MISSING", "trim", "major", 10),
        ),
    )
    defect_trend_payload = _leaf(factory, "defect-trend", outcome="negative", window_days=30)
    assert defect_trend_payload["verdict"] == "rising_defects"
    assert defect_trend_payload["current_window"] == ["2026-03-01", "2026-03-31"]
    assert defect_trend_payload["prior_window"] == ["2026-01-30", "2026-03-01"]
    assert defect_trend_payload["total_current"] == 45
    assert defect_trend_payload["total_prior"] == 50
    assert defect_trend_payload["rising_categories"] == ["stitching"]
    by_category = index_by(defect_trend_payload["rows"], "category")
    stitching = by_category["stitching"]
    assert stitching["current_defects"] == 30
    assert stitching["prior_defects"] == 20
    assert stitching["change"] == 10
    assert stitching["change_pct"] == "50.00"
    assert stitching["share_pct"] == "66.67"
    assert stitching["weighted_current"] == 60
    assert stitching["state"] == "rising"
    fabric = by_category["fabric"]
    assert fabric["change_pct"] is None
    assert fabric["critical_current"] == 5
    assert fabric["weighted_current"] == 25
    assert fabric["state"] == "new"
    assert by_category["measurement"]["change_pct"] == "-50.00"
    assert by_category["measurement"]["state"] == "falling"
    assert by_category["trim"]["current_defects"] == 0
    assert by_category["trim"]["state"] == "cleared"


def test_defect_trend_improving(factory: Cli) -> None:
    inspection(factory, "INS-CUR", "2026-03-20")
    defect(factory, "INS-CUR", "OPEN-SEAM", "stitching", "major", 10)
    inspection(factory, "INS-PRIOR", "2026-02-15")
    defect(factory, "INS-PRIOR", "OPEN-SEAM", "stitching", "major", 40)
    defect_trend_payload = _leaf(factory, "defect-trend", window_days=30)
    assert defect_trend_payload["verdict"] == "improving"
    assert defect_trend_payload["total_current"] == 10
    assert defect_trend_payload["total_prior"] == 40
    assert defect_trend_payload["rows"][0]["change_pct"] == "-75.00"
    assert defect_trend_payload["rows"][0]["state"] == "falling"
    defect_trend_refused = factory.unusable(
        "quality", "defect-trend", "--as-of", "2026-03-31", "--window-days", "0"
    )
    assert defect_trend_refused["error"] == "out_of_range"


def test_inspector_calibration_flags_lenient_and_harsh(factory: Cli) -> None:
    empty = _leaf(factory, "inspector-calibration")
    assert empty["verdict"] == "no_closed_inspections"
    for index in range(4):
        inspection(factory, f"INS-LENA-{index}", "2026-03-20", 1, "Lena")
        inspection(factory, f"INS-HASSAN-{index}", "2026-03-20", 12, "Hassan")
    for index, defects in enumerate((3, 3, 9, 9)):
        inspection(factory, f"INS-NADIA-{index}", "2026-03-20", defects, "Nadia")
    inspection(factory, "INS-SAM-0", "2026-03-20", 3, "Sam")
    inspector_calibration_payload = _leaf(factory, "inspector-calibration", outcome="negative")
    assert inspector_calibration_payload["verdict"] == "calibration_review"
    assert inspector_calibration_payload["lots"] == 13
    assert inspector_calibration_payload["sampled"] == 1040
    assert inspector_calibration_payload["defects"] == 79
    # Pooled density 79 defects over 1,040 sampled = 7.60 per hundred.
    assert inspector_calibration_payload["pooled_defects_per_hundred"] == "7.60"
    assert inspector_calibration_payload["suspects"] == ["Hassan", "Lena"]
    by_inspector = index_by(inspector_calibration_payload["rows"], "inspector")
    lena = by_inspector["Lena"]
    assert lena["accept_rate_pct"] == "100.00"
    assert lena["defects_per_hundred"] == "1.25"
    assert lena["density_ratio"] == "0.16"
    assert lena["state"] == "lenient_suspect"
    hassan = by_inspector["Hassan"]
    assert hassan["accepted"] == 0
    assert hassan["rejected"] == 4
    assert hassan["defects_per_hundred"] == "15.00"
    assert hassan["density_ratio"] == "1.97"
    assert hassan["state"] == "harsh_suspect"
    nadia = by_inspector["Nadia"]
    assert nadia["accept_rate_pct"] == "50.00"
    assert nadia["defects_per_hundred"] == "7.50"
    assert nadia["density_ratio"] == "0.99"
    assert nadia["state"] == "calibrated"
    assert by_inspector["Sam"]["state"] == "insufficient_data"


def test_rework_economics_queue_cost_and_clearance(factory: Cli) -> None:
    empty = _leaf(factory, "rework-economics", rework_cents_per_piece=40, scrap_cents_per_piece=600)
    assert empty["verdict"] == "queue_clear"
    assert empty["open_pieces"] == 0
    assert empty["days_to_clear"] == 0
    make_bundle(factory, "BND-1", 1000)
    for rework_economics_code, defect_code, quantity, opened in (
        ("RW-1", "OPEN-SEAM", 300, "2026-03-01"),
        ("RW-2", "OPEN-SEAM", 200, "2026-03-20"),
        ("RW-3", "STAIN", 100, "2026-03-10"),
        ("RW-OLD", "BROKEN-NEEDLE", 50, "2026-02-01"),
    ):
        factory.rework_order(
            rework_economics_code, defect_code=defect_code, quantity=quantity, opened_date=opened
        )
    factory.ok("rework-order transition", key="RW-OLD", to="scrapped")
    rework_economics_payload = _leaf(
        factory,
        "rework-economics",
        rework_cents_per_piece=40,
        scrap_cents_per_piece=600,
        daily_capacity_pieces=100,
    )
    assert rework_economics_payload["verdict"] == "rework_cheaper_than_scrap"
    assert rework_economics_payload["open_pieces"] == 600
    assert rework_economics_payload["total_rework_cost_cents"] == 24000
    assert rework_economics_payload["total_scrap_cost_cents"] == 360000
    assert rework_economics_payload["saving_vs_scrap_cents"] == 336000
    assert rework_economics_payload["days_to_clear"] == 6
    seam, stain = rework_economics_payload["rows"]
    assert seam["defect_code"] == "OPEN-SEAM"
    assert seam["orders"] == 2
    assert seam["pieces"] == 500
    assert seam["oldest_age_days"] == 30
    assert seam["rework_cost_cents"] == 20000
    assert seam["scrap_cost_cents"] == 300000
    assert seam["cumulative_pieces"] == 500
    assert seam["clear_by_day"] == 5
    assert seam["clear_by_date"] == "2026-04-05"
    assert stain["oldest_age_days"] == 21
    assert stain["cumulative_pieces"] == 600
    assert stain["clear_by_date"] == "2026-04-06"
    slow = _leaf(
        factory,
        "rework-economics",
        outcome="negative",
        rework_cents_per_piece=40,
        scrap_cents_per_piece=600,
        daily_capacity_pieces=50,
    )
    assert slow["verdict"] == "backlog_exceeds_week"
    assert slow["days_to_clear"] == 12
    scrap = _leaf(
        factory,
        "rework-economics",
        outcome="negative",
        rework_cents_per_piece=700,
        scrap_cents_per_piece=600,
        daily_capacity_pieces=100,
    )
    assert scrap["verdict"] == "scrap_cheaper"
    assert scrap["saving_vs_scrap_cents"] == -60000


def test_quality_analytics_reports(factory: Cli) -> None:
    inspection(factory, "INS-CUR", "2026-03-20", 3, "Nadia")
    defects(
        factory,
        "INS-CUR",
        (("OPEN-SEAM", "stitching", "major", 30), ("SHADE-BAND", "fabric", "critical", 5)),
    )
    inspection(factory, "INS-PRIOR", "2026-02-15", 9, "Hassan")
    defect(factory, "INS-PRIOR", "OPEN-SEAM", "stitching", "major", 20)
    trend = factory.ok("report run", name="defect-trend-by-category-month", as_of="2026-03-31")
    assert [
        (
            row["category"],
            row["month"],
            row["defects"],
            row["weighted_defects"],
            row["critical_defects"],
        )
        for row in trend["rows"]
    ] == [
        ("stitching", "2026-03", 30, 60, 0),
        ("fabric", "2026-03", 5, 25, 5),
        ("stitching", "2026-02", 20, 40, 0),
    ]
    density = factory.ok("report run", name="inspector-density-by-month", as_of="2026-03-31")
    assert [
        (
            row["inspector"],
            row["month"],
            row["lots"],
            row["accept_rate_pct"],
            row["defects_per_hundred"],
        )
        for row in density["rows"]
    ] == [("Nadia", "2026-03", 1, "100.00", "3.75"), ("Hassan", "2026-02", 1, "0.00", "11.25")]
    make_bundle(factory, "BND-1", 1000)
    for quality_analytics_code, defect_code, quantity, opened in (
        ("RW-1", "OPEN-SEAM", 300, "2026-03-01"),
        ("RW-2", "OPEN-SEAM", 200, "2026-03-20"),
        ("RW-3", "STAIN", 100, "2026-02-15"),
    ):
        factory.rework_order(
            quality_analytics_code, defect_code=defect_code, quantity=quantity, opened_date=opened
        )
    queue = factory.ok("report run", name="rework-queue-by-defect-age", as_of="2026-03-31")
    assert [
        (row["defect_code"], row["age_bucket"], row["orders"], row["pieces"])
        for row in queue["rows"]
    ] == [
        ("OPEN-SEAM", "8_14_days", 1, 200),
        ("OPEN-SEAM", "15_30_days", 1, 300),
        ("STAIN", "over_30_days", 1, 100),
    ]
