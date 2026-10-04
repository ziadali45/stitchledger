"""Workplace data-quality assertions: seeded pass, legacy rows fail."""

from __future__ import annotations

import pytest

from tests.conftest import Cli, assert_dq_row, produce


def _seed_workplace(factory: Cli) -> None:
    factory.line_operator(operator_code="OP-01", name="Mona", efficiency_bp=9000)
    factory.operator_certification("OC-1", operator_code="OP-01")
    factory.audit_finding(
        "FND-1",
        category="safety",
        severity="critical",
        description="Guard missing",
        due_date="2026-06-15",
    )
    factory.capa_action(
        "CAPA-1", finding_id="FND-1", action="Refit guard", owner="QA", due_date="2026-06-01"
    )
    factory.machine()
    factory.maintenance_job(scheduled_date="2026-06-10")
    factory.utility_meter()
    factory.meter_reading("RD-1", reading_date="2026-02-28", value="100")
    factory.meter_reading("RD-2", reading_date="2026-03-31", value="160")
    factory.wash_recipe()
    factory.wash_batch(quantity=400)
    factory.incentive_scheme()
    produce(factory, 1000, defects=0)
    factory.incentive_payout("PAY-1", operator_code="OP-01", period="2026-03")


FAILING_ROWS = [
    (
        "dq_operator_left_cert_active",
        "left_operators_with_active_certs",
        "UPDATE line_operators SET status = 'left' WHERE operator_code = 'OP-01'",
    ),
    (
        "dq_finding_critical_no_capa",
        "critical_findings_without_capa",
        "DELETE FROM capa_actions WHERE code = 'CAPA-1'",
    ),
    (
        "dq_capa_past_due_open",
        "capa_actions_past_due_still_open",
        "UPDATE capa_actions SET due_date = '2026-04-01'",
    ),
    (
        "dq_maintenance_done_no_date",
        "maintenance_done_without_completed_date",
        "UPDATE maintenance_jobs SET status = 'done'",
    ),
    (
        "dq_maintenance_retired_machine",
        "open_jobs_on_retired_machines",
        "UPDATE machines SET status = 'retired'",
    ),
    (
        "dq_meter_retired_readings",
        "retired_meters_with_recorded_readings",
        "UPDATE utility_meters SET status = 'retired'",
    ),
    (
        "dq_meter_reading_value_drop",
        "meter_readings_below_previous_value",
        "UPDATE meter_readings SET value = '90' WHERE code = 'RD-2'",
    ),
    (
        "dq_wash_done_no_date",
        "wash_batches_done_without_completed_date",
        "UPDATE wash_batches SET status = 'done'",
    ),
    (
        "dq_incentive_paid_below_threshold",
        "incentive_payouts_paid_below_threshold",
        "UPDATE incentive_payouts SET status = 'paid', efficiency_bp = 7000",
    ),
    (
        "dq_line_maintenance_roster",
        "active_operators_on_maintenance_lines",
        "UPDATE sewing_lines SET status = 'maintenance' WHERE code = 'L-1'",
    ),
]


@pytest.mark.parametrize(("kind", "key", "corruption"), FAILING_ROWS)
def test_workplace_dq_assertions(factory: Cli, kind: str, key: str, corruption: str) -> None:
    _seed_workplace(factory)
    assert_dq_row(factory, kind, key, corruption)
