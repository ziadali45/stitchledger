"""Core commands: init, health, metrics, settings, audit, backup,
pipeline, idempotency and the exit-code contract."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from tests.conftest import Cli


def test_init_idempotent_and_health(cli: Cli) -> None:
    again = cli.ok("init", "--actor-name", "amina")
    assert again["actor_created"] is False
    assert again["schema_version"] == 1
    health = cli.ok("health")
    assert health["status"] == "ok"
    assert health["factory_name"] == "Test Factory"
    assert health["tables"]["actors"] == 1
    assert health["records"] >= 3
    version = cli.ok("version")
    assert version["version"] == "0.1.0"


def test_health_before_init_refused(tmp_path: Path) -> None:
    runner = Cli(tmp_path / "missing.db")
    refused = runner.refused("health", code=2)
    assert refused["error"] == "db_missing"


def test_metrics_prometheus_text(factory: Cli) -> None:
    code, text, _ = factory.text("metrics")
    assert code == 0
    assert "stitchledger_records" in text
    assert 'table="buyers"' in text
    assert "stitchledger_schema_version 1.0" in text
    assert "stitchledger_commands_total" in text


def test_settings_round_trip_audited(cli: Cli) -> None:
    assert cli.ok("settings", "get", "--actor", "amina", "--key", "factory_name")["value"] == (
        "Test Factory"
    )
    cli.ok("settings", "set", "--actor", "amina", "--key", "shift_pattern", "--value", "two-shift")
    assert cli.ok("settings", "get", "--actor", "amina", "--key", "shift_pattern")["value"] == (
        "two-shift"
    )
    missing = cli.ok("settings", "get", "--actor", "amina", "--key", "nope")
    assert missing["value"] == ""


def test_audit_trail(factory: Cli) -> None:
    audit = factory.ok("audit", "list", "--actor", "amina", "--limit", "5")
    assert audit["total"] == 5
    actions = [row["action"] for row in audit["rows"]]
    assert all(isinstance(action, str) and action for action in actions)
    buyers = factory.ok("audit", "list", "--actor", "amina", "--entity", "buyers")
    assert buyers["total"] >= 1
    assert all(row["entity"] == "buyers" for row in buyers["rows"])
    by_actor = factory.ok(
        "audit", "list", "--actor", "amina", "--actor-filter", "amina", "--limit", "3"
    )
    assert all(row["actor"] == "amina" for row in by_actor["rows"])


def test_backup_restore_round_trip(factory: Cli, tmp_path: Path) -> None:
    backup = tmp_path / "backup.db"
    created = factory.ok("backup", "create", "--actor", "amina", "--path", str(backup))
    assert created["bytes"] > 0
    assert stat.S_IMODE(os.stat(backup).st_mode) == 0o600
    factory.ok("buyer", "create", "--actor", "amina", "--code", "B-99", "--name", "Later")
    assert factory.ok("buyer", "list", "--actor", "amina")["total"] == 2
    restored = factory.ok("backup", "restore", "--actor", "amina", "--path", str(backup))
    assert restored["schema_version"] == 1
    assert factory.ok("buyer", "list", "--actor", "amina")["total"] == 1
    assert stat.S_IMODE(os.stat(factory.db_path).st_mode) == 0o600


def test_backup_restore_refuses_garbage(factory: Cli, tmp_path: Path) -> None:
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"not a database at all")
    refused = factory.refused("backup", "restore", "--actor", "amina", "--path", str(junk))
    assert refused["error"] == "backup_corrupt"
    missing = factory.refused(
        "backup", "restore", "--actor", "amina", "--path", str(tmp_path / "no.db"), code=2
    )
    assert missing["error"] == "backup_missing"
    # Live database untouched by both failures.
    assert factory.ok("buyer", "list", "--actor", "amina")["total"] == 1


def test_pipeline_run_and_health(factory: Cli) -> None:
    health = factory.refused("pipeline", "health", "--actor", "amina")
    assert set(health["never_run"]) == {"due_work", "certificate_watch", "fabric_position"}
    run = factory.ok(
        "pipeline", "run", "--actor", "amina", "--kind", "due_work", "--as-of", "2026-02-01"
    )
    assert run["status"] == "completed"
    assert run["summary"]["overdue_tna_tasks"] == 0
    fabric = factory.ok(
        "pipeline", "run", "--actor", "amina", "--kind", "fabric_position", "--as-of", "2026-02-01"
    )
    assert fabric["summary"]["rolls_awaiting_inspection"] == 1
    factory.ok(
        "pipeline",
        "run",
        "--actor",
        "amina",
        "--kind",
        "certificate_watch",
        "--as-of",
        "2026-02-01",
    )
    health = factory.ok("pipeline", "health", "--actor", "amina")
    assert health["never_run"] == []


def test_idempotency_replay_and_conflict(cli: Cli) -> None:
    args = (
        "buyer",
        "create",
        "--actor",
        "amina",
        "--code",
        "B-01",
        "--name",
        "Northwind",
        "--idempotency-key",
        "req-1",
    )
    first = cli.ok(*args)
    assert "idempotent_replay" not in first
    replay = cli.ok(*args)
    assert replay["idempotent_replay"] is True
    assert replay["id"] == first["id"]
    assert cli.ok("buyer", "list", "--actor", "amina")["total"] == 1
    conflict = cli.refused(
        "buyer",
        "create",
        "--actor",
        "amina",
        "--code",
        "B-02",
        "--name",
        "Other",
        "--idempotency-key",
        "req-1",
    )
    assert conflict["error"] == "idempotency_conflict"


def test_idempotency_failed_attempt_releases_key(cli: Cli) -> None:
    cli.ok("buyer", "create", "--actor", "amina", "--code", "B-01", "--name", "One")
    refused = cli.refused(
        "buyer",
        "create",
        "--actor",
        "amina",
        "--code",
        "B-01",
        "--name",
        "Dupe",
        "--idempotency-key",
        "req-2",
    )
    assert refused["error"] == "duplicate_code"
    # The failed attempt released the key, so a corrected retry succeeds.
    created = cli.ok(
        "buyer",
        "create",
        "--actor",
        "amina",
        "--code",
        "B-02",
        "--name",
        "Two",
        "--idempotency-key",
        "req-2",
    )
    assert created["code"] == "B-02"


def test_actor_required_and_unknown_command(cli: Cli) -> None:
    code, _, stderr = cli.text("buyer", "create", "--code", "B-01", "--name", "X")
    assert code == 2  # argparse: --actor is required on mutations
    assert "actor" in stderr
    code, _, _ = cli.text("nonsense-command")
    assert code == 2
    code, _text, _ = cli.text()
    assert code == 2


def test_calc_commands(cli: Cli) -> None:
    listing = cli.ok("calc", "list")
    assert listing["total"] >= 60
    groups = {row["group"] for row in listing["rows"]}
    assert groups == {"production", "quality", "finance", "planning"}
    result = cli.ok(
        "calc", "run", "--name", "margin", "--params", "price_cents=1000,cost_cents=750"
    )
    assert result["margin_pct"] == "25.00"
    unknown = cli.refused("calc", "run", "--name", "nope", code=2)
    assert unknown["error"] == "unknown_calc"
    bad_param = cli.refused("calc", "run", "--name", "margin", "--params", "price_cents", code=2)
    assert bad_param["error"] == "bad_param"


def test_report_commands(factory: Cli) -> None:
    listing = factory.ok("report", "list", "--actor", "amina")
    assert listing["total"] == 24
    result = factory.ok(
        "report", "run", "--actor", "amina", "--name", "orders-by-status", "--as-of", "2026-02-01"
    )
    assert result["rows"] == [
        {"status": "confirmed", "orders": 1, "pieces": 1000, "value_cents": 625000}
    ]
    unknown = factory.refused("report", "run", "--actor", "amina", "--name", "nope", code=2)
    assert unknown["error"] == "unknown_report"


def test_json_error_shape(cli: Cli) -> None:
    code, payload, stderr = cli.run("buyer", "show", "--actor", "amina", "--key", "GHOST")
    assert code == 1
    assert payload["error"] == "not_found"
    assert json.loads(stderr)["error"] == "not_found"
