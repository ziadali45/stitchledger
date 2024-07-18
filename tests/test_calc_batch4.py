"""Fourth calculator batch: exact values and refusals."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import Cli

from stitchledger.engine import list_calcs, run_calc
from stitchledger.errors import StitchError


def test_registry_totals() -> None:
    assert list_calcs()["total"] == 141
    for group, total in (("production", 42), ("quality", 31), ("finance", 32), ("planning", 36)):
        assert list_calcs(group)["total"] == total


def test_sewing_speed_and_lay_cost() -> None:
    speed = run_calc(
        "sewing-speed",
        {
            "seam_length_cm": "50",
            "stitches_per_cm": "5",
            "machine_spm": "5000",
            "handling_seconds": "7",
        },
    )
    assert speed["stitches"] == Decimal("250")
    assert speed["sewing_seconds"] == Decimal("3.00")
    assert speed["cycle_seconds"] == Decimal("10.00")
    assert speed["pieces_per_hour"] == Decimal("360.00")
    lay = run_calc(
        "lay-fabric-cost",
        {
            "marker_length_m": "6.5",
            "plies": 80,
            "garments_per_marker": 5,
            "price_cents_per_m": 200,
            "wastage_bp": 300,
        },
    )
    assert lay["demand_m"] == Decimal("535.60")
    assert lay["garments"] == 400
    assert lay["lay_cost_cents"] == 107120
    assert lay["cost_per_garment_cents"] == Decimal("267.80")


def test_aql_switching_rules() -> None:
    reduced = run_calc(
        "aql-switching", {"severity": "normal", "consecutive_accepts": 5, "rejects_in_last_five": 0}
    )
    assert reduced["next_severity"] == "reduced"
    tightened = run_calc(
        "aql-switching", {"severity": "normal", "consecutive_accepts": 0, "rejects_in_last_five": 2}
    )
    assert tightened["next_severity"] == "tightened"
    back = run_calc(
        "aql-switching",
        {"severity": "reduced", "consecutive_accepts": 3, "rejects_in_last_five": 1},
    )
    assert back["next_severity"] == "normal"
    hold = run_calc(
        "aql-switching",
        {"severity": "tightened", "consecutive_accepts": 2, "rejects_in_last_five": 0},
    )
    assert hold["next_severity"] == "tightened"
    with pytest.raises(StitchError) as caught:
        run_calc(
            "aql-switching",
            {"severity": "loose", "consecutive_accepts": 0, "rejects_in_last_five": 0},
        )
    assert caught.value.code == "bad_choice"


def test_defect_severity_score() -> None:
    score = run_calc(
        "defect-severity-score", {"inspected": 80, "critical": 1, "major": 2, "minor": 3}
    )
    assert score["weighted_defects"] == 19
    assert score["score_per_hundred"] == Decimal("23.75")
    assert score["defects_per_hundred"] == Decimal("7.50")
    assert score["verdict"] == "critical_present"
    clean = run_calc(
        "defect-severity-score", {"inspected": 80, "critical": 0, "major": 0, "minor": 0}
    )
    assert clean["verdict"] == "clean"
    assert clean["score_per_hundred"] == Decimal("0.00")


def test_lc_discount_and_freight_break_even() -> None:
    discount = run_calc(
        "lc-discount",
        {"amount_cents": "6250.00", "days": 60, "annual_rate_bp": 600, "fee_cents": "5.00"},
    )
    assert discount["discount_cents"] == 6164
    assert discount["proceeds_cents"] == 618336
    assert discount["effective_cost_pct"] == Decimal("1.07")
    freight = run_calc(
        "freight-break-even",
        {
            "pieces": 1000,
            "air_cents_per_garment": 180,
            "sea_cents_per_garment": 40,
            "delay_days": 14,
            "penalty_bp_per_week": 100,
            "order_value_cents": "6250.00",
        },
    )
    assert freight["air_premium_cents"] == 141000
    assert freight["penalty_exposure_cents"] == 12500
    assert freight["verdict"] == "sea_cheaper"
    air = run_calc(
        "freight-break-even",
        {
            "pieces": 1000,
            "air_cents_per_garment": 45,
            "sea_cents_per_garment": 40,
            "delay_days": 14,
            "penalty_bp_per_week": 2000,
            "order_value_cents": "6250.00",
        },
    )
    assert air["air_premium_cents"] == 5000
    assert air["penalty_exposure_cents"] == 250000
    assert air["verdict"] == "air_cheaper"


def test_container_cartons_and_tna_buffer() -> None:
    container = run_calc(
        "container-cartons", {"carton_cbm": "0.12", "container_cbm": "67.7", "utilisation_bp": 8500}
    )
    assert container["usable_cbm"] == Decimal("57.5450")
    assert container["cartons_fit"] == 479
    assert container["fill_pct"] == Decimal("84.90")
    assert container["verdict"] == "fits"
    too_large = run_calc("container-cartons", {"carton_cbm": "80"})
    assert too_large["cartons_fit"] == 0
    assert too_large["verdict"] == "carton_too_large"
    buffer = run_calc(
        "tna-buffer", {"remaining_task_days": 40, "available_days": 50, "buffer_bp": 1000}
    )
    assert buffer["buffered_days"] == Decimal("44.00")
    assert buffer["slack_days"] == Decimal("6.00")
    assert buffer["verdict"] == "on_track"
    late = run_calc(
        "tna-buffer", {"remaining_task_days": 40, "available_days": 42, "buffer_bp": 1000}
    )
    assert late["slack_days"] == Decimal("-2.00")
    assert late["verdict"] == "late"


def test_batch4_via_cli(factory: Cli) -> None:
    result = factory.ok(
        "calc run",
        name="tna-buffer",
        params="remaining_task_days=40,available_days=50,buffer_bp=1000",
    )
    assert result["verdict"] == "on_track"
    refused = factory.refused(
        "calc run",
        name="aql-switching",
        params="severity=loose,consecutive_accepts=0,rejects_in_last_five=0",
        expect=2,
    )
    assert refused["error"] == "bad_choice"
