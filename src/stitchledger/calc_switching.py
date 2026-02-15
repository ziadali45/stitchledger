"""Rectifying and sequential sampling arithmetic.

Average outgoing quality, average total inspection, double-sampling
average sample number and Wald sequential boundaries: what a sampling
plan costs to run and what quality it actually ships, at stated true
defect rates. Acceptance probabilities use the shared Poisson
approximation.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Values, calcs_from, model_rows, poisson_acceptance
from stitchledger.engine import quality as C
from stitchledger.errors import fail


def _plan(values: Values) -> tuple[int, int, int]:
    lot = values.positive_int("lot_size")
    sample = values.positive_int("sample_size")
    accept = values.integer("accept_no")
    if sample > lot:
        fail("sample_exceeds_lot", "sample_size cannot exceed lot_size")
    if accept > sample:
        fail("accept_exceeds_sample", "accept_no cannot exceed sample_size")
    return lot, sample, accept


def _aoq_pct(lot: int, sample: int, accept: int, rate_pct: Decimal) -> Decimal:
    pa = poisson_acceptance(sample, accept, rate_pct / 100)
    return pa * rate_pct * Decimal(lot - sample) / Decimal(lot)




@C("lot_size:i sample_size:i accept_no:i")
def aoql(values: Values) -> dict[str, object]:
    """Worst average outgoing quality over a defect-rate scan."""
    lot, sample, accept = _plan(values)
    worst_rate = Decimal(0)
    worst_aoq = Decimal(0)
    for step in range(1, 401):
        rate_pct = Decimal(step) / Decimal(20)  # 0.05% to 20% in 0.05 steps
        outgoing = _aoq_pct(lot, sample, accept, rate_pct)
        if outgoing > worst_aoq:
            worst_aoq = outgoing
            worst_rate = rate_pct
    return {
        "aoql_pct": v.quantize(worst_aoq, "0.0001"),
        "at_defect_rate_pct": v.quantize(worst_rate),
        "scan_step_pct": "0.05",
    }


_SWITCHING_ROWS_1 = model_rows("quality",
    "producer-consumer-risk|sample_size:i accept_no:i aql_pct ltpd_pct|"
    "sample:positive_int:sample_size,accept:integer:accept_no,aql_pct:decimal:aql_pct,"
    "ltpd_pct:decimal:ltpd_pct|"
    "aql_checked=v.decimal_range(aql_pct, 'aql_pct', '0', '100', allow_zero=True);"
    "ltpd_checked=v.decimal_range(ltpd_pct, 'ltpd_pct', '0', '100', allow_zero=True);"
    "!2:ltpd_not_above_aql:ltpd_pct must exceed aql_pct::ltpd_checked <= aql_checked;"
    "pa_aql=poisson_acceptance(sample, accept, aql_checked / 100);"
    "pa_ltpd=poisson_acceptance(sample, accept, ltpd_checked / 100)|-|"
    "acceptance_at_aql=v.quantize(pa_aql, '0.0001');"
    "producer_risk_pct=v.quantize((1 - pa_aql) * 100);"
    "acceptance_at_ltpd=v.quantize(pa_ltpd, '0.0001');"
    "consumer_risk_pct=v.quantize(pa_ltpd * 100)|"
    "Producer risk at the AQL and consumer risk at the LTPD.",
    "rectifying-cost|lot_size:i sample_size:i accept_no:i defect_rate_pct inspect_cents:i "
    "escape_cents:i|lot:positive_int:lot_size,sample:positive_int:sample_size,"
    "accept:integer:accept_no,defect_rate_pct:decimal:defect_rate_pct,"
    "inspect_cents:integer:inspect_cents,escape_cents:integer:escape_cents|"
    "!2:sample_exceeds_lot:sample_size cannot exceed lot_size::sample > lot;"
    "!2:accept_exceeds_sample:accept_no cannot exceed sample_size::accept > sample;"
    "rate_pct=v.decimal_range(defect_rate_pct, 'defect_rate_pct', '0', '100', "
    "allow_zero=True);pa=poisson_acceptance(sample, accept, rate_pct / 100);"
    "ati=Decimal(sample) + (1 - pa) * Decimal(lot - sample);"
    "escaped=pa * rate_pct * Decimal(lot - sample) / Decimal(lot) * Decimal(lot) / 100;"
    "inspection_cost=ati * inspect_cents;escape_cost=escaped * escape_cents|-|"
    "average_total_inspection=v.quantize(ati, '0.01');"
    "expected_escaped_defectives=v.quantize(escaped, '0.01');"
    "inspection_cost_cents=v.quantize(inspection_cost, '1');"
    "escape_cost_cents=v.quantize(escape_cost, '1');"
    "total_cost_cents=v.quantize(inspection_cost + escape_cost, '1')|"
    "Expected inspection plus escaped-defective cost of rectifying.",
    "aoq|lot_size:i sample_size:i accept_no:i defect_rate_pct|"
    "lot:positive_int:lot_size,sample:positive_int:sample_size,accept:integer:accept_no,"
    "defect_rate_pct:decimal:defect_rate_pct|"
    "!2:sample_exceeds_lot:sample_size cannot exceed lot_size::sample > lot;"
    "!2:accept_exceeds_sample:accept_no cannot exceed sample_size::accept > sample;"
    "rate_pct=v.decimal_range(defect_rate_pct, 'defect_rate_pct', '0', '100', "
    "allow_zero=True);pa=poisson_acceptance(sample, accept, rate_pct / 100);"
    "ati=Decimal(sample) + (1 - pa) * Decimal(lot - sample)|-|"
    "acceptance_probability=v.quantize(pa, '0.0001');"
    "aoq_pct=v.quantize(pa * rate_pct * Decimal(lot - sample) / Decimal(lot), '0.0001');"
    "average_total_inspection=v.quantize(ati, '0.01');"
    "screening_share_pct=v.quantize((1 - pa) * 100)|"
    "Average outgoing quality and total inspection under rectifying.",
    "double-sampling-asn|sample1:i accept1:i reject1:i sample2:i defect_rate_pct|"
    "first:positive_int:sample1,accept1:integer:accept1,reject1:positive_int:reject1,"
    "second:positive_int:sample2,defect_rate_pct:decimal:defect_rate_pct|"
    "!2:bad_double_plan:reject1 must exceed accept1 to leave a continue zone::reject1 <= "
    "accept1;double_sampling_rate=v.decimal_range(defect_rate_pct, 'defect_rate_pct', '0', "
    "'100', allow_zero=True) / 100;accept_first=poisson_acceptance(first, accept1, "
    "double_sampling_rate);reject_first=1 - poisson_acceptance(first, reject1 - 1, "
    "double_sampling_rate);continue_prob=max(Decimal(1) - accept_first - reject_first, "
    "Decimal(0));asn=Decimal(first) + continue_prob * Decimal(second)|-|"
    "accept_on_first_probability=v.quantize(accept_first, '0.0001');"
    "reject_on_first_probability=v.quantize(reject_first, '0.0001');"
    "continue_probability=v.quantize(continue_prob, '0.0001');"
    "average_sample_number=v.quantize(asn, '0.01')|Average sample number of a double-sampling "
    "plan at a defect rate.",
)


@C("aql_pct ltpd_pct alpha_bp:bp=500 beta_bp:bp=1000")
def sprt_boundaries(values: Values) -> dict[str, object]:
    """Wald sequential accept/reject lines: defectives versus inspected."""
    p1 = v.decimal_range(values.decimal("aql_pct"), "aql_pct", "0.01", "50") / 100
    p2 = v.decimal_range(values.decimal("ltpd_pct"), "ltpd_pct", "0.01", "50") / 100
    if p2 <= p1:
        fail("ltpd_not_above_aql", "ltpd_pct must exceed aql_pct")
    alpha = values.bp_frac("alpha_bp")
    beta = values.bp_frac("beta_bp")
    if alpha == 0 or beta == 0:
        fail("zero_risk", "alpha_bp and beta_bp must be above zero")
    # Wald boundaries are log ratios; Decimal ln keeps them exact
    # at context precision instead of binary float.
    denom = (p2 * (1 - p1) / (p1 * (1 - p2))).ln()
    slope = ((1 - p1) / (1 - p2)).ln() / denom
    accept_intercept = -((1 - beta) / alpha).ln() / denom
    reject_intercept = ((1 - alpha) / beta).ln() / denom
    return {
        "slope_defectives_per_piece": v.quantize(slope, "0.0001"),
        "accept_intercept": v.quantize(accept_intercept, "0.0001"),
        "reject_intercept": v.quantize(reject_intercept, "0.0001"),
        "accept_line": "defectives <= accept_intercept + slope * inspected",
        "reject_line": "defectives >= reject_intercept + slope * inspected",
    }






SWITCHING_CALCS = calcs_from(__name__) + _SWITCHING_ROWS_1
