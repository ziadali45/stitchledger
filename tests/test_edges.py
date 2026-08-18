"""Edge outcomes: transitions, filters, permissions and error shapes."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import PIPELINE_KINDS, Cli, refused_call

from stitchledger import dates as dt
from stitchledger import validate as v
from stitchledger.records import list_records
from stitchledger.specs import entity
from stitchledger.store import Session


def test_po_and_style_transition_paths(factory: Cli) -> None:
    factory.ok("style transition", key="ST-100", to="sampling")
    factory.ok("style transition", key="ST-100", to="approved")
    factory.ok("style transition", key="ST-100", to="production")
    po_and_refused = factory.refused("style transition", key="ST-100", to="development")
    assert po_and_refused["error"] == "bad_transition"
    assert po_and_refused["details"]["allowed"] == ["discontinued"]
    factory.ok("purchase-order transition", key="PO-1", to="in_production")
    factory.ok("purchase-order transition", key="PO-1", to="shipped")
    short = factory.refused("purchase-order close", key="PO-1")
    assert short["error"] == "shipment_short"
    assert short["details"] == {"ordered": 1000, "shipped": 0, "short": 1000}
    shown = factory.ok("purchase-order show", key="PO-1")
    assert shown["status"] == "shipped"
    po_and_refused = factory.refused("purchase-order transition", key="PO-1", to="confirmed")
    assert po_and_refused["details"]["allowed"] == ["closed"]


def test_update_reference_and_money_fields(factory: Cli) -> None:
    factory.buyer("B-02", name="Second Buyer")
    updated = factory.ok(
        "purchase-order update", key="PO-1", buyer_id="B-02", unit_price_cents="7.00"
    )
    assert updated["buyer_id"] == 2
    assert updated["unit_price_cents"] == 700
    assert updated["unit_price_amount"] == "7.00" and updated["currency"] == "USD"
    missing_ref = factory.refused("purchase-order update", key="PO-1", buyer_id="GHOST")
    assert missing_ref["error"] == "missing_reference"
    shown = factory.ok("purchase-order show", key="PO-1")
    assert shown["buyer_id"] == 2


def test_list_status_validation_and_search(factory: Cli) -> None:
    list_status_code, _, stderr = factory.text("buyer list", status="bogus-status", actor=None)
    assert list_status_code == 2  # argparse choices refuse before the handler
    assert "invalid choice" in stderr
    found = factory.ok("style list", search="Crew")
    assert found["total"] == 1
    assert found["rows"][0]["code"] == "ST-100"
    none = factory.ok("style list", search="denim")
    assert none["total"] == 0
    by_status = factory.ok("purchase-order list", status="confirmed")
    assert by_status["total"] == 1
    # Status-less entities refuse a status filter instead of ignoring it.
    statusless_code, _, _ = factory.text("po-line list", status="confirmed", actor=None)
    assert statusless_code == 2
    with Session.connect(factory.db_path) as session:
        error = refused_call(list_records, session, entity("po-line"), status="confirmed")
    assert error.code == "no_status"
    assert error.exit_code == 2
    empty_status = factory.ok("purchase-order list", status="cancelled")
    assert empty_status["total"] == 0


def test_actor_update_and_suspension(factory: Cli) -> None:
    factory.create("actor", "sam", name="Sam", role="operator")
    promoted = factory.ok("actor update", key="sam", role="supervisor")
    assert promoted["role"] == "supervisor"
    actor_update_code, _, stderr = factory.text("actor update", key="sam", role="overlord")
    assert actor_update_code == 2
    assert "invalid choice" in stderr
    factory.ok("actor transition", key="sam", to="suspended")
    denied = factory.refused("buyer list", actor="sam")
    assert denied["error"] == "actor_suspended"
    factory.ok("actor transition", key="sam", to="active")
    assert factory.ok("buyer list", actor="sam")["total"] == 1


def test_settings_permission_and_unknown_key(cli: Cli) -> None:
    cli.create("actor", "vera", name="Vera", role="viewer")
    denied = cli.refused("settings set", key="factory_name", value="Nope", actor="vera")
    assert denied["error"] == "permission_denied"
    # Settings read admin-only, like the write: tuning thresholds
    # are not viewer reading matter.
    denied_get = cli.refused("settings get", key="factory_name", actor="vera")
    assert denied_get["error"] == "permission_denied"
    bad_key = cli.refused("settings set", key="bad key!", value="x", expect=2)
    assert bad_key["error"] == "bad_code"


def test_audit_filters_and_limit(factory: Cli) -> None:
    all_rows = factory.ok("audit list", limit=500)
    assert all_rows["total"] >= 10
    creates = factory.ok("audit list", entity="buyers", limit=500)
    assert creates["rows"]
    assert all(row["entity"] == "buyers" for row in creates["rows"])
    nobody = factory.ok("audit list", actor_filter="nobody", limit=500)
    assert nobody["total"] == 0
    bad_limit = factory.refused("audit list", limit=501, expect=2)
    assert bad_limit["error"] == "out_of_range"


def test_pipeline_kinds_and_unknown(factory: Cli) -> None:
    for kind in PIPELINE_KINDS:
        run = factory.ok("pipeline run", kind=kind, as_of="2026-02-01")
        assert run["kind"] == kind
        assert run["status"] == "completed"
        assert run["summary"]["as_of"] == "2026-02-01"
    health = factory.ok("pipeline health")
    assert health["never_run"] == []
    assert {row["kind"] for row in health["kinds"]} == set(PIPELINE_KINDS)
    pipeline_kinds_code, _, _ = factory.text("pipeline run", kind="bogus", actor=None)
    assert pipeline_kinds_code == 2


def test_backup_overwrite_and_restore_keeps_audit(factory: Cli, tmp_path: Path) -> None:
    backup = tmp_path / "factory-backup.db"
    first = factory.ok("backup create", path=str(backup))
    assert first["bytes"] > 0
    factory.buyer("B-77", name="After Backup")
    second = factory.ok("backup create", path=str(backup))
    assert second["bytes"] >= first["bytes"]
    factory.ok("backup restore", path=str(backup))
    assert factory.ok("buyer show", key="B-77")["name"] == "After Backup"
    audit = factory.ok("audit list", entity="buyers", limit=500)
    assert audit["total"] >= 2


def test_text_and_json_error_shapes(factory: Cli) -> None:
    text_and_code, text, stderr = factory.text("buyer show", key="GHOST")
    assert text_and_code == 1
    assert "not_found" in stderr or "not_found" in text
    text_and_code, text_and_payload, stderr = factory.run("buyer show", key="GHOST")
    assert text_and_code == 1
    assert text_and_payload["error"] == "not_found"
    assert '"error": "not_found"' in stderr


def test_calc_list_group_filter_and_params(cli: Cli) -> None:
    finance = cli.ok("calc list", group="finance", actor=None)
    assert finance["total"] == len(finance["rows"])
    assert all(row["group"] == "finance" for row in finance["rows"])
    assert all(row["params"] for row in finance["rows"])
    calc_list_result = cli.ok(
        "calc run", name="margin", params="price_cents=1000, cost_cents=250", actor=None
    )
    assert calc_list_result["margin_pct"] == "75.00"
    malformed = cli.refused("calc run", name="margin", params="price_cents", actor=None, expect=2)
    assert malformed["error"] == "bad_param"


def test_validate_remaining_branches() -> None:
    assert v.require_text("  padded  ", "name") == "padded"
    assert v.optional_text("", "name") == ""
    assert v.parse_int("0007", "n") == 7
    refused_call(v.parse_int, "7.0", "n")
    refused_call(v.require_code, "x" * 65)
    assert v.money_range("0.01", "amount") == 1
    refused_call(v.money_range, "-1.00", "amount")
    assert v.bp_range(0, "bp") == 0
    assert v.bp_range(10000, "bp") == 10000
    refused_call(v.decimal_range, "1000001", "m", "0", "1000000")
    assert str(v.quantize(v.decimal_range("1.005", "m", "0", "10"))) == "1.01"


def test_dates_remaining_branches() -> None:
    from datetime import date

    assert dt.add_business_days(date(2026, 1, 9), 3) == date(2026, 1, 14)
    assert dt.business_days_between(date(2026, 1, 9), date(2026, 1, 9)) == 0
    assert dt.week_start(date(2026, 1, 11)) == date(2026, 1, 5)
    assert dt.parse_weekend("mon,mon") == frozenset({0})
    refused_call(dt.parse_weekend, "mon,tue,wed,thu,fri,sat,sun")
    friday_saturday = dt.parse_weekend("fri,sat")
    assert dt.is_business_day(date(2026, 1, 11), friday_saturday)  # Sunday works
    assert not dt.is_business_day(date(2026, 1, 9), friday_saturday)


def test_date_windows_zero_opt_in_and_strict_parsers(factory: Cli) -> None:
    """Date windows, zero opt-in, hour range and strict parsers.

    An end date before its start refuses on create and on update;
    zero money/decimal refuses unless the field opts in (a stated
    zero default or the 0z marker); hour is 0..23; compact/week
    dates and unbounded digit strings refuse typed, never bare.
    """
    bad_po = factory.refused_create(
        "purchase-order", code="PO-BAD", quantity=10, unit_price_cents="1.00",
        order_date="2026-04-02", ship_date="2026-04-01",
    )
    assert bad_po["error"] == "date_window" and bad_po["details"]["field"] == "ship_date"
    bad_update = factory.refused(
        "purchase-order update", key="PO-1", ship_date="2026-01-01"
    )
    assert bad_update["error"] == "date_window"
    bad_invoice = factory.refused_create(
        "invoice", code="INV-BAD", amount_cents="1.00",
        issued_date="2026-05-01", due_date="2026-04-01",
    )
    assert bad_invoice["error"] == "date_window"
    zero_invoice = factory.refused_create(
        "invoice", code="INV-ZERO", amount_cents="0.00",
        issued_date="2026-04-01", due_date="2026-05-01", expect=2,
    )
    assert zero_invoice["error"] == "out_of_range"
    zero_smv = factory.refused_create("style", code="ST-ZERO", name="Zero", smv_minutes="0",
                                      expect=2)
    assert zero_smv["error"] == "out_of_range"
    # Stated zero defaults and the 0z marker are the opt-ins.
    style = factory.style("ST-FREE", name="Free", target_cost_cents="0.00")
    assert style["target_cost_cents"] == 0
    factory.utility_meter()
    reading = factory.meter_reading("MR-ZERO", value="0")
    assert reading["value"] == "0" and reading["consumption"] == "0"
    late_hour = factory.refused_create("production-entry", hour=24, expect=2)
    assert late_hour["error"] == "out_of_range"
    entry = factory.production_entry(hour=23)
    assert entry["hour"] == 23
    compact = factory.unusable("report", "run", "--name", "orders-by-status",
                               "--as-of", "20260331")
    assert isinstance(compact, dict) and compact["error"] == "bad_date"
    week = factory.unusable("report", "run", "--name", "orders-by-status",
                            "--as-of", "2026-W14-2")
    assert isinstance(week, dict) and week["error"] == "bad_date"
    huge = factory.unusable("buyer", "list", "--limit", "9" * 30)
    assert isinstance(huge, dict) and huge["error"] == "bad_integer"
