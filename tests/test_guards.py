"""Guarded fields/transitions: domain verdicts cannot be written generically.

Each case is a bypass that must stay closed: setting an inspection result,
an invoice paid amount or inspected metres through generic create/update,
or reaching a domain-owned status through generic transition.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conftest import Cli


@pytest.mark.parametrize(
    ("command", "fields"),
    [
        ("inspection update", {"key": "INS-1", "result": "accept"}),
        ("inspection update", {"key": "INS-1", "accept_no": 99}),
        ("invoice update", {"key": "INV-1", "paid_cents": "10.00"}),
        (
            "invoice create",
            {
                "code": "INV-2",
                "buyer_id": "B-01",
                "po_id": "PO-1",
                "amount_cents": "10.00",
                "issued_date": "2026-04-01",
                "due_date": "2026-05-01",
                "paid_cents": "10.00",
            },
        ),
        ("fabric-roll update", {"key": "R-1", "inspected_m": "1500"}),
        ("fabric-roll update", {"key": "R-1", "points": 0}),
        ("reservation update", {"key": "RSV-1", "metres": "1"}),
        ("buyer create", {"code": "B-9", "name": "X", "status": "closed"}),
        ("invoice transition", {"key": "INV-1", "to": "paid"}),
        ("invoice transition", {"key": "INV-1", "to": "part_paid"}),
        ("fabric-roll transition", {"key": "R-1", "to": "inspected"}),
        ("fabric-roll transition", {"key": "R-1", "to": "reserved"}),
        ("inspection transition", {"key": "INS-1", "to": "closed"}),
        ("reservation transition", {"key": "RSV-1", "to": "issued"}),
    ],
)
def test_guarded_surface_is_not_offered(
    factory: Cli, command: str, fields: dict[str, object]
) -> None:
    # The argument/choice does not exist on the generic surface at all:
    # usage error (exit 2), never a silent write.
    code, _, stderr = factory.text(command, **fields)
    assert code == 2
    assert "unrecognized arguments" in stderr or "invalid choice" in stderr


def test_domain_paths_still_set_guarded_values(factory: Cli) -> None:
    factory.ok("inspection create", code="INS-1", po_id="PO-1", kind="final", lot_size=1000)
    closed = factory.ok(
        "inspection result",
        key="INS-1",
        defects_found=0,
        inspector="Nadia",
        inspected_date="2026-03-28",
    )
    assert closed["result"] == "accept"
    assert closed["status"] == "closed"
    factory.ok(
        "invoice create",
        code="INV-1",
        buyer_id="B-01",
        po_id="PO-1",
        amount_cents="100.00",
        issued_date="2026-04-01",
        due_date="2026-05-01",
    )
    paid = factory.ok("invoice pay", key="INV-1", amount="100.00")
    assert paid["status"] == "paid"
    assert paid["paid_cents"] == 10000


def test_database_error_is_typed_envelope_not_traceback(tmp_path: Path) -> None:
    # A directory where the database file should be forces sqlite3 to
    # raise OperationalError at connect time.
    broken = Cli(tmp_path)
    code, payload, stderr = broken.run("health")
    assert code == 2
    assert isinstance(payload, dict)
    assert payload["error"] == "db_error"
    assert "Traceback" not in stderr
