"""Fabric test verdicts, shade-lot allocation and remnant reuse.

A fabric test verdict is derived from kind, result and limit in one
place: shrinkage/formaldehyde/ph-style ceilings pass at or below the
limit, colourfastness grades pass at or above it. Shade allocation
plans which inspected rolls cover a requirement without mixing shade
lots inside one allocation unless the caller explicitly allows it, and
never plans more than each roll's free inspected metres.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_fabric import roll_position
from stitchledger.domain_remnants import remnant_stock, return_remnant, shade_risk
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int

# Kinds where a higher result is better (grade scales); the rest are
# ceilings where lower is better.
HIGHER_IS_BETTER = frozenset({"colourfastness"})


@dataclass(frozen=True)
class _Candidate:
    roll: str
    shade_lot: str
    free_m: Decimal


def test_verdict(kind: str, result: Decimal, limit: Decimal) -> str:
    if kind in HIGHER_IS_BETTER:
        return "pass" if result >= limit else "fail"
    if kind == "ph":
        # pH is a band around neutral: limit is the allowed deviation.
        return "pass" if abs(result - Decimal("7")) <= limit else "fail"
    return "pass" if abs(result) <= limit else "fail"


def close_fabric_test(session: Session, key: object, *, actor: str) -> Payload:
    """Close an open fabric test with its derived verdict, atomically."""
    with session.transaction():
        test = get_record(session, entity("fabric-test"), key)
        if test["status"] != "open":
            raise refused("bad_transition", f"fabric-test is {test['status']}, only open closes")
        close_fabric_verdict = test_verdict(
            str(test["kind"]), row_decimal(test, "result_value"), row_decimal(test, "limit_value")
        )
        session.update(
            "fabric_tests",
            row_int(test, "id"),
            {"verdict": close_fabric_verdict, "status": "closed"},
            action="fabric-test.verdict",
            expect={"status": "open"},
        )
        result = get_record(session, entity("fabric-test"), row_int(test, "id"))
        result["roll"] = get_record(session, entity("fabric-roll"), row_int(test, "roll_id"))[
            "code"
        ]
        return result


def roll_test_summary(session: Session, roll_id: int) -> Payload:
    """Latest closed verdict per test kind for one roll, plus failures."""
    roll = get_record(session, entity("fabric-roll"), roll_id)
    roll_test_rows = session.fetchall(
        "SELECT kind, verdict, result_value, limit_value, unit FROM fabric_tests"
        " WHERE roll_id = ? AND status = 'closed' ORDER BY id",
        (roll_id,),
    )
    latest: dict[str, dict[str, object]] = {}
    for row in roll_test_rows:
        latest[str(row["kind"])] = row
    failures = sorted(kind for kind, row in latest.items() if row["verdict"] == "fail")
    return {
        "roll": roll["code"],
        "kinds_tested": sorted(latest),
        "latest": [latest[kind] for kind in sorted(latest)],
        "failures": failures,
        "verdict": "fail" if failures else "pass" if latest else "untested",
    }


def shade_allocation(
    session: Session,
    *,
    fabric_code: str,
    colour: str,
    required_m: object,
    allow_mixed_shade: bool = False,
) -> Payload:
    """Plan roll coverage for a fabric requirement, shade lot by lot.

    Rolls are considered only when inspected/reserved with free metres.
    Lots are tried largest-free-first; a single lot that covers the
    requirement wins outright (no shade mixing in one garment batch).
    Mixed planning happens only when allowed, and a shortfall is a
    negative answer with the exact missing metres, never a silent plan
    for less fabric than required.
    """
    required = v.decimal_range(required_m, "required_m", "0", "1000000")
    if required <= 0:
        raise refused("bad_requirement", "required_m must be positive")
    shade_allocation_rolls = session.fetchall(
        "SELECT id, code, shade_lot FROM fabric_rolls"
        " WHERE fabric_code = ? AND colour = ? AND status IN ('inspected', 'reserved')"
        " ORDER BY shade_lot, code",
        (fabric_code, colour),
    )
    shade_allocation_lots: dict[str, list[_Candidate]] = {}
    for roll in shade_allocation_rolls:
        position = roll_position(session, row_int(roll, "id"))
        free = row_decimal(position, "free_m")
        if free <= 0:
            continue
        lot = str(roll["shade_lot"])
        shade_allocation_lots.setdefault(lot, []).append(_Candidate(str(roll["code"]), lot, free))
    lot_free = {
        lot: sum((r.free_m for r in rs), Decimal(0)) for lot, rs in shade_allocation_lots.items()
    }
    total_free = sum(lot_free.values(), Decimal(0))

    def plan_from(candidates: list[_Candidate]) -> list[Payload]:
        plan: list[Payload] = []
        remaining = required
        for candidate in candidates:
            if remaining <= 0:
                break
            take = min(remaining, candidate.free_m)
            plan.append(
                {"roll": candidate.roll, "shade_lot": candidate.shade_lot, "metres": str(take)}
            )
            remaining -= take
        return plan

    covering = [lot for lot, free in lot_free.items() if free >= required]
    if covering:
        lot = min(covering, key=lambda name: (lot_free[name], name))
        candidates = sorted(shade_allocation_lots[lot], key=lambda r: -r.free_m)
        return {
            "fabric_code": fabric_code,
            "colour": colour,
            "required_m": str(required),
            "shade_lots": [lot],
            "mixed_shade": False,
            "plan": plan_from(candidates),
            "shortfall_m": "0",
            "verdict": "covered",
        }
    if allow_mixed_shade and total_free >= required:
        candidates = [
            r
            for lot in sorted(shade_allocation_lots)
            for r in sorted(shade_allocation_lots[lot], key=lambda r: -r.free_m)
        ]
        plan = plan_from(candidates)
        return {
            "fabric_code": fabric_code,
            "colour": colour,
            "required_m": str(required),
            "shade_lots": sorted({str(row["shade_lot"]) for row in plan}),
            "mixed_shade": True,
            "plan": plan,
            "shortfall_m": "0",
            "verdict": "covered",
        }
    usable = total_free if allow_mixed_shade else max(lot_free.values(), default=Decimal(0))
    return {
        "fabric_code": fabric_code,
        "colour": colour,
        "required_m": str(required),
        "shade_lots": sorted(shade_allocation_lots),
        "mixed_shade": False,
        "plan": [],
        "total_free_m": str(total_free),
        "largest_lot_m": str(max(lot_free.values(), default=Decimal(0))),
        "shortfall_m": str(required - usable),
        "verdict": "short",
    }


__all__ = [
    "close_fabric_test",
    "remnant_stock",
    "return_remnant",
    "roll_test_summary",
    "shade_allocation",
    "shade_risk",
    "test_verdict",
]
