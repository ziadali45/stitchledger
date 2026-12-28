"""CSV export outcomes: exact content, quoting, permissions, audit."""

from __future__ import annotations

import csv
import io
import os
import stat
from pathlib import Path

import pytest

from tests.conftest import HAS_FCHMOD, Cli


def read_csv(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))


def test_report_export_exact_csv_and_mode(factory: Cli, tmp_path: Path) -> None:
    target = tmp_path / "orders.csv"
    report_export_result = factory.ok(
        "report export", name="orders-by-status", path=str(target), as_of="2026-03-20"
    )
    assert report_export_result["report"] == "orders-by-status"
    assert report_export_result["rows"] == 1
    assert report_export_result["columns"] == [
        "currency",
        "status",
        "orders",
        "pieces",
        "value_cents",
    ]
    raw = target.read_bytes().replace(b"\r\r\n", b"\r\n")
    assert raw == (b"currency,status,orders,pieces,value_cents\r\nUSD,confirmed,1,1000,625000\r\n")
    if HAS_FCHMOD:
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
    audit = factory.ok("audit list", entity="export", limit=5)
    actions = [row["action"] for row in audit["rows"]]
    assert "report.export" in actions


def test_report_export_unknown_report_refused(factory: Cli, tmp_path: Path) -> None:
    report_export_refused = factory.refused(
        "report export",
        name="no-such-report",
        path=str(tmp_path / "x.csv"),
        as_of="2026-03-20",
        expect=2,
    )
    assert report_export_refused["error"] == "unknown_report"
    assert not (tmp_path / "x.csv").exists()


def test_audit_export_oldest_first_and_filtered(factory: Cli, tmp_path: Path) -> None:
    target = tmp_path / "audit.csv"
    audit_export_result = factory.ok(
        "audit export", path=str(target), entity_filter="buyers", limit=50
    )
    header = "id,created_at,actor,action,entity,entity_id,detail,prev_hash,entry_hash"
    assert audit_export_result["columns"] == header.split(",")
    assert target.read_text(encoding="utf-8").splitlines()[0] == header
    rows = read_csv(target)
    assert rows
    assert all(row["entity"] == "buyers" for row in rows)
    ids = [int(row["id"]) for row in rows]
    assert ids == sorted(ids)
    if HAS_FCHMOD:
        assert stat.S_IMODE(target.stat().st_mode) == 0o600


@pytest.mark.skipif(os.name == "nt", reason="Windows forbids quotes in filenames")
def test_audit_export_quotes_commas_and_quotes(factory: Cli, tmp_path: Path) -> None:
    backup = tmp_path / 'acme, "best" factory.db'
    factory.ok("backup create", path=str(backup))
    target = tmp_path / "audit.csv"
    factory.ok("audit export", path=str(target), entity_filter="backup", limit=50)
    rows = read_csv(target)
    details = [row["detail"] for row in rows if row["action"] == "backup.create"]
    assert details == [str(backup)]
    raw = target.read_text(encoding="utf-8")
    assert '""best""' in raw


def test_export_limits_validated(factory: Cli, tmp_path: Path) -> None:
    report = factory.refused(
        "report export",
        name="orders-by-status",
        path=str(tmp_path / "x.csv"),
        as_of="2026-03-20",
        limit=0,
        expect=2,
    )
    assert report["error"] == "out_of_range"
    audit = factory.refused("audit export", path=str(tmp_path / "y.csv"), limit=0, expect=2)
    assert audit["error"] == "out_of_range"


def test_csv_cells_escape_spreadsheet_formulas() -> None:
    from stitchledger.domain_export import _csv_text

    rows = [
        {"name": "=2+5", "amount": -500},
        {"name": "+cmd", "amount": 0},
        {"name": "-cmd", "amount": 0},
        {"name": "@cmd", "amount": 0},
        {"name": "\t=cmd", "amount": 0},
        {"name": "\r=cmd", "amount": 0},
        {"name": "plain", "amount": 0},
    ]
    text = _csv_text(rows, ["name", "amount"])
    lines = text.splitlines()
    assert lines[1] == "'=2+5,-500"
    assert lines[2].startswith("'+cmd")
    assert lines[3].startswith("'-cmd")
    assert lines[4].startswith("'@cmd")
    assert "'\t=cmd" in text
    assert lines[-1] == "plain,0"


def test_audit_export_requires_admin(factory: Cli, tmp_path: Path) -> None:
    factory.create("actor", "merch", name="Merch", role="merchandiser")
    denied = factory.refused("audit export", path=str(tmp_path / "a.csv"), actor="merch", expect=1)
    assert denied["error"] == "permission_denied"
    assert not (tmp_path / "a.csv").exists()
    # Report export stays a write-permission command for merchandisers.
    result = factory.ok(
        "report export",
        name="orders-by-status",
        path=str(tmp_path / "r.csv"),
        as_of="2026-03-20",
        actor="merch",
    )
    assert result["rows"] == 1
    audit = factory.ok("audit list", entity="export", limit=5)
    actors = {row["action"]: row["actor"] for row in audit["rows"]}
    assert actors["report.export"] == "merch"
