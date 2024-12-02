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
from stitchledger.engine import Calc, Values, ceil, d, grouped, i, pct, positive_int
from stitchledger.errors import unusable

C = grouped("quality")


@C("open_actions:i closures_per_week weeks_available:i")
def capa_closure_rate(values: Values) -> dict[str, object]:
    """Weeks to clear the CAPA backlog at a stated closure velocity."""
    open_actions = positive_int(values, "open_actions")
    velocity = d(values, "closures_per_week")
    if velocity <= 0:
        raise unusable("out_of_range", "closures_per_week must be positive")
    weeks_available = positive_int(values, "weeks_available")
    weeks_needed = Decimal(open_actions) / velocity
    required = Decimal(open_actions) / weeks_available
    return {
        "weeks_to_clear": v.quantize(weeks_needed),
        "whole_weeks": ceil(weeks_needed),
        "required_closures_per_week": v.quantize(required),
        "velocity_gap_per_week": v.quantize(required - velocity),
        "verdict": "clears_in_time" if weeks_needed <= weeks_available else "backlog_grows",
    }


@C("findings:i audits:i critical_findings:i=0 repeat_pairs:i=0")
def repeat_finding_risk(values: Values) -> dict[str, object]:
    """Findings per audit and recurrence share as a compliance risk rate."""
    findings = i(values, "findings")
    audits = positive_int(values, "audits")
    critical = i(values, "critical_findings")
    repeats = i(values, "repeat_pairs")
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
    return {
        "findings_per_audit": v.quantize(per_audit),
        "critical_share_pct": pct(Decimal(critical), Decimal(findings)) if findings else "0.00",
        "risk_score": v.quantize(risk),
        "band": band,
        "verdict": "systemic" if band == "high" else "managed" if band == "watch" else "healthy",
    }


@C("population:i defect_rate_bp:bp confidence_bp:bp=9500")
def audit_detection_sample(values: Values) -> dict[str, object]:
    """Sample size to detect at least one nonconformity at a stated rate.

    With true rate p, P(no defect in n) = (1-p)^n; solving for the
    confidence gives n = ln(1-confidence) / ln(1-p), capped at the
    population because sampling everything detects everything.
    """
    population = positive_int(values, "population")
    rate_bp = i(values, "defect_rate_bp")
    confidence_bp = i(values, "confidence_bp")
    if rate_bp <= 0:
        raise unusable("out_of_range", "defect_rate_bp must be positive")
    if not 0 < confidence_bp < 10000:
        raise unusable("out_of_range", "confidence_bp must be between 1 and 9999")
    audit_detection_rate = rate_bp / 10000
    confidence = confidence_bp / 10000
    needed = math.ceil(math.log(1 - confidence) / math.log(1 - audit_detection_rate))
    sample = min(needed, population)
    detection = 1 - (1 - audit_detection_rate) ** sample
    return {
        "sample_size": sample,
        "uncapped_sample": needed,
        "sample_share_pct": pct(Decimal(sample), Decimal(population)),
        "detection_probability_pct": v.quantize(Decimal(str(detection)) * 100),
        "verdict": "census_required" if needed > population else "sample_suffices",
    }


@C("open_critical:i open_major:i open_minor:i overdue_actions:i=0 verified_actions:i=0")
def audit_score_projection(values: Values) -> dict[str, object]:
    """Projected audit score from open findings by severity.

    Mirrors the buyer audit profile deductions so a team can price a
    closure plan before the auditor arrives: critical 12, major 5,
    minor 1, overdue action 4, verified action earns back 2, the
    score floored at zero and capped at 100.
    """
    critical = i(values, "open_critical")
    major = i(values, "open_major")
    minor = i(values, "open_minor")
    overdue = i(values, "overdue_actions")
    verified = i(values, "verified_actions")
    deduction = critical * 12 + major * 5 + minor + overdue * 4
    audit_score_value = max(min(100 - deduction + verified * 2, 100), 0)
    if audit_score_value >= 85:
        band = "pass"
    elif audit_score_value >= 70:
        band = "conditional"
    else:
        band = "fail"
    return {
        "deduction_points": deduction,
        "verified_credit": verified * 2,
        "projected_score": audit_score_value,
        "band": band,
        "points_to_pass": max(85 - audit_score_value, 0),
        "verdict": band,
    }


@C("action_cost_cents:i recurrence_bp:bp incident_cost_cents:i horizon_years:i=3")
def corrective_action_payback(values: Values) -> dict[str, object]:
    """Corrective action cost against expected recurrence loss avoided."""
    action_cost = positive_int(values, "action_cost_cents")
    recurrence_bp = i(values, "recurrence_bp")
    incident_cost = positive_int(values, "incident_cost_cents")
    years = positive_int(values, "horizon_years")
    annual_expected = Decimal(incident_cost) * recurrence_bp / 10000
    horizon_expected = annual_expected * years
    payback_years = Decimal(action_cost) / annual_expected if annual_expected else Decimal(0)
    return {
        "annual_expected_loss_cents": v.quantize(annual_expected, "1"),
        "horizon_expected_loss_cents": v.quantize(horizon_expected, "1"),
        "net_benefit_cents": v.quantize(horizon_expected - action_cost, "1"),
        "payback_years": v.quantize(payback_years) if annual_expected else "never",
        "verdict": "pays_back" if horizon_expected > action_cost else "insurance_only",
    }


@C("findings:i workers:i=1000 hours_per_finding")
def finding_ageing_index(values: Values) -> dict[str, object]:
    """Remediation effort load per thousand workers from open findings."""
    findings = positive_int(values, "findings")
    workers = positive_int(values, "workers")
    hours_each = d(values, "hours_per_finding")
    if hours_each <= 0:
        raise unusable("out_of_range", "hours_per_finding must be positive")
    total_hours = Decimal(findings) * hours_each
    per_thousand = total_hours * 1000 / workers
    return {
        "total_remediation_hours": v.quantize(total_hours),
        "hours_per_thousand_workers": v.quantize(per_thousand),
        "findings_per_thousand_workers": v.quantize(Decimal(findings) * 1000 / workers),
        "verdict": "heavy_load" if per_thousand > 40 else "absorbable",
    }


CAPA_CALCS: tuple[Calc, ...] = C.calcs
