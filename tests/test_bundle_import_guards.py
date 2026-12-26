"""Bundle import row guards: unknown/null fields, stamps, row counts."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from tests.conftest import fresh_cli, write_bundle


def buyer(code: str, **overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "code": code,
        "name": f"Buyer {code}",
        "country": "DE",
        "currency": "EUR",
        "contact_email": "",
        "payment_terms_days": 30,
        "status": "active",
        "created_at": "2026-01-02T03:04:05Z",
    }
    row.update(overrides)
    return row


def test_unknown_and_null_fields_refuse_per_row(tmp_path: Path) -> None:
    cli = fresh_cli(tmp_path)
    path = write_bundle(
        tmp_path / "bundle.json",
        {
            "buyers": [
                buyer("B-OK"),
                buyer("B-UNK", nickname="x"),
                buyer("B-NULL", name=None),
                buyer("B-NULLID", id=None),
            ]
        },
    )
    payload = cli.negative("bundle import", path=str(path), actor="root-admin")
    assert payload["applied"] == 1
    assert payload["refused"] == 3
    codes = {entry["code"] for entry in payload["refusals"]}
    assert codes == {"bundle_unknown_field", "bundle_null_field", "bundle_bad_id"}
    shown = cli.ok("buyer show", key="B-OK", actor="root-admin")
    assert shown["currency"] == "EUR"
    assert shown["created_at"] == "2026-01-02T03:04:05Z"


def test_created_at_must_be_iso_datetime_with_offset(tmp_path: Path) -> None:
    cli = fresh_cli(tmp_path)
    path = write_bundle(
        tmp_path / "bundle.json",
        {
            "buyers": [
                buyer("B-OFFSET", created_at="2026-01-02T05:04:05+02:00"),
                buyer("B-DATE", created_at="2026-01-02"),
                buyer("B-NAIVE", created_at="2026-01-02T03:04:05"),
                buyer("B-TEXT", created_at="yesterday"),
                buyer("B-NULLSTAMP", created_at=None),
            ]
        },
    )
    payload = cli.negative("bundle import", path=str(path), actor="root-admin")
    assert payload["applied"] == 1
    assert payload["refused"] == 4
    assert {entry["code"] for entry in payload["refusals"]} == {"bundle_bad_created_at"}
    shown = cli.ok("buyer show", key="B-OFFSET", actor="root-admin")
    assert shown["created_at"] == "2026-01-02T03:04:05Z"


def test_refused_counts_rows_not_refusal_entries(tmp_path: Path) -> None:
    cli = fresh_cli(tmp_path)
    path = write_bundle(
        tmp_path / "bundle.json",
        {
            "buyers": [buyer("B-OK"), buyer("B-BAD", mystery=1)],
            "audit_log": [{"id": 1}, {"id": 2}, {"id": 3}],
            "mystery_table": [{"id": 1}, {"id": 2}],
        },
    )
    payload = cli.negative("bundle import", path=str(path), actor="root-admin")
    assert payload["applied"] == 1
    # One bad buyer row + three audit rows + two unknown-table rows.
    assert payload["refused"] == 6
    assert payload["refusal_rate_bp"] == 8571
    with sqlite3.connect(cli.db_path) as conn:
        recorded = conn.execute("SELECT refused FROM bundle_imports").fetchone()
    assert recorded == (6,)
