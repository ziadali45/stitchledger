"""Spec/migration alignment, configuration and observability outcomes."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from tests.conftest import Cli, refused_call

from stitchledger.config import LOG_LEVELS, Settings
from stitchledger.errors import duplicate, not_found, refused, unusable
from stitchledger.migrations import TABLES
from stitchledger.observability import (
    configure_logging,
    get_logger,
    health_check,
    init_sentry,
    metrics_text,
    record_command,
)
from stitchledger.spec_types import PRIVILEGED_ROLES, ROLE_PERMISSIONS, ROLES, role_can
from stitchledger.specs import BY_NAME, BY_TABLE, ENTITIES, entity
from stitchledger.store import Session

KNOWN_KINDS = {
    "code",
    "text",
    "email",
    "int",
    "pos_int",
    "nonneg_int",
    "bp",
    "cents",
    "decimal",
    "date",
    "choice",
    "ref",
}
KNOWN_PERMISSIONS = {
    "read",
    "write",
    "approve",
    "finance",
    "fabric",
    "production",
    "quality",
    "admin",
}


def test_entity_registry_is_complete_and_unique() -> None:
    assert len(ENTITIES) == 52
    assert len(BY_NAME) == 52
    assert len(BY_TABLE) == 52
    assert entity("buyer").table == "buyers"
    assert entity("purchase-order").name == "purchase-order"
    error = refused_call(entity, "no-such-entity")
    assert error.code == "unknown_entity"


def test_every_entity_table_and_field_exists_in_frozen_schema(tmp_path: Path) -> None:
    with Session.connect(tmp_path / "spec.db", create=True) as session:
        session.migrate()
        for spec in ENTITIES:
            assert spec.table in TABLES, spec.name
            columns = {row["name"] for row in session.fetchall(f"PRAGMA table_info({spec.table})")}
            assert "id" in columns
            for spec_field in spec.fields:
                assert spec_field.name in columns, (spec.name, spec_field.name)
                assert spec_field.kind in KNOWN_KINDS, (spec.name, spec_field.name)
            if spec.has_created_at:
                assert "created_at" in columns, spec.name
            if spec.has_code:
                assert "code" in columns, spec.name


def test_transitions_reference_declared_statuses() -> None:
    for spec in ENTITIES:
        statuses = set(spec.statuses)
        for source, targets in spec.transitions.items():
            assert source in statuses, (spec.name, source)
            assert set(targets) <= statuses, (spec.name, targets)
            assert source not in targets, spec.name
        status_field = spec.field(spec.status_field) if spec.status_field else None
        if status_field is not None and spec.transitions:
            assert status_field.default in statuses, spec.name
        assert spec.create_permission in KNOWN_PERMISSIONS, spec.name


def test_reference_fields_point_at_declared_tables() -> None:
    for spec in ENTITIES:
        for spec_field in spec.fields:
            if spec_field.kind == "ref":
                assert spec_field.ref in BY_TABLE, (spec.name, spec_field.name)
            if spec_field.kind == "choice":
                assert spec_field.choices, (spec.name, spec_field.name)
                assert spec_field.default in spec_field.choices


def test_role_permission_matrix() -> None:
    assert set(ROLES) == set(ROLE_PERMISSIONS)
    for role, permissions in ROLE_PERMISSIONS.items():
        assert "read" in permissions, role
        assert permissions <= KNOWN_PERMISSIONS, role
    assert role_can("admin", "admin")
    assert role_can("manager", "approve")
    assert not role_can("viewer", "write")
    assert not role_can("operator", "finance")
    assert not role_can("ghost-role", "read")
    assert set(PRIVILEGED_ROLES) == {"admin", "manager"}


def test_settings_from_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("STITCHLEDGER_DB", str(tmp_path / "example-factory.db"))
    monkeypatch.setenv("STITCHLEDGER_LOG_LEVEL", "debug")
    monkeypatch.setenv("SENTRY_DSN", "https://example.invalid/1")
    settings = Settings.from_env(json_output=True)
    assert settings.db_path == tmp_path / "example-factory.db"
    assert settings.log_level == "DEBUG"
    assert settings.json_output is True
    assert settings.sentry_dsn.startswith("https://")
    override = Settings.from_env(db="other.db")
    assert override.db_path == Path("other.db")


def test_settings_defaults_and_bad_log_level(monkeypatch: pytest.MonkeyPatch) -> None:
    for settings_defaults_name in ("STITCHLEDGER_DB", "STITCHLEDGER_LOG_LEVEL", "SENTRY_DSN"):
        monkeypatch.delenv(settings_defaults_name, raising=False)
    settings = Settings.from_env()
    assert settings.db_path == Path("stitchledger.db")
    assert settings.log_level == "INFO"
    assert settings.sentry_dsn == ""
    assert set(LOG_LEVELS) == {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
    monkeypatch.setenv("STITCHLEDGER_LOG_LEVEL", "chatty")
    error = refused_call(Settings.from_env)
    assert error.code == "bad_log_level"
    assert error.exit_code == 2


def test_error_types_carry_exit_codes_and_payloads() -> None:
    refusal = refused("insufficient_fabric", "not enough", free_m="10")
    assert refusal.exit_code == 1
    assert refusal.payload() == {
        "error": "insufficient_fabric",
        "message": "not enough",
        "details": {"free_m": "10"},
    }
    unusable_error = unusable("bad_code", "bad")
    assert unusable_error.exit_code == 2
    assert "details" not in unusable_error.payload()
    missing = not_found("buyer", "B-99")
    assert missing.code == "not_found"
    assert missing.exit_code == 1
    clash = duplicate("buyer", "B-01")
    assert clash.code == "duplicate_code"
    assert clash.details["key"] == "B-01"
    assert json.loads(json.dumps(refusal.payload()))["error"] == "insufficient_fabric"


def test_metrics_text_is_aggregate_prometheus() -> None:
    record_command("ok")
    text = metrics_text({"buyers": 3, "purchase_orders": 2}, 1)
    assert 'stitchledger_records{table="buyers"} 3.0' in text
    assert 'stitchledger_records{table="purchase_orders"} 2.0' in text
    assert "stitchledger_schema_version 1.0" in text
    assert "stitchledger_commands_total" in text
    # Aggregate only: no record codes or names leak into metrics.
    assert "Northwind" not in text
    assert "B-01" not in text


def test_logging_configuration_and_sentry_opt_in() -> None:
    configure_logging("WARNING")
    assert logging.getLogger().level == logging.WARNING
    logger = get_logger("stitchledger.test")
    assert logger is not None
    configure_logging("INFO")
    assert init_sentry("") is False


def test_health_payload_has_no_catalogue_rows(cli: Cli) -> None:
    health = cli.ok("health", actor=None)
    assert set(health) >= {"status", "schema_version", "records", "tables"}
    assert health["tables"]["buyers"] == 0
    rendered = json.dumps(health)
    assert "amina" not in rendered


def test_health_check_reports_schema_drift() -> None:
    current = health_check({"buyers": 2, "actors": 1}, 13, 13, "0.7.0", "Factory")
    assert current["status"] == "ok"
    assert current["records"] == 3
    assert current["tables"] == {"buyers": 2, "actors": 1}
    behind = health_check({"buyers": 0}, 12, 13, "0.7.0", None)
    assert behind["status"] == "schema_behind"
    assert behind["schema_version"] == 12
    assert behind["latest_schema"] == 13
    assert behind["factory_name"] is None
