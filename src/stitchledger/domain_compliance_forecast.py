"""Compliance expiry forecast and audit readiness at an exact date.

Certificate expiry lists what lapses and when. Forecast mode answers
the audit question over the same ledger: on a stated ``audit_date``,
is every required certificate kind and operator skill actually
covered, when does coverage break if nothing renews, and by what
exact date must each renewal start?

Coverage is interval arithmetic, not a latest-expiry glance. A
certificate (or operator certification) covers its kind (or skill)
from ``issued_date`` through ``expiry_date`` inclusive -- valid on
the expiry date, lapsed the next day, matching the expiry board's
``days_to_expiry`` sign. Intervals for one requirement merge when
they overlap or touch (a renewal issued the day after the old
certificate expires leaves no gap), so a successor issued after a
gap does not paper over it: ``coverage_until`` ends the merged
interval containing the audit date, ``gap_start`` is the first
uncovered day after it, ``coverage_resumes`` the next interval's
first day when one is on file. A row whose status already says
expired covers nothing whatever its dates claim; a row expiring
before it was issued is an invalid window, counted, never covering.
Revoked rows are excluded and counted.

Required kinds and skills are stated (``required_kinds``,
``required_skills``) because only the buyer knows what the audit
demands; unstated, they default to the kinds and skills present on
file, and the payload says which. A stated requirement with nothing
on file is missing, not dropped. ``renewal_start_by`` is
``coverage_until - renewal_lead_days`` (for a lapsed requirement,
the missed start-by date off its last covered day), so the renewal
queue is a date, not a warning colour.

Bucket rows walk the horizon in ``bucket_days`` slices from
``as_of``: expiries per slice, cumulative expiries, findings and
CAPA actions falling due, and required kinds/skills still covered
on the slice's last day. Bucket-end coverage can hide a gap that
opens and closes inside a slice; per-requirement gap dates are the
exact answer.

Tiers: an uncovered requirement, a critical finding due on or
before the audit, or a CAPA action overdue at the audit is
``compliance_not_ready``. Covered but with a renewal starting by
the audit, coverage ending within ``warn_days`` after it, or
findings/CAPA falling due by it is ``compliance_watch``. Nothing
on file and nothing required is ``compliance_no_evidence`` -- an
empty ledger is not an audit pass. Nothing is written.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from stitchledger import validate as v
from stitchledger.domain_analysis_common import (
    count_where,
    date_text,
    grouped,
    mode_result,
    refuse_bad_requirement,
    spec_entries,
    verdict_of,
)
from stitchledger.domain_assurance import certificate_expiry
from stitchledger.render import Payload, board_payload
from stitchledger.store import Session

KINDS = ("social_audit", "quality_system", "organic", "recycled", "chemical", "fire_safety")
SKILLS = ("sewing", "overlock", "flatlock", "quality", "cutting", "pressing")
_FORECAST_DEFAULTS: dict[str, object] = {
    "audit_date": "",
    "horizon_days": 180,
    "bucket_days": 30,
    "renewal_lead_days": 45,
    "required_kinds": "",
    "required_skills": "",
}


@dataclass(frozen=True)
class _Evidence:
    code: str
    group: str
    issued: date
    expiry: date
    live: bool  # status does not already say expired

    @property
    def valid_window(self) -> bool:
        return self.expiry >= self.issued

    def covers(self, day: date) -> bool:
        return self.live and self.issued <= day <= self.expiry


_CERT_SQL = (
    "SELECT code, kind AS grp, issued_date, expiry_date, status FROM certificates"
    " ORDER BY expiry_date, code"
)
_OPERATOR_SQL = (
    "SELECT code, skill AS grp, issued_date, expiry_date, status"
    " FROM operator_certifications ORDER BY expiry_date, code"
)


def _evidence(session: Session, sql: str) -> tuple[list[_Evidence], int]:
    """Non-revoked evidence rows for one declared query, plus revoked count."""
    rows = session.fetchall(sql)
    evidence = [
        _Evidence(
            code=str(row["code"]),
            group=str(row["grp"]),
            issued=v.parse_date(row["issued_date"], "issued_date"),
            expiry=v.parse_date(row["expiry_date"], "expiry_date"),
            live=row["status"] != "expired",
        )
        for row in rows
        if row["status"] != "revoked"
    ]
    return evidence, count_where(rows, lambda row: row["status"] == "revoked")


def _required(spec: str, allowed: tuple[str, ...], field: str) -> list[str] | None:
    """Stated requirement list, or None when the caller stated none."""
    if not spec.strip():
        return None
    names = [part.strip() for part in spec_entries(spec)]
    if any(not name or name not in allowed for name in names) or len(set(names)) != len(names):
        refuse_bad_requirement(
            f"{field} must name each of {', '.join(allowed)} at most once", **{field: spec}
        )
    return names


def _intervals(evidence: list[_Evidence]) -> list[tuple[date, date]]:
    """Merged coverage intervals; touching intervals leave no gap."""
    spans = sorted(
        (item.issued, item.expiry) for item in evidence if item.live and item.valid_window
    )
    merged: list[tuple[date, date]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _requirement(
    name: str, evidence: list[_Evidence], *, as_of: date, audit: date, lead_days: int
) -> Payload:
    """Coverage of one required kind/skill at the audit date, exactly."""
    intervals = _intervals(evidence)
    containing = next((span for span in intervals if span[0] <= audit <= span[1]), None)
    before = [span for span in intervals if span[1] < audit]
    after = [span for span in intervals if span[0] > audit]
    today = next((span for span in intervals if span[0] <= as_of <= span[1]), None)
    if containing is not None:
        coverage_until: date | None = containing[1]
        gap_start: date | None = containing[1] + timedelta(days=1)
        renewal_basis: date | None = containing[1]
    elif intervals:
        coverage_until = None
        gap_start = before[-1][1] + timedelta(days=1) if before else intervals[0][0]
        renewal_basis = before[-1][1] if before else None
    else:
        coverage_until = gap_start = renewal_basis = None
    renewal_start_by = renewal_basis - timedelta(days=lead_days) if renewal_basis else None
    renewal_state = verdict_of(
        (renewal_start_by is None, "no_evidence"),
        (renewal_start_by is not None and renewal_start_by < as_of, "start_overdue"),
        (renewal_start_by is not None and renewal_start_by <= audit, "start_by_audit"),
        default="start_after_audit",
    )
    return {
        "requirement": name,
        "evidence": len(evidence),
        "valid_at_as_of": count_where(evidence, lambda item: item.covers(as_of)),
        "valid_at_audit": count_where(evidence, lambda item: item.covers(audit)),
        "covered_at_audit": containing is not None,
        "coverage_until": date_text(coverage_until),
        "coverage_until_from_as_of": date_text(today[1] if today else None),
        "gap_start": date_text(gap_start),
        "coverage_resumes": date_text(after[0][0] if after else None),
        "renewal_start_by": date_text(renewal_start_by),
        "renewal_state": renewal_state,
        "days_from_audit_to_coverage_end": (coverage_until - audit).days
        if coverage_until
        else None,
    }


def _partition(evidence: list[_Evidence], *, as_of: date, horizon_end: date) -> dict[str, int]:
    """Split evidence into already-expired, in-horizon, beyond, invalid."""
    # Categories in precedence order: an invalid window is never
    # also expired, and a dead or past certificate never expiring.
    categories = (
        (
            "already_expired",
            lambda item: item.valid_window and (not item.live or item.expiry < as_of),
        ),
        (
            "expiring_in_horizon",
            lambda item: item.valid_window and item.live and as_of <= item.expiry <= horizon_end,
        ),
        (
            "beyond_horizon",
            lambda item: item.valid_window and item.live and item.expiry > horizon_end,
        ),
        ("invalid_windows", lambda item: not item.valid_window),
    )
    return {name: count_where(evidence, check) for name, check in categories}


def _due_dates(rows: list[dict[str, object]]) -> list[date]:
    return [v.parse_date(row["due_date"], "due_date") for row in rows]


def _due(session: Session, audit: date) -> tuple[list[date], list[date], Payload]:
    """Open finding/CAPA due dates and their counts against the audit."""
    findings = session.fetchall(
        "SELECT severity, due_date FROM audit_findings"
        " WHERE status IN ('open', 'corrective_action') ORDER BY due_date, id"
    )
    capa = session.fetchall(
        "SELECT c.due_date FROM capa_actions c JOIN audit_findings f ON f.id = c.finding_id"
        " WHERE c.status NOT IN ('done', 'verified') AND f.status != 'closed'"
        " ORDER BY c.due_date, c.id"
    )
    finding_due, capa_due = _due_dates(findings), _due_dates(capa)
    summary: Payload = {
        "open_findings": len(findings),
        "critical_open": count_where(findings, lambda row: row["severity"] == "critical"),
        "critical_due_by_audit": count_where(
            zip(findings, finding_due, strict=True),
            lambda pair: pair[0]["severity"] == "critical" and pair[1] <= audit,
        ),
        "findings_due_by_audit": count_where(finding_due, lambda due: due <= audit),
        "findings_overdue_at_audit": count_where(finding_due, lambda due: due < audit),
        "earliest_finding_due": date_text(finding_due[0] if finding_due else None),
        "capa_open": len(capa),
        "capa_due_by_audit": count_where(capa_due, lambda due: due <= audit),
        "capa_overdue_at_audit": count_where(capa_due, lambda due: due < audit),
        "earliest_capa_due": date_text(capa_due[0] if capa_due else None),
    }
    return finding_due, capa_due, summary


def _expiring(evidence: list[_Evidence], start: date, end: date) -> int:
    return count_where(evidence, lambda c: c.live and c.valid_window and start <= c.expiry <= end)


def _due_between(due_dates: list[date], start: date, end: date) -> int:
    return count_where(due_dates, lambda due: start <= due <= end)


def _covered(groups: list[str], evidence: list[_Evidence], day: date) -> int:
    return count_where(
        groups, lambda group: any(c.group == group and c.covers(day) for c in evidence)
    )


def compliance_forecast(
    session: Session,
    *,
    as_of: date,
    warn_days: int = 90,
    audit_date: str = "",
    horizon_days: int = 180,
    bucket_days: int = 30,
    renewal_lead_days: int = 45,
    required_kinds: str = "",
    required_skills: str = "",
) -> Payload:
    """Expiry timeline and audit readiness at an exact audit date."""
    warn, horizon, bucket, lead = v.int_ranges(
        warn_days=(warn_days, 1, 730),
        horizon_days=(horizon_days, 1, 730),
        bucket_days=(bucket_days, 1, 365),
        renewal_lead_days=(renewal_lead_days, 0, 365),
    )
    horizon_end = as_of + timedelta(days=horizon)
    audit = v.parse_date(audit_date, "audit_date") if audit_date.strip() else horizon_end
    if audit < as_of or audit > horizon_end:
        refuse_bad_requirement(
            f"audit_date {audit.isoformat()} must fall in the forecast window"
            f" {as_of.isoformat()}..{horizon_end.isoformat()}; widen horizon_days",
            audit_date=audit.isoformat(),
            horizon_end=horizon_end.isoformat(),
        )
    kinds_stated = _required(required_kinds, KINDS, "required_kinds")
    skills_stated = _required(required_skills, SKILLS, "required_skills")
    certificates, cert_revoked = _evidence(session, _CERT_SQL)
    operator_certs, op_revoked = _evidence(session, _OPERATOR_SQL)
    kinds = kinds_stated if kinds_stated is not None else sorted({c.group for c in certificates})
    skills = (
        skills_stated if skills_stated is not None else sorted({c.group for c in operator_certs})
    )
    certs_by_kind = grouped(certificates, key=lambda c: c.group)
    certs_by_skill = grouped(operator_certs, key=lambda c: c.group)
    kind_rows = [
        _requirement(kind, certs_by_kind.get(kind, []), as_of=as_of, audit=audit, lead_days=lead)
        for kind in kinds
    ]
    skill_rows = [
        _requirement(skill, certs_by_skill.get(skill, []), as_of=as_of, audit=audit, lead_days=lead)
        for skill in skills
    ]
    finding_due, capa_due, due = _due(session, audit)

    bucket_rows: list[Payload] = []
    cumulative_certs = cumulative_ops = 0
    start, index = as_of, 0
    while start <= horizon_end:
        end = min(start + timedelta(days=bucket - 1), horizon_end)
        certs_expiring = _expiring(certificates, start, end)
        ops_expiring = _expiring(operator_certs, start, end)
        cumulative_certs += certs_expiring
        cumulative_ops += ops_expiring
        kinds_covered = _covered(kinds, certificates, end)
        skills_covered = _covered(skills, operator_certs, end)
        bucket_rows.append(
            {
                "bucket": index,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "days": (end - start).days + 1,
                "certificates_expiring": certs_expiring,
                "operator_certifications_expiring": ops_expiring,
                "cumulative_certificates_expiring": cumulative_certs,
                "cumulative_operator_certifications_expiring": cumulative_ops,
                "findings_due": _due_between(finding_due, start, end),
                "capa_due": _due_between(capa_due, start, end),
                "required_kinds_covered_at_end": kinds_covered,
                "required_skills_covered_at_end": skills_covered,
                "covered_at_end": bool(kinds or skills)
                and kinds_covered == len(kinds)
                and skills_covered == len(skills),
            }
        )
        start, index = end + timedelta(days=1), index + 1

    blockers: list[str] = []
    watch: list[str] = []
    labelled = [(f"kind:{row['requirement']}", row) for row in kind_rows] + [
        (f"skill:{row['requirement']}", row) for row in skill_rows
    ]
    for name, row in labelled:
        if not row["covered_at_audit"]:
            blockers.append(f"uncovered_at_audit:{name}")
            continue
        if row["renewal_state"] in ("start_overdue", "start_by_audit"):
            watch.append(f"renewal_{row['renewal_state']}:{name}")
        days_left = row["days_from_audit_to_coverage_end"]
        if isinstance(days_left, int) and days_left <= warn:
            watch.append(f"coverage_ends_within_warn:{name}")
    if due["critical_due_by_audit"]:
        blockers.append(f"critical_finding_due_by_audit:{due['critical_due_by_audit']}")
    elif due["critical_open"]:
        watch.append(f"critical_finding_open_after_audit:{due['critical_open']}")
    if due["capa_overdue_at_audit"]:
        blockers.append(f"capa_overdue_at_audit:{due['capa_overdue_at_audit']}")
    elif due["capa_due_by_audit"]:
        watch.append(f"capa_due_by_audit:{due['capa_due_by_audit']}")
    noncritical_due = int(str(due["findings_due_by_audit"])) - int(
        str(due["critical_due_by_audit"])
    )
    if noncritical_due:
        watch.append(f"finding_due_by_audit:{noncritical_due}")
    verdict = verdict_of(
        (not kinds and not skills, "compliance_no_evidence"),
        (bool(blockers), "compliance_not_ready"),
        (bool(watch), "compliance_watch"),
        default="compliance_ready",
    )

    # First lapse among requirements covered today, and its binder.
    lapse_candidates = [
        (v.parse_date(row["coverage_until_from_as_of"], "coverage_until") + timedelta(days=1), name)
        for name, row in labelled
        if row["coverage_until_from_as_of"] is not None
    ]
    earliest_lapse = min(lapse_candidates) if lapse_candidates else None
    all_covered_today = bool(labelled) and len(lapse_candidates) == len(labelled)
    renewal_queue = sorted(
        (str(row["renewal_start_by"]), name)
        for name, row in labelled
        if row["renewal_start_by"] is not None
    )
    next_cert = min(
        (c.expiry for c in certificates if c.live and c.valid_window and c.expiry >= as_of),
        default=None,
    )
    next_op = min(
        (c.expiry for c in operator_certs if c.live and c.valid_window and c.expiry >= as_of),
        default=None,
    )
    return board_payload(
        as_of,
        bucket_rows,
        verdict,
        mode="forecast",
        audit_date=audit.isoformat(),
        audit_date_source="stated" if audit_date.strip() else "horizon_end",
        days_to_audit=(audit - as_of).days,
        horizon_days=horizon,
        horizon_end=horizon_end.isoformat(),
        bucket_days=bucket,
        buckets=len(bucket_rows),
        renewal_lead_days=lead,
        warn_days=warn,
        required_kinds=kinds,
        required_kinds_source="stated" if kinds_stated is not None else "present_on_file",
        required_skills=skills,
        required_skills_source="stated" if skills_stated is not None else "present_on_file",
        kind_rows=kind_rows,
        skill_rows=skill_rows,
        certificates=len(certificates),
        certificates_revoked_excluded=cert_revoked,
        certificate_counts=_partition(certificates, as_of=as_of, horizon_end=horizon_end),
        operator_certifications=len(operator_certs),
        operator_certifications_revoked_excluded=op_revoked,
        operator_certification_counts=_partition(
            operator_certs, as_of=as_of, horizon_end=horizon_end
        ),
        certificates_valid_at_audit=count_where(certificates, lambda c: c.covers(audit)),
        operator_certifications_valid_at_audit=count_where(
            operator_certs, lambda c: c.covers(audit)
        ),
        next_certificate_expiry=date_text(next_cert),
        next_operator_certification_expiry=date_text(next_op),
        readiness_until=date_text(
            earliest_lapse[0] - timedelta(days=1) if all_covered_today and earliest_lapse else None
        ),
        earliest_lapse_date=date_text(earliest_lapse[0] if earliest_lapse else None),
        binding_requirement=earliest_lapse[1] if earliest_lapse else None,
        next_renewal_start_by=renewal_queue[0][0] if renewal_queue else None,
        next_renewal_requirement=renewal_queue[0][1] if renewal_queue else None,
        **due,
        blockers=blockers,
        watch_reasons=watch,
    )


def certificate_expiry_or_forecast(
    session: Session,
    *,
    as_of: date,
    warn_days: int = 90,
    mode: str = "expiry",
    audit_date: str = "",
    horizon_days: int = 180,
    bucket_days: int = 30,
    renewal_lead_days: int = 45,
    required_kinds: str = "",
    required_skills: str = "",
) -> Payload:
    """Certificate expiry list, or the compliance forecast in forecast mode.

    The default mode is the expiry board unchanged; stating a
    forecast-only parameter there refuses rather than silently
    ignoring it, so a mistyped mode cannot answer the wrong question.
    """
    stated: dict[str, object] = {
        "audit_date": audit_date,
        "horizon_days": horizon_days,
        "bucket_days": bucket_days,
        "renewal_lead_days": renewal_lead_days,
        "required_kinds": required_kinds,
        "required_skills": required_skills,
    }
    return mode_result(
        mode,
        default="expiry",
        other="forecast",
        stated=stated,
        defaults=_FORECAST_DEFAULTS,
        run_default=lambda: certificate_expiry(session, as_of=as_of, warn_days=warn_days),
        run_other=lambda: compliance_forecast(session, as_of=as_of, warn_days=warn_days, **stated),  # type: ignore[arg-type]
    )


__all__ = ["certificate_expiry_or_forecast", "compliance_forecast"]
