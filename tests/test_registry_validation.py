"""Declared-row typos refuse at registration, not first call."""

from __future__ import annotations

import pytest

from stitchledger.boards import board, board_row
from stitchledger.engine import grouped, model_rows
from stitchledger.errors import StitchError

GOOD_ROW = (
    "probe-row|pieces:i rate|count:positive_int:pieces,rate:positive:rate|"
    "total=count * rate|big small total > 10|total_pieces=total|Probe row."
)


def test_valid_declared_row_registers() -> None:
    calcs = model_rows("planning", GOOD_ROW)
    assert [calc.name for calc in calcs] == ["probe-row"]


@pytest.mark.parametrize(
    "row",
    [
        # Unknown name in a derived expression (typo of rate).
        GOOD_ROW.replace("total=count * rate", "total=count * raet"),
        # Unknown helper call.
        GOOD_ROW.replace("total=count * rate", "total=quantise(count * rate)"),
        # Binary-float helper is outside the grammar.
        GOOD_ROW.replace("total=count * rate", "total=float(count) * rate"),
        # Read of an undeclared parameter.
        GOOD_ROW.replace("rate:positive:rate", "rate:positive:raet"),
        # Read through an accessor that does not exist.
        GOOD_ROW.replace("rate:positive:rate", "rate:positve:rate"),
        # Guard with a malformed exit segment.
        GOOD_ROW.replace("total=count * rate", "!9:out_of_range:nope::count <= 0;total=count"),
        # Field repeated.
        GOOD_ROW.replace("total_pieces=total", "total_pieces=total;total_pieces=total"),
        # Missing summary segment.
        GOOD_ROW.rsplit("|", 1)[0],
        # Name not kebab-case.
        GOOD_ROW.replace("probe-row", "probe_row"),
    ],
)
def test_declared_row_typo_refuses_at_registration(row: str) -> None:
    with pytest.raises(StitchError) as caught:
        model_rows("planning", row)
    assert caught.value.code == "bad_model_row"
    assert caught.value.exit_code == 2


def test_duplicate_parameter_refuses_at_registration() -> None:
    registrar = grouped("planning")

    with pytest.raises(StitchError) as caught:

        @registrar("pieces:i pieces:i")
        def duplicate_probe(values: object) -> dict[str, object]:
            """Duplicate parameter probe."""
            return {}

    assert caught.value.code == "bad_model_row"


def test_board_helper_typo_refuses_at_declaration() -> None:
    with pytest.raises(StitchError) as caught:

        @board(
            "SELECT code, qty FROM probe",
            "code;share=pct_off(qty, total_qty)",
            "'ok'",
        )
        def probe_board(session: object, *, as_of: object) -> None:
            """Probe board."""

    assert caught.value.code == "bad_board_row"
    assert caught.value.exit_code == 2


def test_board_field_repeat_refuses_at_declaration() -> None:
    with pytest.raises(StitchError) as caught:

        @board("SELECT code FROM probe", "code;code", "'ok'")
        def repeated_board(session: object, *, as_of: object) -> None:
            """Repeated field board."""

    assert caught.value.code == "bad_board_row"


@pytest.mark.parametrize(
    ("board_params", "derive"),
    [
        # Unknown parameter kind.
        ("days:integer=30:1..90", ""),
        # Repeated parameter.
        ("days:int=30:1..90; days:int=7:1..30", ""),
        # Range on a text parameter.
        ("label:str=x:1..9", ""),
        # Derive typo: unknown parameter name.
        ("days:int=30:1..90", "window_modifier=day_modifier(dayz, '-')"),
        # Derive typo: unknown helper.
        ("days:int=30:1..90", "window_modifier=day_modifer(days, '-')"),
    ],
)
def test_board_row_parameter_typo_refuses_at_declaration(
    board_params: str, derive: str
) -> None:
    with pytest.raises(StitchError) as caught:
        board_row(
            "probe_board",
            "SELECT code FROM probe",
            "code",
            "'ok'",
            board_params=board_params,
            derive=derive,
        )
    assert caught.value.code == "bad_board_row"
    assert caught.value.exit_code == 2
