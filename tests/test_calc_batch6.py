"""Sixth calculator batch: exact values and refusals."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

BATCH6_CASES = calc_rows(
    "marker-length|consumption_m_per_garment,garments_per_lay,marker_efficiency_bp",
    "1.2;50;8500|net_fabric_m=60.00;marker_length_m=70.59;total_with_end_loss_m=70.69",
    "bundle-ticket-count|colour_size_cells,pieces_per_cell,bundle_size",
    "12;90;20|tickets_per_cell=5;total_tickets=60;naive_tickets=54;extra_tickets_from_cells=6",
    "escape-cost|shipped_pieces,defect_bp,detection_bp,cost_cents_per_escape",
    "10000;200;9000;5000|expected_escapes=20.00;expected_cost_cents=100000;"
    "escapes_per_thousand=2.00;verdict=escape_risk",
    "process-drift|early_defects,early_inspected,late_defects,late_inspected",
    "10;1000;30;1000|early_rate_pct=1.00;late_rate_pct=3.00;relative_drift_pct=200.00;"
    "verdict=drifting",
    "20;1000;22;1000|verdict=stable",
    "buyer-credit-limit|avg_monthly_paid_cents,open_order_cents,late_payment_bp",
    "1000000;3000000;1000|history_cap_cents=2000000;book_cap_cents=1500000;"
    "credit_limit_cents=1350000;binding=order_book",
    "profit-sensitivity|price_cents,fabric_cents,labour_cents,other_cents,fabric_rise_bp,"
    "efficiency_drop_bp",
    "625;240;150;100;1000;1000|base_margin_pct=21.60;fabric_rise_margin_pct=17.76;"
    "efficiency_drop_margin_pct=18.93;combined_margin_pct=15.09;verdict=resilient",
    "pallet-pattern|pallet_length_cm,pallet_width_cm,carton_length_cm,carton_width_cm,layers",
    "120;100;60;40;5|cartons_per_layer=4;orientation=straight;cartons_per_pallet=20;"
    "footprint_utilisation_pct=80.00",
    "rollover-cost|cartons,storage_cents_per_carton_day,days_to_next_sailing,rebooking_cents,"
    "order_value_cents,penalty_bp",
    "100;50;7;10000;625000;100|storage_cents=35000;penalty_cents=6250;total_rollover_cents=51250",
)


@calc_cases(BATCH6_CASES)
def test_batch6_cases() -> None:
    pass


BATCH6_REFUSALS = refusal_rows(
    "pallet-pattern|pallet_length_cm=120;pallet_width_cm=100;carton_length_cm=130;"
    "carton_width_cm=110;layers=5|carton_exceeds_pallet",
)


@calc_refusals(BATCH6_REFUSALS)
def test_batch6_refusals() -> None:
    pass
