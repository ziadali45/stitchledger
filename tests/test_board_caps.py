"""Board emitted-row cap and prior materialisation outcomes.

The cap bounds emitted output, not fetch memory: verdicts and
counts are computed over the whole book, and the payload states
total/returned/truncated so a capped page is never a silent cut.
"""

from __future__ import annotations

import sqlite3

import pytest
from tests.conftest import Cli, certificate, refused_call, second_order

from stitchledger import board_helpers
from stitchledger.board_helpers import BOARD_ROW_CAP, _cap_rows, _shape_entries


def _entries(count: int) -> list[dict[str, object]]:
    return [{"n": index} for index in range(count)]


def test_cap_default_page_states_the_cut() -> None:
    page, stated = _cap_rows(_entries(BOARD_ROW_CAP + 1))
    assert len(page) == BOARD_ROW_CAP == 500
    assert stated == {"total": 501, "returned": 500, "truncated": True}


def test_cap_explicit_limit_below_cap_is_honoured() -> None:
    page, stated = _cap_rows(_entries(5), limit=2)
    assert [row["n"] for row in page] == [0, 1]
    assert stated == {"total": 5, "returned": 2, "truncated": True}


def test_cap_limit_above_cap_is_clamped_with_truncation_stated() -> None:
    page, stated = _cap_rows(_entries(700), limit=600)
    assert len(page) == 500
    assert stated == {"total": 700, "returned": 500, "truncated": True}
    # A clamped limit over a book that fits truncates nothing, and
    # the flag says so rather than claiming a cut that did not happen.
    page, stated = _cap_rows(_entries(3), limit=600)
    assert len(page) == 3
    assert stated == {"total": 3, "returned": 3, "truncated": False}


def test_cap_under_the_cap_is_not_truncated() -> None:
    page, stated = _cap_rows(_entries(2))
    assert len(page) == 2
    assert stated == {"total": 2, "returned": 2, "truncated": False}


def test_cap_refuses_a_non_positive_limit() -> None:
    error = refused_call(_cap_rows, _entries(1), 0)
    assert error.code == "bad_board_row"


def test_board_page_is_capped_but_verdict_and_counts_are_whole_book(
    factory: Cli,
) -> None:
    # Bulk-seed past the cap directly; the board itself is read
    # through the real CLI. The expired certificate sorts last by
    # expiry, so it falls off the emitted page: the verdict and
    # the expired count must still see it.
    with sqlite3.connect(factory.db_path) as conn:
        conn.executemany(
            "INSERT INTO certificates"
            " (code, kind, issuer, scope, issued_date, expiry_date, status, created_at)"
            " VALUES (?, 'quality_system', 'Example Audits', '',"
            " '2025-01-01', '2027-01-01', 'valid', '2026-01-01')",
            [(f"CERT-{index:04d}",) for index in range(501)],
        )
        conn.execute(
            "INSERT INTO certificates"
            " (code, kind, issuer, scope, issued_date, expiry_date, status, created_at)"
            " VALUES ('CERT-LAPSED', 'quality_system', 'Example Audits', '',"
            " '2025-01-01', '2028-01-01', 'expired', '2026-01-01')"
        )
    board = factory.refused("certificate expiry", as_of="2026-03-20")
    assert board["total"] == 502
    assert board["returned"] == 500
    assert board["truncated"] is True
    assert len(board["rows"]) == 500
    assert "CERT-LAPSED" not in {row["code"] for row in board["rows"]}
    assert board["expired"] == 1
    assert board["verdict"] == "expired_present"


def test_board_under_the_cap_states_no_truncation(factory: Cli) -> None:
    certificate(factory, "CERT-1", "social_audit", "2027-01-01")
    board = factory.ok("certificate expiry", as_of="2026-03-20")
    assert board["total"] == 1
    assert board["returned"] == 1
    assert board["truncated"] is False
    assert len(board["rows"]) == 1


def test_existing_limit_argument_is_honoured_and_clamped(factory: Cli) -> None:
    second_order(factory)
    factory.purchase_order("PO-3", quantity=250, ship_date="2026-05-01")
    page = factory.ok("planning order-board", as_of="2026-03-20", limit=2)
    assert page["returned"] == 2
    assert len(page["rows"]) == 2
    # Above the cap the limit clamps instead of refusing, and the
    # truncation flag is stated either way.
    clamped = factory.ok("planning order-board", as_of="2026-03-20", limit=600)
    assert clamped["returned"] == 3
    assert clamped["total"] == 3
    assert clamped["truncated"] is False
    assert len(clamped["rows"]) == 3


def test_prior_is_absent_when_no_field_names_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_envs: list[dict[str, object]] = []
    real_model_expr = board_helpers.model_expr

    def recording_model_expr(expr: str, env: dict[str, object]) -> object:
        seen_envs.append(env)
        return real_model_expr(expr, env)

    monkeypatch.setattr(board_helpers, "model_expr", recording_model_expr)
    entries, _intermediates = _shape_entries(
        [{"n": 1}, {"n": 2}], [("n", "n")], {}, None, {}
    )
    assert entries == [{"n": 1}, {"n": 2}]
    assert seen_envs
    assert all("prior" not in env for env in seen_envs)


def test_prior_carries_shaped_intermediates_when_named() -> None:
    entries, _intermediates = _shape_entries(
        [{"n": 3}, {"n": 4}],
        [("_n", "n"), ("cumulative", "sum([item['_n'] for item in prior]) + n")],
        {},
        None,
        {},
    )
    assert entries == [{"cumulative": 3}, {"cumulative": 7}]


def test_dispatch_sequence_prior_still_sequences(factory: Cli) -> None:
    # The one board whose fields name prior, through the real CLI:
    # position and cumulative minutes are cumulative over prior rows.
    factory.purchase_order("PO-2", quantity=2000, ship_date="2026-04-08")
    sequence = factory.ok("planning dispatch-sequence", as_of="2026-03-30")
    first, second = sequence["rows"]
    assert first["position"] == 1
    assert second["position"] == 2
    assert second["cumulative_minutes"] == "37500.00"
    assert sequence["total"] == 2
    assert sequence["returned"] == 2
    assert sequence["truncated"] is False
