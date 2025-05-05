"""Size grading and colour/size matrix allocation.

Grade rules declare one measurement per size: a base value at the base
size plus a per-step grade increment. The chart derives every size from
the base row so a tech pack cannot drift size by size. Matrix allocation
splits a PO quantity across colour/size ratios by largest remainder, so
allocated pieces always sum exactly to the ordered quantity.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import out_of_range, refused, unusable
from stitchledger.records import create_record, get_record
from stitchledger.render import BoardResult, Payload, wrap_board_result
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int


def grade_chart(session: Session, style_id: int, *, base_size: str) -> BoardResult:
    """Derive the full measurement chart from base-size grade rules.

    Each rule row names a size and its signed step count from the base is
    encoded by declaration order: rules for one measurement are ordered
    smallest to largest, and the base size row anchors the values. The
    chart recomputes every size as base + steps * grade_step and flags
    rows whose stored base_value disagrees beyond tolerance, which is how
    a hand-edited size is caught.
    """
    style = get_record(session, entity("style"), style_id)
    grade_chart_rows = session.fetchall(
        "SELECT size, measurement, base_value, grade_step, tolerance FROM grade_rules"
        " WHERE style_id = ? ORDER BY measurement, id",
        (style_id,),
    )
    if not grade_chart_rows:
        raise refused("no_grade_rules", f"style {style['code']} has no grade rules")
    by_measurement: dict[str, list[Payload]] = {}
    for row in grade_chart_rows:
        by_measurement.setdefault(str(row["measurement"]), []).append(row)
    chart: list[Payload] = []
    drifted = 0
    for measurement, rules in sorted(by_measurement.items()):
        sizes = [str(rule["size"]) for rule in rules]
        if base_size not in sizes:
            raise refused(
                "base_size_missing",
                f"measurement {measurement} has no rule for base size {base_size!r}",
                measurement=measurement,
                sizes=sizes,
            )
        base_index = sizes.index(base_size)
        base_rule = rules[base_index]
        base_value = row_decimal(base_rule, "base_value")
        step = row_decimal(base_rule, "grade_step")
        for index, rule in enumerate(rules):
            expected = base_value + step * (index - base_index)
            stored = row_decimal(rule, "base_value")
            tolerance = row_decimal(rule, "tolerance")
            drift = stored - expected
            within = abs(drift) <= tolerance
            if not within:
                drifted += 1
            chart.append(
                {
                    "measurement": measurement,
                    "size": rule["size"],
                    "value": str(v.quantize(expected, "0.01")),
                    "stored": str(stored),
                    "drift": str(v.quantize(drift, "0.01")),
                    "within_tolerance": within,
                }
            )
    return ("drift" if drifted else "consistent"), {
        "style": style["code"],
        "base_size": base_size,
        "measurements": len(by_measurement),
        "rows": chart,
        "drifted": drifted,
    }


def allocate_ratio(total: int, ratios: list[int]) -> list[int]:
    """Largest-remainder split of ``total`` pieces across ratio weights.

    Ties break toward the earlier entry so allocation is deterministic;
    the result always sums to ``total`` exactly, never off by rounding.
    """
    if total < 0:
        raise out_of_range("total must not be negative", field="total")
    if not ratios or any(ratio < 0 for ratio in ratios) or sum(ratios) == 0:
        raise unusable("bad_ratio", "ratios must be non-negative with a positive sum")
    weight = sum(ratios)
    exact = [Decimal(total * ratio) / Decimal(weight) for ratio in ratios]
    allocated = [int(allocate_ratio_value) for allocate_ratio_value in exact]
    remainder = total - sum(allocated)
    order = sorted(range(len(ratios)), key=lambda i: (-(exact[i] - allocated[i]), i))
    for index in order[:remainder]:
        allocated[index] += 1
    return allocated


def parse_ratio_spec(spec: str) -> list[tuple[str, int]]:
    """Parse ``S:1,M:2,L:1`` into ordered (label, ratio) pairs."""
    pairs: list[tuple[str, int]] = []
    seen: set[str] = set()
    for part in spec.split(","):
        label, _, ratio = part.partition(":")
        label = label.strip()
        if not label or label in seen:
            raise unusable("bad_ratio", f"duplicate or blank label in ratio spec {spec!r}")
        seen.add(label)
        pairs.append((label, v.nonnegative_int(ratio.strip(), "ratio")))
    if not pairs:
        raise unusable("bad_ratio", "ratio spec is empty")
    return pairs


def allocate_matrix(
    session: Session, po_id: int, *, colour: str, ratio_spec: str, actor: str, replace: bool = False
) -> Payload:
    """Create po-lines for one colour from a size ratio, summing exactly.

    Refuses when lines for the colour already exist unless ``replace``
    deletes them in the same transaction, so re-allocation is explicit
    and audited rather than silently doubling the matrix.
    """
    pairs = parse_ratio_spec(ratio_spec)
    colour = v.require_text(colour, "colour", max_len=100)
    with session.transaction():
        matrix_order = get_record(session, entity("purchase-order"), po_id)
        existing = session.fetchall(
            "SELECT id, size, quantity FROM po_lines WHERE po_id = ? AND colour = ? ORDER BY id",
            (po_id, colour),
        )
        other_total = session.scalar_int(
            "SELECT COALESCE(SUM(quantity), 0) AS n FROM po_lines WHERE po_id = ? AND colour != ?",
            (po_id, colour),
        )
        available = row_int(matrix_order, "quantity") - other_total
        if available < 0:
            raise refused(
                "matrix_over_allocated",
                f"other colours allocate {other_total} of {row_int(matrix_order, 'quantity')}",
            )
        if existing and not replace:
            raise refused(
                "matrix_exists",
                f"colour {colour} already has {len(existing)} matrix lines; pass replace",
                lines=len(existing),
            )
        if existing:
            for line in existing:
                session.execute("DELETE FROM po_lines WHERE id = ?", (row_int(line, "id"),))
            session.audit(
                actor, "po-line.replace", "po_lines", po_id, f"{colour}:{len(existing)} lines"
            )
        quantities = allocate_ratio(available, [ratio for _, ratio in pairs])
        created = []
        for (size, ratio), allocate_matrix_quantity in zip(pairs, quantities, strict=True):
            if allocate_matrix_quantity == 0:
                continue
            created.append(
                create_record(
                    session,
                    entity("po-line"),
                    {
                        "po_id": po_id,
                        "colour": colour,
                        "size": size,
                        "quantity": allocate_matrix_quantity,
                    },
                )
            )
            created[-1]["ratio"] = ratio
        return {
            "po": matrix_order["code"],
            "colour": colour,
            "allocated": sum(quantities),
            "available": available,
            "replaced": len(existing),
            "rows": created,
        }


def consumption_by_size(
    session: Session, style_id: int, *, base_size: str, base_consumption: object
) -> Payload:
    """Scale fabric consumption per size from chest grade steps.

    Consumption grows with the graded chest measurement relative to the
    base size; without a chest rule the caller gets a typed refusal
    instead of a silently flat consumption for every size.
    """
    base = v.decimal_range(base_consumption, "base_consumption", "0", "1000")
    chart = wrap_board_result(grade_chart(session, style_id, base_size=base_size))
    all_rows = chart["rows"]
    if not isinstance(all_rows, list):  # grade_chart builds the row list itself
        raise refused("db_corrupt", "grade chart rows are malformed")
    chest = [row for row in all_rows if isinstance(row, dict) and row["measurement"] == "chest"]
    if not chest:
        raise refused("no_chest_rule", "consumption scaling needs a chest grade rule")
    base_row = next(row for row in chest if row["size"] == base_size)
    base_chest = Decimal(str(base_row["value"]))
    if base_chest <= 0:
        raise refused("bad_grade_rule", "base chest measurement must be positive")
    consumption_by_rows = []
    for row in chest:
        factor = Decimal(str(row["value"])) / base_chest
        consumption_by_rows.append(
            {
                "size": row["size"],
                "chest": row["value"],
                "factor": str(v.quantize(factor, "0.0001")),
                "consumption": str(v.quantize(base * factor, "0.0001")),
            }
        )
    return {"style": chart["style"], "base_size": base_size, "rows": consumption_by_rows}
