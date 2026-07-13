"""Backup verify: sound/diverged answers without swapping anything.

Verify is the ``--verify`` mode of ``backup restore``: same leaf,
same admin actor gate, but it only reports — integrity, foreign
keys, schema version, audit chain, row counts and the diff against
live — and writes neither side.
"""

from __future__ import annotations

import hashlib
import sqlite3
import stat
from pathlib import Path

from tests.conftest import Cli

from stitchledger.migrations import LATEST_VERSION


def make_backup(factory: Cli, tmp_path: Path, name: str = "backup.db") -> Path:
    target = tmp_path / name
    factory.ok("backup create", path=str(target))
    return target


def live_counts(factory: Cli) -> dict[str, int]:
    """Counts verify must not move, read straight from the file."""
    with sqlite3.connect(factory.db_path) as conn:
        return {
            "audit_log": int(conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]),
            "buyers": int(conn.execute("SELECT COUNT(*) FROM buyers").fetchone()[0]),
            "actors": int(conn.execute("SELECT COUNT(*) FROM actors").fetchone()[0]),
        }


def test_verify_clean_backup_answers_exit_zero_and_writes_nothing(
    factory: Cli, tmp_path: Path
) -> None:
    backup = make_backup(factory, tmp_path)
    before = live_counts(factory)
    digest = hashlib.sha256(backup.read_bytes()).hexdigest()
    result = factory.ok("backup restore", path=str(backup), verify=True)
    assert result["valid"] is True
    assert result["sound"] is True
    assert result["diverged"] is False
    assert result["integrity_check"] == "ok"
    assert result["foreign_key_violations"] == 0
    assert result["schema_version"] == LATEST_VERSION
    assert result["latest_schema_version"] == LATEST_VERSION
    assert result["schema_current"] is True
    assert result["audit_chain"]["valid"] is True
    assert result["audit_chain"]["broken_link"] is None
    assert result["row_counts"]["buyers"] == 1
    assert result["live_row_counts"]["buyers"] == 1
    assert result["total_rows"] == sum(result["row_counts"].values())
    diff = result["diff"]
    assert diff["tables_only_in_backup"] == []
    assert diff["tables_only_in_live"] == []
    assert diff["row_count_deltas"] == {}
    assert diff["differing_tables"] == []
    assert diff["differing_kinds"] == []
    # The one expected gap: backup create audited into live after
    # the file was written. Reported as volatile, never divergence.
    assert diff["volatile_deltas"]["audit_log"]["delta"] == 1
    # No writes on either side: live counts, backup bytes and mode
    # unchanged, and no pre-restore safety copy was made.
    assert live_counts(factory) == before
    assert hashlib.sha256(backup.read_bytes()).hexdigest() == digest
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert not Path(str(factory.db_path) + ".pre-restore").exists()


def test_verify_diverged_backup_answers_exit_one_with_named_delta(
    factory: Cli, tmp_path: Path
) -> None:
    backup = make_backup(factory, tmp_path)
    factory.buyer("B-AFTER", name="After Backup", country="FR")
    before = live_counts(factory)
    result = factory.negative("backup restore", path=str(backup), verify=True)
    assert result["valid"] is False
    assert result["sound"] is True
    assert result["diverged"] is True
    diff = result["diff"]
    assert diff["row_count_deltas"]["buyers"] == {"backup": 1, "live": 2, "delta": 1}
    assert "buyers" in diff["differing_tables"]
    assert "buyer" in diff["differing_kinds"]
    # Diverged is a report, not a swap: the new buyer stays live,
    # counts do not move, and no safety copy appears.
    assert factory.ok("buyer show", key="B-AFTER")["code"] == "B-AFTER"
    assert live_counts(factory) == before
    assert not Path(str(factory.db_path) + ".pre-restore").exists()


def test_verify_refuses_corrupt_truncated_and_foreign_files(
    factory: Cli, tmp_path: Path
) -> None:
    backup = make_backup(factory, tmp_path)
    before = live_counts(factory)
    garbage = tmp_path / "garbage.db"
    garbage.write_bytes(b"not a database at all" * 64)
    refused = factory.refused("backup restore", path=str(garbage), verify=True, expect=1)
    assert refused["error"] == "backup_corrupt"
    truncated = tmp_path / "truncated.db"
    truncated.write_bytes(backup.read_bytes()[:512])
    refused = factory.refused("backup restore", path=str(truncated), verify=True, expect=1)
    assert refused["error"] == "backup_corrupt"
    foreign = tmp_path / "foreign.db"
    with sqlite3.connect(foreign) as conn:
        conn.execute("CREATE TABLE notes (id INTEGER, body TEXT)")
        conn.commit()
    refused = factory.refused("backup restore", path=str(foreign), verify=True, expect=1)
    assert refused["error"] == "backup_shape"
    missing = factory.refused(
        "backup restore", path=str(tmp_path / "no.db"), verify=True, expect=2
    )
    assert missing["error"] == "backup_missing"
    assert live_counts(factory) == before
    assert factory.ok("health")["status"] == "ok"


def test_verify_reports_broken_audit_chain_as_unsound(
    factory: Cli, tmp_path: Path
) -> None:
    backup = make_backup(factory, tmp_path)
    # Tampering past the append-only triggers: the chain walk is
    # what catches the edited entry, and verify states it instead
    # of calling the backup sound or merely diverged.
    with sqlite3.connect(backup) as conn:
        conn.execute("DROP TRIGGER audit_log_append_only_update")
        conn.execute(
            "UPDATE audit_log SET detail = 'forged'"
            " WHERE id = (SELECT MIN(id) FROM audit_log)"
        )
        conn.commit()
    result = factory.negative("backup restore", path=str(backup), verify=True)
    assert result["valid"] is False
    assert result["sound"] is False
    assert result["diverged"] is False
    assert result["audit_chain"]["valid"] is False
    assert result["audit_chain"]["broken_link"]["reason"] == "entry_hash_mismatch"


def test_verify_keeps_the_restore_leaf_admin_gate(factory: Cli, tmp_path: Path) -> None:
    backup = make_backup(factory, tmp_path)
    factory.create("actor", "vera", name="Vera", role="viewer")
    refused = factory.refused(
        "backup restore", path=str(backup), verify=True, actor="vera", expect=1
    )
    assert refused["error"] == "permission_denied"
