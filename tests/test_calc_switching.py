"""Exact outcomes for rectifying and sequential sampling calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

SWITCHING_CASES = calc_rows(
    "aoq|lot_size,sample_size,accept_no,defect_rate_pct",
    "1000;80;7;2.5|acceptance_probability=0.9989;aoq_pct=2.2975;average_total_inspection=81.01;"
    "screening_share_pct=0.11",
    "1000;80;7;10|acceptance_probability=0.4530;aoq_pct=4.1672;average_total_inspection=583.28;"
    "screening_share_pct=54.70",
    "1000;80;7;0|acceptance_probability=1.0000;aoq_pct=0.0000;average_total_inspection=80.00;"
    "screening_share_pct=0.00",
    "aoql|lot_size,sample_size,accept_no",
    "1000;80;7|aoql_pct=5.1427;at_defect_rate_pct=7.25;scan_step_pct=0.05",
    "500;50;5|aoql_pct=5.7027;at_defect_rate_pct=8.70",
    "double-sampling-asn|sample1,accept1,reject1,sample2,defect_rate_pct",
    "50;2;5;50;2.5|accept_on_first_probability=0.8685;reject_on_first_probability=0.0091;"
    "continue_probability=0.1224;average_sample_number=56.12",
    "50;2;5;50;8|accept_on_first_probability=0.2381;reject_on_first_probability=0.3712;"
    "continue_probability=0.3907;average_sample_number=69.54",
    "sprt-boundaries|aql_pct,ltpd_pct",
    "1;5|slope_defectives_per_piece=0.0250;accept_intercept=-1.7510;reject_intercept=1.3639",
    "sprt-boundaries|aql_pct,ltpd_pct,alpha_bp,beta_bp",
    "2.5;10;1000;500|slope_defectives_per_piece=0.0546;accept_intercept=-1.5353;"
    "reject_intercept=1.9712",
    "producer-consumer-risk|sample_size,accept_no,aql_pct,ltpd_pct",
    "80;7;2.5;10|acceptance_at_aql=0.9989;producer_risk_pct=0.11;acceptance_at_ltpd=0.4530;"
    "consumer_risk_pct=45.30",
    "rectifying-cost|lot_size,sample_size,accept_no,defect_rate_pct,inspect_cents,escape_cents",
    "1000;80;7;10;5;200|average_total_inspection=583.28;expected_escaped_defectives=41.67;"
    "inspection_cost_cents=2916;escape_cost_cents=8334;total_cost_cents=11251",
)


@calc_cases(SWITCHING_CASES, "quality")
def test_switching_calculator_exact_outcomes() -> None:
    pass


SWITCHING_REFUSALS = refusal_rows(
    "aoq|lot_size=100;sample_size=200;accept_no=7;defect_rate_pct=2.5|sample_exceeds_lot",
    "aoq|lot_size=1000;sample_size=80;accept_no=90;defect_rate_pct=2.5|accept_exceeds_sample",
    "double-sampling-asn|sample1=50;accept1=5;reject1=5;sample2=50;defect_rate_pct=2.5|"
    "bad_double_plan",
    "sprt-boundaries|aql_pct=5;ltpd_pct=5|ltpd_not_above_aql",
    "sprt-boundaries|aql_pct=1;ltpd_pct=5;alpha_bp=0|zero_risk",
    "producer-consumer-risk|sample_size=80;accept_no=7;aql_pct=10;ltpd_pct=2.5|ltpd_not_above_aql",
)


@calc_refusals(SWITCHING_REFUSALS)
def test_switching_calculator_refusals() -> None:
    pass
