"""Bundle check as a true simulation: staged, predicted, rolled back."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from tests.conftest import Cli

STAMP = "2026-01-02T03:04:05Z"


def write_bundle(path: Path, tables: dict[str, object]) -> Path:
    stamp = hashlib.sha256(json.dumps(tables, sort_keys=True).encode("utf-8")).hexdigest()
    path.write_text(
        json.dumps(
            {
                "format": "stitchledger.bundle",
                "version": 1,
                "exported_at": STAMP,
                "tables": tables,
                "stamp": stamp,
            }
        ),
        encoding="utf-8",
    )
    return path


def fresh(tmp_path: Path) -> Cli:
    cli = Cli(tmp_path / "fresh.db")
    cli.ok("init", actor_name="root-admin", name="Root", factory_name="Fresh")
    return cli


def snapshot(cli: Cli) -> dict[str, list[tuple[object, ...]]]:
    """Every table's rows: check must leave this byte-for-byte equal."""
    with sqlite3.connect(cli.db_path) as conn:
        tables = [
            str(row[0])
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
            )
        ]
        return {
            table: conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()  # noqa: S608
            for table in tables
        }


def buyer(code: str, **overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "code": code,
        "name": f"Buyer {code}",
        "country": "DE",
        "currency": "EUR",
        "contact_email": "orders@example.com",
        "payment_terms_days": 30,
        "status": "active",
        "created_at": STAMP,
    }
    row.update(overrides)
    return row


def style(code: str, row_id: int) -> dict[str, object]:
    return {
        "id": row_id,
        "code": code,
        "name": f"Style {code}",
        "category": "knit_top",
        "smv_minutes": "12.5",
        "target_cost_cents": 450,
        "status": "development",
        "created_at": STAMP,
    }


def order(code: str, buyer_code: str, style_code: str, **overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "code": code,
        "buyer_id": buyer_code,
        "style_id": style_code,
        "quantity": 10,
        "unit_price_cents": 625,
        "order_date": "2026-01-05",
        "ship_date": "2026-04-01",
        "penalty_bp_per_week": 0,
        "status": "confirmed",
        "created_at": STAMP,
    }
    row.update(overrides)
    return row


def test_check_predicts_import_row_for_row_and_writes_nothing(tmp_path: Path) -> None:
    cli = fresh(tmp_path)
    existing = cli.buyer("B-DB", actor="root-admin", name="Existing", country="DE")
    # Bundle order is deliberately not foreign-key order: the order
    # rows come first and only apply because staging follows the
    # registry order, resolving references to rows staged earlier.
    path = write_bundle(
        tmp_path / "bundle.json",
        {
            "purchase_orders": [
                order("PO-OK", "B-NEW", "ST-NEW"),
                # Its buyer is refused below, so the reference dangles.
                order("PO-ORPHAN", "B-BAD", "ST-NEW"),
            ],
            "buyers": [
                buyer("B-NEW", id=500),
                buyer("B-NEW", id=502),  # duplicate code inside the bundle
                buyer("B-DUPID", id=500),  # duplicate id inside the bundle
                buyer("B-DB", id=503),  # duplicate code against the database
                buyer("B-DBID", id=existing["id"]),  # duplicate id against the database
                buyer("B-BAD", id=504, currency="JPY"),  # coercion refusal
                buyer("B-UNK", id=505, nickname="x"),  # unknown-field refusal
            ],
            "styles": [style("ST-NEW", 501)],
            "actors": [
                {
                    "id": 506,
                    "code": "evil-admin",
                    "name": "Evil",
                    "role": "admin",
                    "status": "active",
                    "created_at": STAMP,
                },
                {
                    "id": 507,
                    "code": "viewer-one",
                    "name": "Viewer",
                    "role": "viewer",
                    "status": "active",
                    "created_at": STAMP,
                },
            ],
            "audit_log": [{"id": 1}, {"id": 2}],
            "mystery_table": [{"id": 1}],
        },
    )
    before = snapshot(cli)
    check = cli.negative("bundle check", path=str(path), actor="root-admin")
    # Rolled back in full: no staged row, audit entry or import record.
    assert snapshot(cli) == before
    assert check["simulated"] is True
    assert check["valid"] is False
    assert check["predicted_applied"] == 4
    assert check["predicted_refused"] == 11
    assert check["predicted_partial"] is True
    assert check["dq_violations"]["delta"] == 0
    assert check["dq_violations"]["by_kind"] == {}
    rows = check["predicted_rows"]
    assert len(rows) == 15
    assert {(row["table"], row["index"]) for row in rows if row["outcome"] == "applied"} == {
        ("actors", 1),
        ("buyers", 0),
        ("styles", 0),
        ("purchase_orders", 0),
    }
    codes = {
        (row["table"], row["index"]): row["code"] for row in rows if row["outcome"] == "refused"
    }
    assert codes[("actors", 0)] == "bundle_privileged_actor"
    assert codes[("buyers", 1)] == codes[("buyers", 2)] == "integrity_error"
    assert codes[("buyers", 3)] == codes[("buyers", 4)] == "integrity_error"
    assert codes[("purchase_orders", 1)] == "missing_reference"
    assert codes[("audit_log", 1)] == "bundle_audit_history"
    assert codes[("mystery_table", 0)] == "bundle_unknown_table"

    imported = cli.negative("bundle import", path=str(path), actor="root-admin")
    # The prediction is the import, entry for entry, and the import
    # stays partial: applied rows land beside the refusals.
    assert imported["applied"] == check["predicted_applied"]
    assert imported["refused"] == check["predicted_refused"]
    assert imported["refusal_rate_bp"] == check["predicted_refusal_rate_bp"]
    assert imported["refusals"] == check["predicted_refusals"]
    assert cli.ok("buyer show", key="B-NEW", actor="root-admin")["id"] == 500
    assert cli.ok("purchase-order show", key="PO-OK", actor="root-admin")["quantity"] == 10
    with sqlite3.connect(cli.db_path) as conn:
        assert conn.execute("SELECT applied, refused FROM bundle_imports").fetchall() == [(4, 11)]
        audits = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action = 'bundle.import'"
        ).fetchone()
    assert audits == (1,)


def test_check_reports_dq_delta_and_mirrors_import_exit(tmp_path: Path) -> None:
    cli = fresh(tmp_path)
    path = write_bundle(
        tmp_path / "bundle.json",
        {
            "buyers": [buyer("B-DQ", id=500)],
            "styles": [style("ST-DQ", 501)],
            # Ship before order: applies cleanly, breaks dq_ship_window.
            "purchase_orders": [
                order("PO-DQ", "B-DQ", "ST-DQ", ship_date="2026-01-01", id=502)
            ],
        },
    )
    before = snapshot(cli)
    check = cli.ok("bundle check", path=str(path), actor="root-admin")
    assert snapshot(cli) == before
    assert check["valid"] is True
    assert check["predicted_applied"] == 3
    assert check["predicted_refused"] == 0
    dq = check["dq_violations"]
    assert dq["after"] == dq["before"] + 1
    assert dq["delta"] == 1
    assert dq["by_kind"] == {"dq_ship_window": {"before": 0, "after": 1, "delta": 1}}

    imported = cli.ok("bundle import", path=str(path), actor="root-admin")
    assert imported["applied"] == 3
    failed = cli.negative(
        "pipeline run", kind="dq_ship_window", as_of="2026-05-01", actor="root-admin"
    )
    assert failed["summary"]["orders_ship_before_order"] == 1

    # Re-checking the landed bundle predicts the all-duplicate
    # re-import and a zero DQ delta, still writing nothing.
    landed = snapshot(cli)
    recheck = cli.negative("bundle check", path=str(path), actor="root-admin")
    assert snapshot(cli) == landed
    assert recheck["predicted_applied"] == 0
    assert recheck["predicted_refused"] == 3
    assert {row["code"] for row in recheck["predicted_refusals"]} == {"integrity_error"}
    assert recheck["dq_violations"]["delta"] == 0


def test_check_dq_delta_can_be_negative(tmp_path: Path) -> None:
    cli = fresh(tmp_path)
    cli.buyer("B-MX", actor="root-admin", name="Matrix", country="DE")
    cli.style("ST-MX", actor="root-admin")
    cli.purchase_order(
        "PO-MX", actor="root-admin", buyer_id="B-MX", style_id="ST-MX", quantity=100
    )
    cli.po_line(actor="root-admin", po_id="PO-MX", colour="navy", size="M", quantity=40)
    # The staged line completes the matrix: one violation fewer.
    path = write_bundle(
        tmp_path / "bundle.json",
        {"po_lines": [{"po_id": "PO-MX", "colour": "navy", "size": "L", "quantity": 60}]},
    )
    before = snapshot(cli)
    check = cli.ok("bundle check", path=str(path), actor="root-admin")
    assert snapshot(cli) == before
    assert check["predicted_applied"] == 1
    assert check["dq_violations"]["delta"] == -1
    assert check["dq_violations"]["by_kind"] == {
        "dq_matrix": {"before": 1, "after": 0, "delta": -1}
    }
    assert cli.ok("bundle import", path=str(path), actor="root-admin")["applied"] == 1
    clean = cli.ok("pipeline run", kind="dq_matrix", as_of="2026-05-01", actor="root-admin")
    assert clean["summary"]["assertion"] == "pass"
