"""Workplace reports over seeded crew, safety and meter data."""

from __future__ import annotations

from tests.conftest import Cli, complete_wash, produce, rows

from stitchledger.insights_workplace import WORKPLACE_REPORTS


def complete_jobs(factory: Cli) -> None:
    """Complete JOB-1 and JOB-3 with their stated downtime."""
    for code, downtime, completed in (("JOB-1", 90, "2026-03-16"), ("JOB-3", 45, "2026-03-11")):
        factory.ok(
            "maintenance-job complete",
            key=code,
            completed_date=completed,
            downtime_minutes=downtime,
            cost="10.00",
        )


def seed_crew(factory: Cli) -> None:
    factory.line_operator(operator_code="OP-01", name="Mona", skill_grade="A", efficiency_bp=9200)
    factory.line_operator(operator_code="OP-02", name="Sara", skill_grade="B", efficiency_bp=8400)
    absent = factory.line_operator(
        operator_code="OP-03", name="Hana", skill_grade="A", efficiency_bp=8800
    )
    factory.ok("line-operator transition", key=str(absent["id"]), to="absent")
    factory.operator_certification(
        "OC-1", operator_code="OP-01", skill="sewing", level="advanced", expiry_date="2026-06-15"
    )
    factory.operator_certification(
        "OC-2", operator_code="OP-02", skill="overlock", level="basic", expiry_date="2026-04-10"
    )
    factory.operator_certification(
        "OC-3",
        operator_code="OP-01",
        skill="quality",
        level="intermediate",
        expiry_date="2027-01-01",
    )
    factory.operator_certification(
        "OC-4", operator_code="OP-03", skill="pressing", level="basic", expiry_date="2026-02-01"
    )
    produce(factory, 500, defects=10)
    produce(factory, 300, hour=10, defects=5)


def test_workplace_report_names_are_distinct() -> None:
    names = [report.name for report in WORKPLACE_REPORTS]
    assert len(names) == len(set(names))


def test_crew_grade_depth_and_roster_gap(factory: Cli) -> None:
    seed_crew(factory)
    assert rows(factory, "crew-line-grade-depth") == [
        {
            "line": "L-1",
            "operators": 3,
            "grade_a": 2,
            "grade_b": 1,
            "grade_c_plus": 0,
            "absent": 1,
            "mean_efficiency_bp": "8800",
        }
    ]
    assert rows(factory, "crew-line-roster-gap") == [
        {"line": "L-1", "planned_operators": 25, "active_roster": 2, "gap": 23, "fill_pct": "8.00"}
    ]
    assert rows(factory, "crew-production-presence") == [
        {
            "line": "L-1",
            "entries": 2,
            "produced": 800,
            "defects": 15,
            "present_total": 50,
            "pieces_per_present": "16.00",
        }
    ]


def test_crew_certification_wave_mix_and_horizon(factory: Cli) -> None:
    seed_crew(factory)
    assert rows(factory, "crew-cert-expiry-wave") == [
        {"expiry_month": "2026-04", "certifications": 1, "operators": 1},
        {"expiry_month": "2026-06", "certifications": 1, "operators": 1},
        {"expiry_month": "2027-01", "certifications": 1, "operators": 1},
    ]
    mix = rows(factory, "crew-cert-skill-level-mix")
    assert len(mix) == 4
    assert all(row["certifications"] == 1 and row["share_pct"] == "25.00" for row in mix)
    assert rows(factory, "crew-cert-level-horizon") == [
        {"level": "advanced", "active": 1, "expiring_90d": 1, "lapsed": 0},
        {"level": "basic", "active": 2, "expiring_90d": 1, "lapsed": 1},
        {"level": "intermediate", "active": 1, "expiring_90d": 0, "lapsed": 0},
    ]


def seed_safety(factory: Cli) -> None:
    factory.audit_finding(
        "FND-1",
        category="safety",
        severity="critical",
        description="Guard missing",
        due_date="2026-03-01",
    )
    factory.audit_finding(
        "FND-2",
        category="safety",
        severity="major",
        description="Aisle blocked",
        due_date="2026-05-01",
    )
    factory.audit_finding(
        "FND-3",
        category="labour",
        severity="minor",
        description="Roster unsigned",
        due_date="2026-02-01",
    )
    factory.ok("audit-finding transition", key="FND-3", to="corrective_action")
    factory.capa_action(
        "CAPA-1", finding_id="FND-1", action="Refit guard", owner="QA", due_date="2026-03-15"
    )
    factory.capa_action(
        "CAPA-2", finding_id="FND-2", action="Clear aisle", owner="QA", due_date="2026-06-01"
    )
    factory.capa_action("CAPA-3", finding_id="FND-3", action="Sign roster", due_date="2026-03-20")
    factory.certificate(
        "CERT-1",
        kind="fire_safety",
        issuer="Bureau",
        issued_date="2025-05-20",
        expiry_date="2026-05-20",
    )
    factory.certificate(
        "CERT-2",
        kind="social_audit",
        issuer="Bureau",
        issued_date="2025-01-15",
        expiry_date="2026-01-15",
    )
    factory.certificate(
        "CERT-3",
        kind="fire_safety",
        issuer="Bureau",
        issued_date="2026-03-01",
        expiry_date="2027-03-01",
    )
    for code, substance, limit, scope in (
        ("CR-1", "formaldehyde", "75", "fabric"),
        ("CR-2", "azo dyes", "30", "fabric"),
        ("CR-3", "phthalates", "1000", "print"),
    ):
        factory.create(
            "chemical-restriction",
            code,
            substance=substance,
            limit_value=limit,
            unit="mg/kg",
            applies_to=scope,
        )
    factory.machine()
    factory.machine("M-2", name="Overlock 1", kind="overlock")
    factory.maintenance_job(scheduled_date="2026-03-15")
    factory.maintenance_job("JOB-2", scheduled_date="2026-04-20")
    factory.maintenance_job("JOB-3", machine_id="M-2", scheduled_date="2026-03-10")
    complete_jobs(factory)


def test_safe_finding_and_capa_load(factory: Cli) -> None:
    seed_safety(factory)
    assert rows(factory, "safe-finding-category-age") == [
        {"category": "labour", "findings": 1, "open_findings": 1, "overdue": 1, "critical": 0},
        {"category": "safety", "findings": 2, "open_findings": 2, "overdue": 1, "critical": 1},
    ]
    assert rows(factory, "safe-capa-owner-load") == [
        {"owner": "QA", "open_actions": 2, "past_due": 1, "completed": 0},
        {"owner": "unassigned", "open_actions": 1, "past_due": 1, "completed": 0},
    ]
    closure = rows(factory, "safe-finding-severity-closure")
    assert [row["severity"] for row in closure] == ["critical", "major", "minor"]
    assert all(row["closure_pct"] == "0.00" for row in closure)


def test_safe_certificate_chemical_and_machine_load(factory: Cli) -> None:
    seed_safety(factory)
    assert rows(factory, "safe-certificate-kind-horizon") == [
        {"kind": "fire_safety", "certificates": 2, "expiring_90d": 1, "lapsed_still_valid": 0},
        {"kind": "social_audit", "certificates": 1, "expiring_90d": 0, "lapsed_still_valid": 1},
    ]
    assert rows(factory, "safe-chemical-unit-limits") == [
        {"unit": "mg/kg", "restrictions": 3, "substances": 3, "scopes": 2}
    ]
    assert rows(factory, "safe-machine-maintenance-load") == [
        {
            "kind": "overlock",
            "machines": 1,
            "jobs": 1,
            "open_jobs": 0,
            "overdue_jobs": 0,
            "downtime_minutes": 45,
        },
        {
            "kind": "sewing",
            "machines": 1,
            "jobs": 2,
            "open_jobs": 1,
            "overdue_jobs": 0,
            "downtime_minutes": 90,
        },
    ]


def seed_resource(factory: Cli) -> None:
    factory.utility_meter()
    factory.utility_meter(
        "WATER-1", name="Main water", kind="water", unit="m3", rate_cents_per_unit="0.50"
    )
    factory.meter_reading("RD-1", reading_date="2026-02-28", value="10000")
    factory.meter_reading("RD-2", reading_date="2026-03-31", value="10600")
    factory.meter_reading("RD-3", meter_id="WATER-1", reading_date="2026-02-28", value="500")
    factory.meter_reading("RD-4", meter_id="WATER-1", reading_date="2026-03-31", value="560")
    factory.wash_recipe()
    factory.wash_batch(quantity=400, garment_weight_kg="100")
    factory.wash_batch("WB-2", quantity=600, garment_weight_kg="150")
    complete_wash(factory, "WB-1", 300)
    factory.machine()
    factory.machine("M-2", name="Overlock 1", kind="overlock")
    factory.maintenance_job(scheduled_date="2026-03-15")
    factory.maintenance_job("JOB-3", machine_id="M-2", scheduled_date="2026-03-10")
    complete_jobs(factory)


def test_reso_meter_intensity_month_and_gap(factory: Cli) -> None:
    seed_resource(factory)
    assert rows(factory, "reso-meter-kind-intensity") == [
        {
            "kind": "electricity",
            "meters": 1,
            "readings": 2,
            "consumption": "600.00",
            "cost_cents": 7200,
        },
        {"kind": "water", "meters": 1, "readings": 2, "consumption": "60.00", "cost_cents": 3000},
    ]
    assert rows(factory, "reso-meter-month-cost") == [
        {
            "month": "2026-02",
            "kind": "electricity",
            "readings": 1,
            "consumption": "0.00",
            "cost_cents": 0,
        },
        {
            "month": "2026-02",
            "kind": "water",
            "readings": 1,
            "consumption": "0.00",
            "cost_cents": 0,
        },
        {
            "month": "2026-03",
            "kind": "electricity",
            "readings": 1,
            "consumption": "600.00",
            "cost_cents": 7200,
        },
        {
            "month": "2026-03",
            "kind": "water",
            "readings": 1,
            "consumption": "60.00",
            "cost_cents": 3000,
        },
    ]
    gap = rows(factory, "reso-meter-reading-gap")
    assert [(row["meter"], row["days_since_reading"]) for row in gap] == [
        ("ELEC-1", 0),
        ("WATER-1", 0),
    ]


def test_reso_wash_maintenance_and_rate_spread(factory: Cli) -> None:
    seed_resource(factory)
    assert rows(factory, "reso-wash-process-load") == [
        {
            "process": "enzyme",
            "batches": 2,
            "quantity": 1000,
            "garment_kg": "250.0",
            "mean_shrinkage_bp": "150",
        }
    ]
    assert rows(factory, "reso-maintenance-kind-cost") == [
        {"kind": "overlock", "done_jobs": 1, "downtime_minutes": 45, "cost_cents": 1000},
        {"kind": "sewing", "done_jobs": 1, "downtime_minutes": 90, "cost_cents": 1000},
    ]
    assert rows(factory, "reso-utility-rate-spread") == [
        {
            "kind": "electricity",
            "meters": 1,
            "min_rate_cents": 12,
            "max_rate_cents": 12,
            "active_meters": 1,
        },
        {
            "kind": "water",
            "meters": 1,
            "min_rate_cents": 50,
            "max_rate_cents": 50,
            "active_meters": 1,
        },
    ]
