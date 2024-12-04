"""Compact field-spec grammar: every kind parses to the declared field."""

from __future__ import annotations

import pytest

from stitchledger.spec_types import Entity, Field


def test_text_and_code_tokens() -> None:
    fields = Field.parse_all("code name country? reason?:text=late+delivery+penalty unit?:text=%")
    assert fields[0] == Field.code()
    assert fields[1].required and fields[1].kind == "text"
    assert not fields[2].required and fields[2].default == ""
    assert fields[3].default == "late delivery penalty"
    assert fields[4].default == "%"


def test_numeric_tokens() -> None:
    fields = Field.parse_all(
        "qty:pos terms:pos=30 seq:int defects:nonneg=0 price:cents "
        "paid:cents=0 rate:bp=300 smv:decimal=0..600 ratio:decimal=1..50 "
        "inspected?:decimal=0..100000"
    )
    by_name = {field.name: field for field in fields}
    assert by_name["qty"].kind == "pos_int" and by_name["qty"].required
    assert by_name["terms"].default == 30 and not by_name["terms"].required
    assert by_name["seq"].kind == "int"
    assert by_name["defects"].kind == "nonneg_int"
    assert by_name["price"].kind == "cents" and by_name["price"].required
    assert by_name["paid"].default == "0"
    assert by_name["rate"].kind == "bp" and by_name["rate"].default == 300
    assert (by_name["smv"].low, by_name["smv"].high) == ("0", "600")
    assert (by_name["ratio"].low, by_name["ratio"].high) == ("1", "50")
    assert not by_name["inspected"].required
    assert by_name["inspected"].default == "0"
    assert by_name["inspected"].high == "100000"


def test_choice_ref_date_email_tokens() -> None:
    fields = Field.parse_all(
        "kind:choice=proto/fit/pp@fit status:status=sent/approved "
        "po_id:ref=purchase_orders style_id?:ref=styles "
        "sent:date closed?:date contact?:email"
    )
    by_name = {field.name: field for field in fields}
    assert by_name["kind"].choices == ("proto", "fit", "pp")
    assert by_name["kind"].default == "fit"
    assert by_name["status"].default == "sent"
    assert by_name["po_id"].ref == "purchase_orders" and by_name["po_id"].required
    assert not by_name["style_id"].required
    assert by_name["sent"].kind == "date" and by_name["sent"].required
    assert not by_name["closed"].required and by_name["closed"].default == ""
    assert by_name["contact"].kind == "email"


def test_unknown_kind_refused() -> None:
    with pytest.raises(ValueError, match="unknown field kind"):
        Field.parse("thing:wat")


def test_entity_accepts_spec_string() -> None:
    entity = Entity("widget", "widgets", "code name status:status=on/off")
    assert entity.field_names == ("code", "name", "status")
    assert entity.statuses == ("on", "off")
    assert entity.has_code


def test_optional_numeric_fields_are_not_required() -> None:
    fields = {f.name: f for f in Field.parse_all("qty?:pos price?:cents seq?:int")}
    assert fields["qty"].required is False
    assert fields["qty"].default is None
    assert fields["price"].required is False
    assert fields["price"].default is None
    assert fields["seq"].required is False
    required = {f.name: f for f in Field.parse_all("qty:pos price:cents seq:int")}
    assert all(f.required for f in required.values())


def test_entity_row_grammar_parses_transitions_and_options() -> None:
    from stitchledger.spec_parse import entities

    (widget,) = entities(
        "widget | code name paid_cents:cents=0 status:status=open/paid/void | "
        "open>paid,void paid> void> | create=finance guarded=paid_cents guarded_to=paid"
    )
    assert widget.table == "widgets"
    assert widget.transitions == {"open": ("paid", "void"), "paid": (), "void": ()}
    assert widget.create_permission == "finance"
    assert widget.guarded_fields == ("paid_cents",)
    assert widget.guarded_transitions == ("paid",)
    (entity_row_entry,) = entities("stock-entry | code qty:pos | | status=none created=no")
    assert entity_row_entry.table == "stock_entries"
    assert entity_row_entry.status_field == "" and entity_row_entry.has_created_at is False
    (batch,) = entities("label-batch | code status:status=issued/applied | issued>applied applied>")
    assert batch.table == "label_batches"
    (stock,) = entities("trim-stock | code | | table=trim_stock status=none")
    assert stock.table == "trim_stock"


def test_entity_row_grammar_refuses_malformed_rows() -> None:
    from stitchledger.spec_parse import entities

    for declared in (
        "widget",
        "widget | code status:status=open/paid | open>paid",
        "widget | code status:status=open/paid | open>gone paid>",
        "widget | code status:status=open/paid | open>paid paid> | bogus=1",
        "widget | code status:status=open/paid | open>paid paid> | create=nobody",
        "widget | code status:status=open/paid | open>paid paid> | guarded=missing",
        "widget | code | open>paid | status=none",
        "widget | code status:status=open/paid | open>paid open>paid paid>",
    ):
        with pytest.raises(ValueError):
            entities(declared)
    with pytest.raises(ValueError, match="duplicate"):
        entities("widget | code | | status=none", "widget | code | | status=none")
