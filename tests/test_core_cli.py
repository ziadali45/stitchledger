"""Core commands: init, health, metrics, settings, audit, backup,
pipeline, idempotency and the exit-code contract."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from stitchledger import __version__, commands_data
from stitchledger.command_types import Context
from stitchledger.config import Settings
from stitchledger.store import Session
from tests.conftest import HAS_FCHMOD, PIPELINE_KINDS, Cli


def test_init_idempotent_and_health(cli: Cli) -> None:
    again = cli.ok("init", actor_name="amina")
    assert again["actor_created"] is False
    assert again["schema_version"] == 16
    health = cli.ok("health")
    assert health["status"] == "ok"
    assert health["factory_name"] == "Test Factory"
    assert health["tables"]["actors"] == 1
    assert health["records"] >= 3
    version = cli.ok("version")
    assert version["version"] == __version__


def test_health_before_init_refused(tmp_path: Path) -> None:
    runner = Cli(tmp_path / "missing.db")
    runner.refused("health", expect=2, error="db_missing")


def test_metrics_prometheus_text(factory: Cli) -> None:
    metrics_prometheus_code, text, _ = factory.text("metrics")
    assert metrics_prometheus_code == 0
    assert "stitchledger_records" in text
    assert 'table="buyers"' in text
    assert "stitchledger_schema_version 16.0" in text
    assert "stitchledger_commands_total" in text


def test_settings_round_trip_audited(cli: Cli) -> None:
    assert cli.ok("settings get", key="factory_name")["value"] == ("Test Factory")
    cli.ok("settings set", key="four_point_limit", value="30")
    assert cli.ok("settings get", key="four_point_limit")["value"] == "30"
    missing = cli.refused("settings get", key="nope", expect=2)
    assert missing["error"] == "unknown_setting"


def test_audit_trail(factory: Cli) -> None:
    audit = factory.ok("audit list", limit="5")
    assert audit["total"] == 14
    assert audit["returned"] == 5
    assert len(audit["rows"]) == 5
    actions = [row["action"] for row in audit["rows"]]
    assert all(isinstance(action, str) and action for action in actions)
    buyers = factory.ok("audit list", entity="buyers")
    assert buyers["total"] >= 1
    assert all(row["entity"] == "buyers" for row in buyers["rows"])
    by_actor = factory.ok("audit list", actor_filter="amina", limit="3")
    assert all(row["actor"] == "amina" for row in by_actor["rows"])


def test_backup_restore_round_trip(factory: Cli, tmp_path: Path) -> None:
    backup = tmp_path / "backup.db"
    created = factory.ok("backup create", path=str(backup))
    assert created["bytes"] > 0
    if HAS_FCHMOD:
        assert stat.S_IMODE(os.stat(backup).st_mode) == 0o600
    factory.buyer("B-99", name="Later")
    assert factory.ok("buyer list", actor="amina")["total"] == 2
    restored = factory.ok("backup restore", path=str(backup))
    assert restored["schema_version"] == 16
    assert factory.ok("buyer list", actor="amina")["total"] == 1
    if HAS_FCHMOD:
        assert stat.S_IMODE(os.stat(factory.db_path).st_mode) == 0o600


def test_backup_restore_failure_reopens_live_session(
    factory: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backup = tmp_path / "backup.db"
    factory.ok("backup create", path=str(backup))
    ctx = Context(
        settings=Settings(db_path=factory.db_path),
        session=Session.connect(factory.db_path),
        actor="amina",
    )

    def broken_copy(source: Path, dest: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(commands_data.shutil, "copyfile", broken_copy)
    with pytest.raises(OSError, match="disk full"):
        commands_data._backup_restore(ctx, {"path": str(backup)})
    # The swap never landed, so the reopened session is the live
    # database with its seeded buyer intact, not a stranded None.
    assert ctx.session is not None
    rows = ctx.db().fetchall("SELECT code FROM buyers", ())
    assert [row["code"] for row in rows] == ["B-01"]
    ctx.db().close()


def test_backup_restore_refuses_garbage(factory: Cli, tmp_path: Path) -> None:
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"not a database at all")
    factory.refused("backup restore", path=str(junk), error="backup_corrupt")
    missing = factory.refused("backup restore", path=str(tmp_path / "no.db"), expect=2)
    assert missing["error"] == "backup_missing"
    # Live database untouched by both failures.
    assert factory.ok("buyer list", actor="amina")["total"] == 1


def test_pipeline_run_and_health(factory: Cli) -> None:
    health = factory.refused("pipeline health", actor="amina")
    assert set(health["never_run"]) == set(PIPELINE_KINDS)
    run = factory.ok("pipeline run", kind="due_work", as_of="2026-02-01")
    assert run["status"] == "completed"
    assert run["summary"]["overdue_tna_tasks"] == 0
    fabric = factory.ok("pipeline run", kind="fabric_position", as_of="2026-02-01")
    assert fabric["summary"]["rolls_awaiting_inspection"] == 1
    for kind in PIPELINE_KINDS:
        if kind in ("due_work", "fabric_position"):
            continue
        factory.ok("pipeline run", kind=kind, as_of="2026-02-01")
    health = factory.ok("pipeline health", actor="amina")
    assert health["never_run"] == []


def test_idempotency_replay_and_conflict(cli: Cli) -> None:
    args = (
        "buyer",
        "create",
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
    assert cli.ok("buyer list", actor="amina")["total"] == 1
    conflict = cli.refused_create("buyer", code="B-02", name="Other", idempotency_key="req-1")
    assert conflict["error"] == "idempotency_conflict"


def test_idempotency_failed_attempt_releases_key(cli: Cli) -> None:
    cli.buyer("B-01", name="One")
    idempotency_failed_refused = cli.refused_create(
        "buyer", code="B-01", name="Dupe", idempotency_key="req-2"
    )
    assert idempotency_failed_refused["error"] == "duplicate_code"
    # The failed attempt released the key, so a corrected retry succeeds.
    created = cli.buyer("B-02", name="Two", idempotency_key="req-2")
    assert created["code"] == "B-02"


def test_actor_required_and_unknown_command(cli: Cli) -> None:
    actor_required_code, _, stderr = cli.text("buyer create", code="B-01", name="X", actor=None)
    assert actor_required_code == 2  # argparse: --actor is required on mutations
    assert "actor" in stderr
    actor_required_code, _, _ = cli.text("nonsense-command")
    assert actor_required_code == 2
    actor_required_code, _text, _ = cli.text()
    assert actor_required_code == 2


def test_calc_commands(cli: Cli) -> None:
    listing = cli.ok("calc", "list")
    assert listing["total"] >= 60
    groups = {row["group"] for row in listing["rows"]}
    assert groups == {"production", "quality", "finance", "planning"}
    calc_commands_result = cli.ok(
        "calc run", name="margin", params="price_cents=1000,cost_cents=750"
    )
    assert calc_commands_result["margin_pct"] == "25.00"
    unknown = cli.refused("calc run", name="nope", expect=2)
    assert unknown["error"] == "unknown_calc"
    bad_param = cli.refused("calc run", name="margin", params="price_cents", expect=2)
    assert bad_param["error"] == "bad_param"
    # Semicolon grammar: list values keep their commas through the CLI.
    listed = cli.ok(
        "calc run",
        name="critical-chain-slack",
        params="durations=5,3,7,4;deadline_days=25;buffer_days=2",
    )
    assert listed["chain_days"] == "19.00"
    assert listed["verdict"] == "chain_covered"
    duplicate = cli.refused(
        "calc run", name="margin", params="price_cents=1000;price_cents=900", expect=2
    )
    assert duplicate["error"] == "bad_param"


def test_report_commands(factory: Cli) -> None:
    listing = factory.ok("report list", actor="amina")
    assert "orders-by-status" in {row["name"] for row in listing["rows"]}
    report_commands_result = factory.ok("report run", name="orders-by-status", as_of="2026-02-01")
    assert report_commands_result["rows"] == [
        {
            "currency": "USD",
            "status": "confirmed",
            "orders": 1,
            "pieces": 1000,
            "value_cents": 625000,
        }
    ]
    unknown = factory.refused("report run", name="nope", expect=2)
    assert unknown["error"] == "unknown_report"


def test_json_error_shape(cli: Cli) -> None:
    json_error_code, json_error_payload, stderr = cli.run("buyer show", key="GHOST")
    assert json_error_code == 1
    assert json_error_payload["error"] == "not_found"
    assert json.loads(stderr)["error"] == "not_found"
