"""AQL pass-rate board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, close, open_final


def test_aql_pass_rate_accepted_final(factory: Cli) -> None:
    open_final(factory, "INS-F")
    close(factory, "INS-F", 0)
    board = factory.ok("quality aql-pass-rate", as_of="2026-03-20")
    assert board["verdict"] == "aql_passing"
    (row,) = board["rows"]
    assert row["accept_pct"] == "100.00"


def test_aql_pass_rate_rejected_final(factory: Cli) -> None:
    open_final(factory, "INS-F")
    close(factory, "INS-F", 20)
    board = factory.negative("quality aql-pass-rate", as_of="2026-03-20")
    assert board["verdict"] == "aql_failing"
    (row,) = board["rows"]
    assert row["rejected"] == 1
    assert row["state"] == "failing"
