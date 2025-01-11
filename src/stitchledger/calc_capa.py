"""Compliance arithmetic: closure velocity, repeat risk, audit sampling.

Corrective-action backlog priced as a queue (how fast must actions
close to clear by a date), recurrence judged as a rate rather than a
count, and the sample size an auditor needs to detect a stated
nonconformity rate with stated confidence.
"""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("quality")


@C("open_actions:i closures_per_week weeks_available:i")
def capa_closure_rate(values: Values) -> dict[str, object]:
    """Weeks to clear the CAPA backlog at a stated closure velocity."""
    open_actions = values.positive_int("open_actions")
    velocity = values.decimal("closures_per_week")
    if velocity <= 0:
        raise unusable("out_of_range", "closures_per_week must be positive")
    weeks_available = values.positive_int("weeks_available")
    weeks_needed = Decimal(open_actions) / velocity
    required = Decimal(open_actions) / weeks_available
    return verdict_payload(
        "clears_in_time" if weeks_needed <= weeks_available else "backlog_grows",
        weeks_to_clear=v.quantize(weeks_needed),
        whole_weeks=ceil(weeks_needed),
        required_closures_per_week=v.quantize(required),
        velocity_gap_per_week=v.quantize(required - velocity),
    )


@C("findings:i audits:i critical_findings:i=0 repeat_pairs:i=0")
def repeat_finding_risk(values: Values) -> dict[str, object]:
    """Findings per audit and recurrence share as a compliance risk rate."""
    findings = values.integer("findings")
    audits = values.positive_int("audits")
    critical = values.integer("critical_findings")
    repeats = values.integer("repeat_pairs")
    if critical > findings:
        raise unusable("bad_counts", "critical_findings cannot exceed findings")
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
    return verdict_payload(
        "systemic" if band == "high" else "managed" if band == "watch" else "healthy",
        findings_per_audit=v.quantize(per_audit),
        critical_share_pct=pct(Decimal(critical), Decimal(findings)) if findings else "0.00",
        risk_score=v.quantize(risk),
        band=band,
    )


@C("population:i defect_rate_bp:bp confidence_bp:bp=9500")
def audit_detection_sample(values: Values) -> dict[str, object]:
    """Sample size to detect at least one nonconformity at a stated rate.

    With true rate p, P(no defect in n) = (1-p)^n; solving for the
    confidence gives n = ln(1-confidence) / ln(1-p), capped at the
    population because sampling everything detects everything.
    """
    population = values.positive_int("population")
    rate_bp = values.integer("defect_rate_bp")
    confidence_bp = values.integer("confidence_bp")
    if rate_bp <= 0:
        raise unusable("out_of_range", "defect_rate_bp must be positive")
    if not 0 < confidence_bp < 10000:
        raise unusable("out_of_range", "confidence_bp must be between 1 and 9999")
    audit_detection_rate = rate_bp / 10000
    confidence = confidence_bp / 10000
    needed = math.ceil(math.log(1 - confidence) / math.log(1 - audit_detection_rate))
    sample = min(needed, population)
    detection = 1 - (1 - audit_detection_rate) ** sample
    return verdict_payload(
        "census_required" if needed > population else "sample_suffices",
        sample_size=sample,
        uncapped_sample=needed,
        sample_share_pct=pct(Decimal(sample), Decimal(population)),
        detection_probability_pct=v.quantize(Decimal(str(detection)) * 100),
    )


@C("open_critical:i open_major:i open_minor:i overdue_actions:i=0 verified_actions:i=0")
def audit_score_projection(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        band,
        deduction_points=deduction,
        verified_credit=verified * 2,
        projected_score=audit_score_value,
        band=band,
        points_to_pass=max(85 - audit_score_value, 0),
    )


@C("action_cost_cents:i recurrence_bp:bp incident_cost_cents:i horizon_years:i=3")
def corrective_action_payback(values: Values) -> dict[str, object]:
    """Corrective action cost against expected recurrence loss avoided."""
    action_cost = values.positive_int("action_cost_cents")
    recurrence_bp = values.integer("recurrence_bp")
    incident_cost = values.positive_int("incident_cost_cents")
    years = values.positive_int("horizon_years")
    annual_expected = Decimal(incident_cost) * recurrence_bp / 10000
    horizon_expected = annual_expected * years
    payback_years = Decimal(action_cost) / annual_expected if annual_expected else Decimal(0)
    return verdict_payload(
        "pays_back" if horizon_expected > action_cost else "insurance_only",
        annual_expected_loss_cents=v.quantize(annual_expected, "1"),
        horizon_expected_loss_cents=v.quantize(horizon_expected, "1"),
        net_benefit_cents=v.quantize(horizon_expected - action_cost, "1"),
        payback_years=v.quantize(payback_years) if annual_expected else "never",
    )


@C("findings:i workers:i=1000 hours_per_finding")
def finding_ageing_index(values: Values) -> dict[str, object]:
    """Remediation effort load per thousand workers from open findings."""
    findings = values.positive_int("findings")
    workers = values.positive_int("workers")
    hours_each = values.decimal("hours_per_finding")
    if hours_each <= 0:
        raise unusable("out_of_range", "hours_per_finding must be positive")
    total_hours = Decimal(findings) * hours_each
    per_thousand = total_hours * 1000 / workers
    return verdict_payload(
        "heavy_load" if per_thousand > 40 else "absorbable",
        total_remediation_hours=v.quantize(total_hours),
        hours_per_thousand_workers=v.quantize(per_thousand),
        findings_per_thousand_workers=v.quantize(Decimal(findings) * 1000 / workers),
    )


CAPA_CALCS: tuple[Calc, ...] = C.calcs
