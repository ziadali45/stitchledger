"""Exit-code contract at the dispatch boundary.

Settings, logging and error-tracking setup are part of the
environment a command runs in: bad values answer with the typed
envelope and exit 2 instead of a traceback. A closed output pipe
is exit 0, and corrupt stored settings refuse typed rather than
crashing the reader that parses them.
"""

from __future__ import annotations

import io
import json
import sqlite3

import pytest

from tests.conftest import Cli, inspect_roll_ok


def test_bad_log_level_is_typed_exit_2(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STITCHLEDGER_LOG_LEVEL", "chatty")
    payload = cli.unusable("health", actor=None)
    assert isinstance(payload, dict)
    assert payload["error"] == "bad_log_level"


def test_bad_sentry_dsn_is_typed_exit_2(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTRY_DSN", "not a dsn at all")
    payload = cli.unusable("health", actor=None)
    assert isinstance(payload, dict)
    assert payload["error"] == "bad_sentry_dsn"


class _BrokenPipe(io.StringIO):
    def write(self, text: str) -> int:
        raise BrokenPipeError("reader closed")


def test_broken_pipe_on_stdout_exits_zero(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    from stitchledger.cli import main

    monkeypatch.setattr("sys.stdout", _BrokenPipe())
    code = main(["--db", str(cli.db_path), "--json", "health"])
    assert code == 0


def _corrupt_setting(cli: Cli, key: str, value: str) -> None:
    with sqlite3.connect(cli.db_path) as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def test_corrupt_warn_days_setting_refuses_typed(factory: Cli) -> None:
    _corrupt_setting(factory, "certificate_warn_days", "soon")
    payload = factory.unusable("pipeline run", kind="certificate_watch", as_of="2026-03-20")
    assert isinstance(payload, dict)
    assert payload["error"] == "corrupt_setting"
    assert payload["details"]["key"] == "certificate_warn_days"


def test_corrupt_overhead_setting_refuses_typed(factory: Cli) -> None:
    _corrupt_setting(factory, "overhead_bp_default", "lots")
    payload = factory.unusable("style cost", key="ST-100", labour_rate_cents_per_minute=10)
    assert isinstance(payload, dict)
    assert payload["error"] == "corrupt_setting"


def test_corrupt_four_point_setting_refuses_typed(factory: Cli) -> None:
    _corrupt_setting(factory, "four_point_limit", "strict")
    payload = factory.unusable(
        "fabric-roll inspect",
        key="R-1",
        inspected_m="1500",
        points=30,
        length_yards="1640",
        width_inches="71",
    )
    assert isinstance(payload, dict)
    assert payload["error"] == "corrupt_setting"
    # The roll was not inspected under a guessed limit.
    assert factory.ok("fabric-roll show", key="R-1")["status"] == "received"
    _corrupt_setting(factory, "four_point_limit", "40")
    assert inspect_roll_ok(factory)["status"] == "inspected"


def test_health_payload_is_json_envelope(cli: Cli) -> None:
    code, payload, _ = cli.run("health", actor=None)
    assert code == 0
    assert json.loads(json.dumps(payload))["status"] == "ok"


def _set_schema_version(cli: Cli, version: int) -> None:
    with sqlite3.connect(cli.db_path) as conn:
        conn.execute("DELETE FROM schema_meta")
        conn.execute("INSERT INTO schema_meta(version) VALUES (?)", (version,))


def test_schema_drift_refuses_and_health_reports_it(factory: Cli) -> None:
    from stitchledger.migrations import LATEST_VERSION

    _set_schema_version(factory, LATEST_VERSION - 1)
    refused = factory.unusable("buyer list")
    assert isinstance(refused, dict)
    assert refused["error"] == "schema_drift"
    assert refused["details"]["schema_version"] == LATEST_VERSION - 1
    health = factory.negative("health", actor=None)
    assert health["status"] == "schema_behind"
    assert health["schema_version"] == LATEST_VERSION - 1
    _set_schema_version(factory, LATEST_VERSION)
    assert factory.ok("buyer list")["total"] == 1


def test_schema_ahead_also_refuses(factory: Cli) -> None:
    from stitchledger.migrations import LATEST_VERSION

    _set_schema_version(factory, LATEST_VERSION + 5)
    health = factory.negative("health", actor=None)
    assert health["status"] == "schema_ahead"
    refused = factory.unusable("buyer list")
    assert isinstance(refused, dict)
    assert refused["error"] == "schema_drift"


def test_last_active_admin_cannot_be_suspended_or_demoted(cli: Cli) -> None:
    suspended = cli.refused("actor transition", key="amina", to="suspended", error="last_admin")
    assert suspended["details"]["actor"] == "amina"
    demoted = cli.refused("actor update", key="amina", role="viewer", error="last_admin")
    assert demoted["details"]["actor"] == "amina"
    cli.create("actor", "second-admin", name="Second", role="admin")
    moved = cli.ok("actor transition", key="amina", to="suspended", actor="second-admin")
    assert moved["status"] == "suspended"


def test_init_refuses_existing_non_admin_actor(cli: Cli) -> None:
    cli.create("actor", "vera", name="Vera", role="viewer")
    refused = cli.refused("init", actor_name="vera", error="actor_not_admin", actor=None)
    assert refused["details"]["role"] == "viewer"
    again = cli.ok("init", actor_name="amina", actor=None)
    assert again["actor_created"] is False
    assert again["actor_role"] == "admin"
    # An unknown name on a populated database mints nothing: the
    # bootstrap admin exists only while the actors table is empty.
    unknown = cli.refused("init", actor_name="mallory", error="bootstrap_closed", actor=None)
    assert unknown["details"]["actor"] == "mallory"
    assert cli.ok("actor list")["total"] == 2
