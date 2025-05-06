"""Fabric GSM variance board: weight spread across rolls of one fabric.

Shade fragmentation names lots too small to sew together; GSM
variance names fabric whose weight wanders roll to roll, which
moves consumption, cost and hand-feel inside one order. Spread
against the mean, by fabric and supplier, is the audit figure.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def gsm_variance_board(session: Session, *, as_of: date) -> BoardResult:
    """GSM mean, spread and spread share by fabric and supplier.

    Rejected and exhausted rolls no longer sew anything and stay
    out; a spread over five percent of the mean is named wandering
    rather than left for the cutting room to discover.
    """
    gsm_rows = session.fetchall(
        "SELECT fabric_code, supplier, COUNT(*) AS rolls,"
        " MIN(gsm) AS min_gsm, MAX(gsm) AS max_gsm,"
        " CAST(AVG(gsm) AS INTEGER) AS mean_gsm,"
        " dec_round(dec_sum(length_m), 1) AS length_m"
        " FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted')"
        " GROUP BY fabric_code, supplier ORDER BY fabric_code, supplier",
        (),
    )
    gsm_entries: list[Payload] = []
    wandering = 0
    for gsm_row in gsm_rows:
        min_gsm = row_int(gsm_row, "min_gsm")
        max_gsm = row_int(gsm_row, "max_gsm")
        mean_gsm = row_int(gsm_row, "mean_gsm")
        spread_pct = v.quantize(Decimal(max_gsm - min_gsm) * 100 / mean_gsm) if mean_gsm else None
        state = "wandering" if spread_pct is not None and Decimal(spread_pct) > 5 else "steady"
        wandering += state == "wandering"
        gsm_entries.append(
            {
                "fabric_code": row_text(gsm_row, "fabric_code"),
                "supplier": row_text(gsm_row, "supplier"),
                "rolls": row_int(gsm_row, "rolls"),
                "min_gsm": min_gsm,
                "max_gsm": max_gsm,
                "mean_gsm": mean_gsm,
                "spread_pct": spread_pct,
                "length_m": str(gsm_row["length_m"]),
                "state": state,
            }
        )
    return board_payload(
        as_of,
        gsm_entries,
        "gsm_wandering" if wandering else "gsm_steady",
        fabric_suppliers=len(gsm_entries),
        wandering=wandering,
    )
