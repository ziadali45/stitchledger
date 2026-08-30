"""Compliance forecast mode of certificate expiry: exact audit dates."""

from __future__ import annotations

from tests.conftest import Cli, certificate

AS_OF = "2026-03-20"
AUDIT = "2026-06-30"


def _operator(factory: Cli, code: str, skill: str, issued: str, expiry: str) -> None:
    factory.operator_certification(
        code,
        operator_code=code,
        skill=skill,
        level="advanced",
        issued_date=issued,
        expiry_date=expiry,
    )


def _forecast(factory: Cli, **fields: object) -> dict:
    stated: dict[str, object] = {
        "as_of": AS_OF,
        "mode": "forecast",
        "audit_date": AUDIT,
        "horizon_days": 179,
        "bucket_days": 30,
        "renewal_lead_days": 45,
        "required_kinds": "social_audit,quality_system,fire_safety",
        "required_skills": "sewing,overlock",
    }
    stated.update(fields)
    return factory.negative("certificate expiry", **stated)


def test_forecast_not_ready_exact_dates(factory: Cli) -> None:
    # Social cover ends on the audit day; its successor starts after a
    # 14-day gap. Quality runs past the horizon, organic has lapsed,
    # chemical is status-expired despite a future date, recycled
    # is revoked. Sewing lapses before
    # the audit, overlock ends on the horizon end, quality-operator
    # cover ends on as_of itself.
    certificate(factory, "SA-1", "social_audit", "2026-06-30", issued="2025-07-01")
    certificate(factory, "SA-2", "social_audit", "2027-07-14", issued="2026-07-15")
    certificate(factory, "QS-1", "quality_system", "2026-12-31", issued="2026-01-01")
    certificate(factory, "ORG-1", "organic", "2026-03-01", issued="2025-03-02")
    certificate(factory, "CHEM-1", "chemical", "2027-01-01", issued="2026-01-01")
    factory.ok("certificate transition", key="CHEM-1", to="expired")
    certificate(factory, "REC-1", "recycled", "2026-04-01", issued="2025-04-01")
    factory.ok("certificate transition", key="REC-1", to="revoked")
    _operator(factory, "OP-Q", "quality", "2025-03-21", "2026-03-20")
    _operator(factory, "OP-SEW", "sewing", "2025-05-20", "2026-05-19")
    _operator(factory, "OP-OVR", "overlock", "2025-09-16", "2026-09-15")
    factory.audit_finding(
        category="safety",
        severity="critical",
        description="Blocked fire exit",
        due_date="2026-06-15",
    )
    factory.capa_action("CAPA-1", action="Clear corridor", owner="Rahim", due_date="2026-06-01")
    factory.capa_action("CAPA-2", action="Exit drill", owner="Rahim", due_date="2026-07-10")

    payload = _forecast(factory)
    # Hand oracle: as_of + 179 days = 2026-09-15, six 30-day buckets
    # Mar20-Apr18 .. Aug17-Sep15; audit is 102 days out.
    assert payload["verdict"] == "compliance_not_ready"
    assert payload["mode"] == "forecast"
    assert payload["audit_date"] == AUDIT
    assert payload["audit_date_source"] == "stated"
    assert payload["days_to_audit"] == 102
    assert payload["horizon_end"] == "2026-09-15"
    assert payload["buckets"] == 6
    assert payload["blockers"] == [
        "uncovered_at_audit:kind:fire_safety",
        "uncovered_at_audit:skill:sewing",
        "critical_finding_due_by_audit:1",
        "capa_overdue_at_audit:1",
    ]
    assert payload["watch_reasons"] == [
        "renewal_start_by_audit:kind:social_audit",
        "coverage_ends_within_warn:kind:social_audit",
        "coverage_ends_within_warn:skill:overlock",
    ]
    kinds = {row["requirement"]: row for row in payload["kind_rows"]}
    social = kinds["social_audit"]
    assert social["evidence"] == 2
    assert social["valid_at_as_of"] == 1 and social["valid_at_audit"] == 1
    assert social["covered_at_audit"] is True
    assert social["coverage_until"] == "2026-06-30"
    assert social["gap_start"] == "2026-07-01"
    assert social["coverage_resumes"] == "2026-07-15"
    assert social["renewal_start_by"] == "2026-05-16"  # Jun30 - 45 days
    assert social["renewal_state"] == "start_by_audit"
    assert social["days_from_audit_to_coverage_end"] == 0
    quality = kinds["quality_system"]
    assert quality["coverage_until"] == "2026-12-31"
    assert quality["gap_start"] == "2027-01-01"
    assert quality["coverage_resumes"] is None
    assert quality["renewal_start_by"] == "2026-11-16"
    assert quality["renewal_state"] == "start_after_audit"
    assert quality["days_from_audit_to_coverage_end"] == 184
    fire = kinds["fire_safety"]
    assert fire["evidence"] == 0 and fire["covered_at_audit"] is False
    assert fire["coverage_until"] is None and fire["gap_start"] is None
    assert fire["renewal_start_by"] is None and fire["renewal_state"] == "no_evidence"
    skills = {row["requirement"]: row for row in payload["skill_rows"]}
    sewing = skills["sewing"]
    assert sewing["valid_at_as_of"] == 1 and sewing["valid_at_audit"] == 0
    assert sewing["covered_at_audit"] is False
    assert sewing["coverage_until_from_as_of"] == "2026-05-19"
    assert sewing["gap_start"] == "2026-05-20"
    assert sewing["renewal_start_by"] == "2026-04-04"  # May19 - 45 days
    overlock = skills["overlock"]
    assert overlock["coverage_until"] == "2026-09-15"
    assert overlock["renewal_start_by"] == "2026-08-01"
    assert overlock["days_from_audit_to_coverage_end"] == 77
    # Evidence partitions sum to the non-revoked totals.
    assert payload["certificates"] == 5
    assert payload["certificates_revoked_excluded"] == 1
    assert payload["certificate_counts"] == {
        "already_expired": 2,
        "expiring_in_horizon": 1,
        "beyond_horizon": 2,
        "invalid_windows": 0,
    }
    assert payload["operator_certifications"] == 3
    assert payload["operator_certification_counts"] == {
        "already_expired": 0,
        "expiring_in_horizon": 3,
        "beyond_horizon": 0,
        "invalid_windows": 0,
    }
    assert payload["certificates_valid_at_audit"] == 2
    assert payload["operator_certifications_valid_at_audit"] == 1
    assert payload["next_certificate_expiry"] == "2026-06-30"
    assert payload["next_operator_certification_expiry"] == "2026-03-20"
    assert payload["readiness_until"] is None  # fire_safety uncovered today
    assert payload["earliest_lapse_date"] == "2026-05-20"
    assert payload["binding_requirement"] == "skill:sewing"
    assert payload["next_renewal_start_by"] == "2026-04-04"
    assert payload["next_renewal_requirement"] == "skill:sewing"
    assert payload["open_findings"] == 1 and payload["critical_open"] == 1
    assert payload["critical_due_by_audit"] == 1
    assert payload["findings_overdue_at_audit"] == 1
    assert payload["earliest_finding_due"] == "2026-06-15"
    assert payload["capa_open"] == 2 and payload["capa_due_by_audit"] == 1
    assert payload["capa_overdue_at_audit"] == 1
    assert payload["earliest_capa_due"] == "2026-06-01"
    rows = payload["rows"]
    assert [(row["start_date"], row["end_date"]) for row in rows] == [
        ("2026-03-20", "2026-04-18"),
        ("2026-04-19", "2026-05-18"),
        ("2026-05-19", "2026-06-17"),
        ("2026-06-18", "2026-07-17"),
        ("2026-07-18", "2026-08-16"),
        ("2026-08-17", "2026-09-15"),
    ]
    assert [row["certificates_expiring"] for row in rows] == [0, 0, 0, 1, 0, 0]
    assert [row["operator_certifications_expiring"] for row in rows] == [1, 0, 1, 0, 0, 1]
    assert [row["cumulative_operator_certifications_expiring"] for row in rows] == [
        1,
        1,
        2,
        2,
        2,
        3,
    ]
    assert [row["findings_due"] for row in rows] == [0, 0, 1, 0, 0, 0]
    assert [row["capa_due"] for row in rows] == [0, 0, 1, 1, 0, 0]
    # Bucket-end kind cover stays 2 (social successor lands inside
    # bucket 3); the exact Jul1-14 gap is in the kind row above.
    assert [row["required_kinds_covered_at_end"] for row in rows] == [2, 2, 2, 2, 2, 2]
    assert [row["required_skills_covered_at_end"] for row in rows] == [2, 2, 1, 1, 1, 1]
    assert [row["covered_at_end"] for row in rows] == [False] * 6
    # A forecast writes nothing: it repeats identically.
    assert _forecast(factory) == payload


def test_forecast_ready_touching_renewal_and_watch(factory: Cli) -> None:
    # Successor issued the day after expiry: no gap, coverage merges.
    certificate(factory, "QS-1", "quality_system", "2026-06-30", issued="2025-07-01")
    certificate(factory, "QS-2", "quality_system", "2027-06-30", issued="2026-07-01")
    _operator(factory, "OP-OVR", "overlock", "2026-01-01", "2027-01-01")
    ready = factory.ok(
        "certificate expiry",
        as_of=AS_OF,
        mode="forecast",
        audit_date=AUDIT,
        horizon_days=179,
        required_kinds="quality_system",
        required_skills="overlock",
    )
    assert ready["verdict"] == "compliance_ready"
    assert ready["blockers"] == [] and ready["watch_reasons"] == []
    quality = ready["kind_rows"][0]
    assert quality["evidence"] == 2 and quality["valid_at_audit"] == 1
    assert quality["coverage_until"] == "2027-06-30"
    assert quality["gap_start"] == "2027-07-01"
    assert ready["readiness_until"] == "2027-01-01"  # overlock binds
    assert ready["earliest_lapse_date"] == "2027-01-02"
    assert ready["binding_requirement"] == "skill:overlock"
    # Default audit date is the horizon end; widening warn to 120
    # puts overlock cover (108 days past Sep15) on watch.
    watch = factory.negative(
        "certificate expiry",
        as_of=AS_OF,
        mode="forecast",
        horizon_days=179,
        warn_days=120,
        required_kinds="quality_system",
        required_skills="overlock",
    )
    assert watch["verdict"] == "compliance_watch"
    assert watch["audit_date"] == "2026-09-15"
    assert watch["audit_date_source"] == "horizon_end"
    assert watch["watch_reasons"] == ["coverage_ends_within_warn:skill:overlock"]
    assert watch["skill_rows"][0]["days_from_audit_to_coverage_end"] == 108


def test_forecast_no_evidence_and_present_defaults(factory: Cli) -> None:
    empty = factory.negative("certificate expiry", as_of=AS_OF, mode="forecast")
    assert empty["verdict"] == "compliance_no_evidence"
    assert empty["required_kinds"] == [] and empty["required_skills"] == []
    assert empty["required_kinds_source"] == "present_on_file"
    assert empty["audit_date"] == "2026-09-16"  # as_of + 180
    assert empty["buckets"] == 7
    assert empty["rows"][-1]["start_date"] == empty["rows"][-1]["end_date"] == "2026-09-16"
    assert empty["rows"][-1]["days"] == 1
    certificate(factory, "ORG-1", "organic", "2026-03-01", issued="2025-03-02")
    _operator(factory, "OP-SEW", "sewing", "2026-01-01", "2027-01-01")
    payload = factory.negative("certificate expiry", as_of=AS_OF, mode="forecast")
    assert payload["verdict"] == "compliance_not_ready"
    assert payload["required_kinds"] == ["organic"]
    assert payload["required_skills"] == ["sewing"]
    assert payload["blockers"] == ["uncovered_at_audit:kind:organic"]
    assert payload["kind_rows"][0]["gap_start"] == "2026-03-02"


def test_default_mode_unchanged_and_refusals(factory: Cli) -> None:
    certificate(factory, "SA-1", "social_audit", "2026-04-15", issued="2025-04-16")
    soon = factory.negative("certificate expiry", as_of=AS_OF, warn_days=90)
    assert soon["verdict"] == "expiring_soon" and "mode" not in soon
    narrow = factory.ok("certificate expiry", as_of=AS_OF, warn_days=10)
    assert narrow["verdict"] == "all_valid"
    base = {"as_of": AS_OF, "mode": "forecast", "audit_date": AUDIT}
    for fields, code, expect in (
        ({"mode": "guess"}, "bad_requirement", 1),
        ({"audit_date": "2026-03-19"}, "bad_requirement", 1),
        ({"audit_date": "2026-09-17", "horizon_days": 180}, "bad_requirement", 1),
        ({"audit_date": "30-06-2026"}, "bad_date", 2),
        ({"horizon_days": 0}, "out_of_range", 2),
        ({"horizon_days": 731}, "out_of_range", 2),
        ({"bucket_days": 0}, "out_of_range", 2),
        ({"renewal_lead_days": 366}, "out_of_range", 2),
        ({"renewal_lead_days": -1}, "out_of_range", 2),
        ({"warn_days": 0}, "out_of_range", 2),
        ({"required_kinds": "social_audit,unknown"}, "bad_requirement", 1),
        ({"required_kinds": "organic,organic"}, "bad_requirement", 1),
        ({"required_kinds": "organic,"}, "bad_requirement", 1),
        ({"required_skills": "welding"}, "bad_requirement", 1),
    ):
        factory.refused("certificate expiry", expect=expect, error=code, **{**base, **fields})
    # Forecast parameters in the default mode refuse, not ignore.
    factory.refused(
        "certificate expiry", expect=1, error="bad_requirement", as_of=AS_OF, audit_date=AUDIT
    )
    factory.refused(
        "certificate expiry",
        expect=1,
        error="bad_requirement",
        as_of=AS_OF,
        required_kinds="organic",
    )
