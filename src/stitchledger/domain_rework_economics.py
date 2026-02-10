"""Rework economics board: backlog cost against repair capacity.

Defect trend and inspector calibration read quality signals;
rework economics prices the backlog those signals create --
repair minutes, labour cost and scrap comparison for the open
rework queue."""

from __future__ import annotations

from stitchledger.boards import board_row

rework_economics_board = board_row(
    "rework_economics_board",
    "SELECT defect_code, orders, pieces, oldest_opened, newest_opened,"
    " SUM(pieces) OVER (ORDER BY oldest_opened, defect_code"
    "   ROWS UNBOUNDED PRECEDING) AS cumulative_pieces FROM ("
    " SELECT defect_code, COUNT(*) AS orders, SUM(quantity) AS pieces,"
    " MIN(opened_date) AS oldest_opened, MAX(opened_date) AS newest_opened"
    " FROM rework_orders WHERE status IN ('open', 'in_progress')"
    " GROUP BY defect_code)"
    " ORDER BY oldest_opened, defect_code",
    "defect_code; orders; pieces; oldest_opened; newest_opened;"
    " oldest_age_days=max(days_since(oldest_opened), 0);"
    " rework_cost_cents=pieces * rework_rate;"
    " scrap_cost_cents=pieces * scrap_rate;"
    " saving_vs_scrap_cents=pieces * (scrap_rate - rework_rate);"
    " cumulative_pieces;"
    " clear_by_day=ceil(cumulative_pieces / capacity);"
    " clear_by_date=date_plus(clear_by_day)",
    "'queue_clear' if not total('pieces')"
    " else 'backlog_exceeds_week'"
    "   if ceil(total('pieces') / capacity) > 7"
    " else 'scrap_cheaper' if scrap_rate < rework_rate"
    " else 'rework_cheaper_than_scrap'",
    "rework_cents_per_piece=rework_rate;"
    " scrap_cents_per_piece=scrap_rate; daily_capacity_pieces=capacity;"
    " open_pieces=total('pieces');"
    " total_rework_cost_cents=total('pieces') * rework_rate;"
    " total_scrap_cost_cents=total('pieces') * scrap_rate;"
    " saving_vs_scrap_cents=total('pieces') * (scrap_rate - rework_rate);"
    " days_to_clear=int(ceil(total('pieces') / capacity)"
    "   if total('pieces') else 0)",
    board_params="rework_cents_per_piece:int:0..10000000;"
    " scrap_cents_per_piece:int:0..10000000; daily_capacity_pieces:int=100:1..10000000",
    derive="rework_rate=rework_cents_per_piece; scrap_rate=scrap_cents_per_piece;"
    " capacity=daily_capacity_pieces",
    doc="""Open rework queue by defect code: cost, scrap alternative, clearance.

    Codes clear oldest-first at the stated daily capacity, so each
    row states the day its pieces finish if nothing new arrives.
    Rework cost is compared with scrapping the same pieces at the
    stated garment value, code by code and in total.
    """,
)
