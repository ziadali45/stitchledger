"""Compliance arithmetic: closure velocity, repeat risk, audit sampling.

Corrective-action backlog priced as a queue (how fast must actions
close to clear by a date), recurrence judged as a rate rather than a
count, and the sample size an auditor needs to detect a stated
nonconformity rate with stated confidence.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, model_rows, pct
from stitchledger.engine import quality as C
from stitchledger.errors import fail

_CAPA_MODELS_1 = model_rows("quality",
    "capa-closure-rate|open_actions:i closures_per_week weeks_available:i|"
    "open_actions:positive_int:open_actions,velocity:decimal:closures_per_week,"
    "weeks_available:positive_int:weeks_available|"
    "!2:out_of_range:closures_per_week must be positive::velocity <= 0;"
    "weeks_needed=Decimal(open_actions) / velocity;"
    "required=Decimal(open_actions) / weeks_available|"
    "clears_in_time backlog_grows weeks_needed <= weeks_available|"
    "weeks_to_clear=v.quantize(weeks_needed);whole_weeks=ceil(weeks_needed);"
    "required_closures_per_week=v.quantize(required);"
    "velocity_gap_per_week=v.quantize(required - velocity)|"
    "Weeks to clear the CAPA backlog at a stated closure velocity.",
)


@C("findings:i audits:i critical_findings:i=0 repeat_pairs:i=0")
def repeat_finding_risk(values: Values) -> CalcResult:
    """Findings per audit and recurrence share as a compliance risk rate."""
    findings = values.integer("findings")
    audits = values.positive_int("audits")
    critical = values.integer("critical_findings")
    repeats = values.integer("repeat_pairs")
    if critical > findings:
        fail("bad_counts", "critical_findings cannot exceed findings")
    per_audit = Decimal(findings) / audits
    # Declared risk points: density dominates, criticals and repeats
    # compound. Capped at 100 so the scale stays readable.
    risk = per_audit * 10 + Decimal(critical) * 8 + Decimal(repeats) * 12
    risk = min(risk, Decimal(100))
    if risk >= 60:
        band = "high"
    elif risk >= 30:
        band = "watch"
    else:
        band = "low"
    return "systemic" if band == "high" else "managed" if band == "watch" else "healthy", {
        "findings_per_audit": v.quantize(per_audit),
        "critical_share_pct": pct(Decimal(critical), Decimal(findings)) if findings else "0.00",
        "risk_score": v.quantize(risk),
        "band": band,
    }


_CAPA_MODELS_2 = model_rows("quality",
    "audit-detection-sample|population:i defect_rate_bp:bp confidence_bp:bp=9500|"
    "population:positive_int:population,rate_bp:integer:defect_rate_bp,"
    "confidence_bp:integer:confidence_bp|"
    "!2:out_of_range:defect_rate_bp must be positive::rate_bp <= 0;"
    "!2:out_of_range:confidence_bp must be between 1 and 9999::not 0 < confidence_bp < 10000;"
    "audit_detection_rate=rate_bp / 10000;confidence=confidence_bp / 10000;"
    "needed=math.ceil(math.log(1 - confidence) / math.log(1 - audit_detection_rate));"
    "sample=min(needed, population);detection=1 - (1 - audit_detection_rate) ** sample|"
    "census_required sample_suffices needed > population|sample_size=sample;"
    "uncapped_sample=needed;sample_share_pct=pct(Decimal(sample), Decimal(population));"
    "detection_probability_pct=v.quantize(Decimal(str(detection)) * 100)|"
    "Sample size to detect at least one nonconformity at a stated rate.",
)


@C("open_critical:i open_major:i open_minor:i overdue_actions:i=0 verified_actions:i=0")
def audit_score_projection(values: Values) -> CalcResult:
    """Projected audit score from open findings by severity.

    Mirrors the buyer audit profile deductions so a team can price a
    closure plan before the auditor arrives: critical 12, major 5,
    minor 1, overdue action 4, verified action earns back 2, the
    score floored at zero and capped at 100.
    """
    critical = values.integer("open_critical")
    major = values.integer("open_major")
    minor = values.integer("open_minor")
    overdue = values.integer("overdue_actions")
    verified = values.integer("verified_actions")
    deduction = critical * 12 + major * 5 + minor + overdue * 4
    audit_score_value = max(min(100 - deduction + verified * 2, 100), 0)
    if audit_score_value >= 85:
        band = "pass"
    elif audit_score_value >= 70:
        band = "conditional"
    else:
        band = "fail"
    return band, {
        "deduction_points": deduction,
        "verified_credit": verified * 2,
        "projected_score": audit_score_value,
        "band": band,
        "points_to_pass": max(85 - audit_score_value, 0),
    }


_CAPA_MODELS_3 = model_rows("quality",
    "corrective-action-payback|action_cost_cents:i recurrence_bp:bp incident_cost_cents:i "
    "horizon_years:i=3|action_cost:positive_int:action_cost_cents,"
    "recurrence_bp:integer:recurrence_bp,incident_cost:positive_int:incident_cost_cents,"
    "years:positive_int:horizon_years|annual_expected=Decimal(incident_cost) * recurrence_bp / "
    "10000;horizon_expected=annual_expected * years;payback_years=Decimal(action_cost) / "
    "annual_expected if annual_expected else Decimal(0)|pays_back insurance_only "
    "horizon_expected > action_cost|annual_expected_loss_cents=v.quantize(annual_expected, "
    "'1');horizon_expected_loss_cents=v.quantize(horizon_expected, '1');"
    "net_benefit_cents=v.quantize(horizon_expected - action_cost, '1');"
    "payback_years=v.quantize(payback_years) if annual_expected else 'never'|Corrective action "
    "cost against expected recurrence loss avoided..",
    "finding-ageing-index|findings:i workers:i=1000 hours_per_finding|"
    "findings:positive_int:findings,workers:positive_int:workers,"
    "hours_each:decimal:hours_per_finding|!2:out_of_range:hours_per_finding must be "
    "positive:hours_each <= 0;total_hours=Decimal(findings) * hours_each;"
    "per_thousand=total_hours * 1000 / workers|heavy_load absorbable per_thousand > 40|"
    "total_remediation_hours=v.quantize(total_hours);"
    "hours_per_thousand_workers=v.quantize(per_thousand);"
    "findings_per_thousand_workers=v.quantize(Decimal(findings) * 1000 / workers)|Remediation "
    "effort load per thousand workers from open findings.."
)

CAPA_CALCS = (
    calcs_from(__name__) +
    _CAPA_MODELS_1 +
    _CAPA_MODELS_2 +
    _CAPA_MODELS_3
)
