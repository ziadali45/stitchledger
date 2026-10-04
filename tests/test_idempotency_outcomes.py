"""Idempotency over negative-but-mutating outcomes.

A handler that returns a payload has answered, whatever its exit
code: bundle partial imports and failed data-quality assertions
commit rows, so their keys complete and replay the stored answer
instead of applying the work a second time. Only an exception
before any commit releases the reservation for a corrected retry.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from tests.conftest import Cli

from stitchledger.cli import dispatch
from stitchledger.command_types import Command, Context
from stitchledger.errors import refuse
from stitchledger.render import Payload


def _count(cli: Cli, table: str) -> int:
    with sqlite3.connect(cli.db_path) as conn:
        row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()  # noqa: S608
    return int(row[0])


def test_failed_dq_run_replays_instead_of_rerunning(factory: Cli) -> None:
    factory.po_line(colour="black", size="XL", quantity=400)
    first = factory.negative(
        "pipeline run", kind="dq_matrix", as_of="2026-03-20", idempotency_key="dq-1"
    )
    replay = factory.negative(
        "pipeline run", kind="dq_matrix", as_of="2026-03-20", idempotency_key="dq-1"
    )
    assert first["summary"]["assertion"] == "fail"
    assert replay["idempotent_replay"] is True
    assert replay["run_id"] == first["run_id"]
    assert _count(factory, "pipeline_runs") == 1


def test_partial_bundle_import_replays_without_reapplying(factory: Cli, tmp_path: Path) -> None:
    path = tmp_path / "partial.json"
    factory.ok("bundle export", path=str(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    buyer = dict(data["tables"]["buyers"][0])
    clash = {**buyer, "code": "B-99"}
    fresh_buyer = {**buyer, "code": "B-77", "id": 77}
    data["tables"] = {"buyers": [fresh_buyer, clash]}
    stamp = hashlib.sha256(
        json.dumps(data["tables"], sort_keys=True, default=str).encode()
    ).hexdigest()
    data["stamp"] = stamp
    path.write_text(json.dumps(data), encoding="utf-8")
    first = factory.negative("bundle import", path=str(path), idempotency_key="bundle-1")
    replay = factory.negative("bundle import", path=str(path), idempotency_key="bundle-1")
    assert first["partial"] is True
    assert first["applied"] == 1
    assert replay["idempotent_replay"] is True
    assert replay["import_id"] == first["import_id"]
    assert _count(factory, "bundle_imports") == 1
    assert factory.ok("buyer list")["total"] == 2


def test_post_commit_exception_keeps_reservation_pending(cli: Cli) -> None:
    def commit_then_refuse(ctx: Context, values: dict[str, object]) -> Payload:
        ctx.db().insert(
            "buyers",
            {
                "code": "B-POST",
                "name": "Committed",
                "country": "",
                "currency": "USD",
                "contact_email": "",
                "payment_terms_days": 30,
                "status": "active",
                "created_at": "2026-03-20T00:00:00Z",
            },
            action="buyer.create",
        )
        refuse("after_commit", "the write landed before this refusal")

    commands = [Command(("probe",), commit_then_refuse, permission="write", mutation=True)]
    argv = ["--db", str(cli.db_path), "--json", "probe", "--actor", "amina"]
    assert dispatch(commands, [*argv, "--idempotency-key", "probe-1"]) == 1
    assert cli.ok("buyer show", key="B-POST")["code"] == "B-POST"
    # The reservation was not released, so the same key cannot apply
    # the committed write again; it refuses as pending instead.
    assert dispatch(commands, [*argv, "--idempotency-key", "probe-1"]) == 1
    assert cli.ok("buyer list")["total"] == 1


def test_finance_quality_binders_default_to_mutation() -> None:
    from stitchledger.cli import all_commands

    by_name = {command.name: command for command in all_commands()}
    writes = ("inspection result", "audit-finding close", "invoice pay", "penalty accrue")
    reads = ("invoice ageing", "quality cost", "finance cash-forecast", "defect pareto")
    assert all(by_name[name].mutation for name in writes)
    assert not any(by_name[name].mutation for name in reads)


def test_inspection_result_accepts_idempotency_key(factory: Cli) -> None:
    factory.inspection("INS-IDEM")
    result_args = {
        "key": "INS-IDEM",
        "defects_found": 1,
        "inspector": "Nadia",
        "inspected_date": "2026-03-28",
        "idempotency_key": "insp-1",
    }
    first = factory.ok("inspection result", **result_args)
    replay = factory.ok("inspection result", **result_args)
    assert replay["idempotent_replay"] is True
    assert replay["result"] == first["result"]
