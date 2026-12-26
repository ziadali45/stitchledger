"""Fourth calculator batch: exact values and refusals."""

from __future__ import annotations

from tests.conftest import Cli, calc_cases, calc_refusals, calc_rows, refusal_rows

BATCH4_CASES = calc_rows(
    "sewing-speed|seam_length_cm,stitches_per_cm,machine_spm,handling_seconds",
    "50;5;5000;7|stitches=250;sewing_seconds=3.00;cycle_seconds=10.00;pieces_per_hour=360.00",
    "lay-fabric-cost|marker_length_m,plies,garments_per_marker,price_cents_per_m,wastage_bp",
    "6.5;80;5;200;300|demand_m=535.60;garments=400;lay_cost_cents=107120;"
    "cost_per_garment_cents=267.80",
    "aql-switching|severity,consecutive_accepts,rejects_in_last_five",
    "normal;5;0|next_severity=reduced",
    "normal;0;2|next_severity=tightened",
    "reduced;3;1|next_severity=normal",
    "tightened;2;0|next_severity=tightened",
    "defect-severity-score|inspected,critical,major,minor",
    "80;1;2;3|weighted_defects=19;score_per_hundred=23.75;defects_per_hundred=7.50;"
    "verdict=critical_present",
    "80;0;0;0|verdict=clean;score_per_hundred=0.00",
    "lc-discount|amount_cents,days,annual_rate_bp,fee_cents",
    "6250.00;60;600;5.00|discount_cents=6164;proceeds_cents=618336;effective_cost_pct=1.07",
    "freight-break-even|pieces,air_cents_per_garment,sea_cents_per_garment,delay_days,"
    "penalty_bp_per_week,order_value_cents",
    "1000;180;40;14;100;6250.00|air_premium_cents=140000;penalty_exposure_cents=12500;"
    "verdict=sea_cheaper",
    "1000;45;40;14;2000;6250.00|air_premium_cents=5000;penalty_exposure_cents=250000;"
    "verdict=air_cheaper",
    "container-cartons|carton_cbm,container_cbm,utilisation_bp",
    "0.12;67.7;8500|usable_cbm=57.5450;cartons_fit=479;fill_pct=84.90;verdict=fits",
    "container-cartons|carton_cbm",
    "80|cartons_fit=0;verdict=carton_too_large",
    "tna-buffer|remaining_task_days,available_days,buffer_bp",
    "40;50;1000|buffered_days=44.00;slack_days=6.00;verdict=on_track",
    "40;42;1000|slack_days=-2.00;verdict=late",
)


@calc_cases(BATCH4_CASES)
def test_batch4_cases() -> None:
    pass


BATCH4_REFUSALS = refusal_rows(
    "aql-switching|severity=loose;consecutive_accepts=0;rejects_in_last_five=0|bad_choice"
)


@calc_refusals(BATCH4_REFUSALS)
def test_batch4_refusals() -> None:
    pass


def test_batch4_via_cli(factory: Cli) -> None:
    batch4_via_result = factory.ok(
        "calc run",
        name="tna-buffer",
        params="remaining_task_days=40,available_days=50,buffer_bp=1000",
    )
    assert batch4_via_result["verdict"] == "on_track"
    batch4_via_refused = factory.refused(
        "calc run",
        name="aql-switching",
        params="severity=loose,consecutive_accepts=0,rejects_in_last_five=0",
        expect=2,
    )
    assert batch4_via_refused["error"] == "bad_choice"
