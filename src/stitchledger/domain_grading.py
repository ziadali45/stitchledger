"""Size grading and colour/size matrix allocation.

Grade rules declare one measurement per size: a base value at the base
size plus a per-step grade increment. The chart derives every size from
the base row so a tech pack cannot drift size by size. Matrix allocation
splits a PO quantity across colour/size ratios by largest remainder, so
allocated pieces always sum exactly to the ordered quantity.
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from math import gcd

from stitchledger import validate as v
from stitchledger.errors import fail, out_of_range, refuse
from stitchledger.records import create_record, fetch_record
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
    chart_style = fetch_record(session, "style", style_id)
    grade_chart_rows = session.fetchall(
        "SELECT size, measurement, base_value, grade_step, tolerance FROM grade_rules"
        " WHERE style_id = ? ORDER BY measurement, id",
        (style_id,),
    )
    if not grade_chart_rows:
        refuse("no_grade_rules", f"style {chart_style['code']} has no grade rules")
    by_measurement: dict[str, list[Payload]] = {}
    for row in grade_chart_rows:
        by_measurement.setdefault(str(row["measurement"]), []).append(row)
    chart: list[Payload] = []
    drifted = 0
    for measurement, rules in sorted(by_measurement.items()):
        sizes = [str(rule["size"]) for rule in rules]
        if base_size not in sizes:
            refuse(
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
        "style": chart_style["code"],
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
        fail("bad_ratio", "ratios must be non-negative with a positive sum")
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
            fail("bad_ratio", f"duplicate or blank label in ratio spec {spec!r}")
        seen.add(label)
        pairs.append((label, v.nonnegative_int(ratio.strip(), "ratio")))
    if not pairs:
        fail("bad_ratio", "ratio spec is empty")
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
        matrix_order = fetch_record(session, "purchase-order", po_id)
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
            refuse(
                "matrix_over_allocated",
                f"other colours allocate {other_total} of {row_int(matrix_order, 'quantity')}",
            )
        if existing and not replace:
            refuse(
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
        refuse("db_corrupt", "grade chart rows are malformed")
    chest = [row for row in all_rows if isinstance(row, dict) and row["measurement"] == "chest"]
    if not chest:
        refuse("no_chest_rule", "consumption scaling needs a chest grade rule")
    base_row = next(row for row in chest if row["size"] == base_size)
    base_chest = Decimal(str(base_row["value"]))
    if base_chest <= 0:
        refuse("bad_grade_rule", "base chest measurement must be positive")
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


def _fraction_text(value: Fraction) -> str:
    """Exact fraction as a 4-place Decimal string (display rounding only)."""
    return str(v.quantize(Decimal(value.numerator) / Decimal(value.denominator), "0.0001"))


def _mismatch(allocated: list[int], expected: list[Fraction]) -> tuple[Fraction, Fraction]:
    """(leftover, shortage) of an integer allocation against exact demand."""
    leftover = sum(
        (
            Fraction(pieces) - want
            for pieces, want in zip(allocated, expected, strict=True)
            if pieces > want
        ),
        Fraction(0),
    )
    shortage = sum(
        (
            want - Fraction(pieces)
            for pieces, want in zip(allocated, expected, strict=True)
            if want > pieces
        ),
        Fraction(0),
    )
    return leftover, shortage


def propose_size_ratio(
    weights: list[int], quantity: int, expected: list[Fraction]
) -> tuple[list[int], Fraction, Fraction]:
    """Largest-remainder allocation minimising leftover plus shortage.

    Every size receives the floor or ceiling of its exact share, which
    is the integer vector closest to the exact shares: moving one piece
    from any size to another cannot reduce total absolute deviation.
    Against stated (integer) demand this is stronger still -- when the
    quantity is at most total demand no size is over-allocated (a
    ceiling of a share below an integer demand never exceeds it), so
    shortage equals the unavoidable demand-minus-quantity, and dually
    an over-quantity run has no shortage. Ties break toward the
    earlier (smaller, in grade order) size, as in ``allocate_ratio``.
    """
    allocated = allocate_ratio(quantity, weights)
    leftover, shortage = _mismatch(allocated, expected)
    return allocated, leftover, shortage


def _grade_consistency(
    rules: list[Payload], *, base_size: str, curve_sizes: list[str]
) -> tuple[list[Payload], list[str]]:
    """Grade-rule consistency across sizes; returns (issues, graded sizes).

    Beyond the chart's stored-value drift, this catches what the chart
    silently assumes: one grade step per measurement (the chart reads
    only the base row's step), one size set in one order for every
    measurement, no duplicated size row, a base row to anchor on, and
    a grade rule for every size the curve proposes producing.
    """
    issues: list[Payload] = []
    if not rules:
        issues.append({"kind": "no_grade_rules"})
        issues.extend({"kind": "ungraded_size", "size": size} for size in curve_sizes)
        return issues, []
    by_measurement: dict[str, list[Payload]] = {}
    for rule in rules:
        by_measurement.setdefault(str(rule["measurement"]), []).append(rule)
    graded: list[str] = []
    canonical: list[str] | None = None
    for measurement, rows in sorted(by_measurement.items()):
        sizes = [str(row["size"]) for row in rows]
        for size in sizes:
            if size not in graded:
                graded.append(size)
        for size in sorted({size for size in sizes if sizes.count(size) > 1}):
            issues.append(
                {
                    "kind": "duplicate_size",
                    "measurement": measurement,
                    "size": size,
                    "rows": sizes.count(size),
                }
            )
        if canonical is None:
            canonical = sizes
        elif set(sizes) != set(canonical):
            issues.append(
                {
                    "kind": "size_set_mismatch",
                    "measurement": measurement,
                    "missing": [size for size in canonical if size not in sizes],
                    "extra": [size for size in sizes if size not in canonical],
                }
            )
        elif sizes != canonical:
            issues.append(
                {"kind": "size_order_mismatch", "measurement": measurement, "sizes": sizes}
            )
        if base_size not in sizes:
            issues.append({"kind": "base_size_missing", "measurement": measurement, "sizes": sizes})
            continue
        base_index = sizes.index(base_size)
        base_row = rows[base_index]
        base_value = row_decimal(base_row, "base_value")
        step = row_decimal(base_row, "grade_step")
        steps = sorted({row_decimal(row, "grade_step") for row in rows})
        if len(steps) > 1:
            issues.append(
                {
                    "kind": "inconsistent_grade_step",
                    "measurement": measurement,
                    "base_step": str(step),
                    "steps": [str(each) for each in steps],
                }
            )
        for index, row in enumerate(rows):
            drift = row_decimal(row, "base_value") - (base_value + step * (index - base_index))
            if abs(drift) > row_decimal(row, "tolerance"):
                issues.append(
                    {
                        "kind": "drift",
                        "measurement": measurement,
                        "size": row["size"],
                        "drift": str(v.quantize(drift, "0.01")),
                    }
                )
    for size in curve_sizes:
        if size not in graded:
            issues.append({"kind": "ungraded_size", "size": size})
    return issues, graded


def size_curve(
    session: Session,
    style_id: int,
    *,
    base_size: str = "M",
    demand: str = "",
    quantity: int | None = None,
) -> BoardResult:
    """Propose a production size ratio from order history or stated demand.

    The basis is the style's order history -- po-line quantities over
    its non-cancelled purchase orders, the only sales-shaped data the
    ledger holds -- unless ``--demand S:120,M:300`` states a demand
    curve, which simulates that curve (writing nothing) and is scored
    against keeping the history ratio. ``--quantity`` is the run size
    to split; it defaults to the basis total. The proposal is the
    exact largest-remainder split (see ``propose_size_ratio``), so
    leftover plus shortage against expected demand is minimal, and
    ``improvement`` states what that saves over the baseline (history
    ratio under simulated demand, otherwise an equal split). Grade
    rules are checked for consistency across sizes in the same answer;
    any issue makes the verdict ``inconsistent`` (exit 1) while the
    proposed curve is still reported. Sizes are ordered as graded,
    then any basis-only sizes in basis order; a graded size with no
    basis demand is proposed at zero, never silently dropped.
    """
    style = fetch_record(session, "style", style_id)
    history_rows = session.fetchall(
        "SELECT pl.size AS size, SUM(pl.quantity) AS qty FROM po_lines pl"
        " JOIN purchase_orders po ON po.id = pl.po_id"
        " WHERE po.style_id = ? AND po.status != 'cancelled'"
        " GROUP BY pl.size ORDER BY MIN(pl.id)",
        (style_id,),
    )
    history = [(str(row["size"]), row_int(row, "qty")) for row in history_rows]
    history_total = sum(qty for _, qty in history)
    history_orders = session.scalar_int(
        "SELECT COUNT(DISTINCT po.id) AS n FROM purchase_orders po"
        " JOIN po_lines pl ON pl.po_id = po.id"
        " WHERE po.style_id = ? AND po.status != 'cancelled'",
        (style_id,),
    )
    simulated = bool(demand.strip())
    if simulated:
        basis = parse_ratio_spec(demand)
        if sum(qty for _, qty in basis) == 0:
            fail("bad_demand", "demand curve must state a positive total")
    elif history:
        basis = history
    else:
        refuse(
            "no_size_history", f"style {style['code']} has no order history; state a --demand curve"
        )
    basis_total = sum(qty for _, qty in basis)
    run = basis_total if quantity is None else v.positive_int(quantity, "quantity")
    rules = session.fetchall(
        "SELECT size, measurement, base_value, grade_step, tolerance FROM grade_rules"
        " WHERE style_id = ? ORDER BY measurement, id",
        (style_id,),
    )
    issues, graded = _grade_consistency(
        rules, base_size=base_size, curve_sizes=[size for size, _ in basis]
    )
    sizes = graded + [size for size, _ in basis if size not in graded]
    basis_by_size = dict(basis)
    weights = [basis_by_size.get(size, 0) for size in sizes]
    # Stated demand is absolute; history only states shares, so its
    # expected demand is the run split by those shares, exactly.
    expected = [
        Fraction(weight) if simulated else Fraction(run * weight, basis_total) for weight in weights
    ]
    allocated, leftover, shortage = propose_size_ratio(weights, run, expected)
    history_by_size = dict(history)
    if simulated and history_total:
        baseline_weights = [history_by_size.get(size, 0) for size in sizes]
        baseline_kind = "history_ratio"
    else:
        baseline_weights = [1] * len(sizes)
        baseline_kind = "equal_split"
    baseline = allocate_ratio(run, baseline_weights)
    base_leftover, base_shortage = _mismatch(baseline, expected)
    share_bp = allocate_ratio(10_000, weights)
    per_hundred = allocate_ratio(100, weights)
    divisor = 0
    for pieces in allocated:
        divisor = gcd(divisor, pieces)
    rows: list[Payload] = []
    for index, size in enumerate(sizes):
        over = max(Fraction(allocated[index]) - expected[index], Fraction(0))
        under = max(expected[index] - allocated[index], Fraction(0))
        rows.append(
            {
                "size": size,
                "basis_qty": weights[index],
                "share_bp": share_bp[index],
                "expected": _fraction_text(expected[index]),
                "allocated": allocated[index],
                "leftover": _fraction_text(over),
                "shortage": _fraction_text(under),
                "baseline_allocated": baseline[index],
                "graded": size in graded,
            }
        )
    proposed = ",".join(f"{size}:{pieces}" for size, pieces in zip(sizes, allocated, strict=True))
    return ("inconsistent" if issues else "consistent"), {
        "style": style["code"],
        "base_size": base_size,
        "source": "demand" if simulated else "history",
        "simulated": simulated,
        "quantity": run,
        "basis_total": basis_total,
        "history_total": history_total,
        "history_orders": history_orders,
        "proposed_ratio": proposed,
        "reduced_ratio": ",".join(
            f"{size}:{pieces // divisor}" for size, pieces in zip(sizes, allocated, strict=True)
        ),
        "ratio_per_100": ",".join(
            f"{size}:{pieces}" for size, pieces in zip(sizes, per_hundred, strict=True)
        ),
        "leftover": _fraction_text(leftover),
        "shortage": _fraction_text(shortage),
        "mismatch": _fraction_text(leftover + shortage),
        "baseline": baseline_kind,
        "baseline_leftover": _fraction_text(base_leftover),
        "baseline_shortage": _fraction_text(base_shortage),
        "baseline_mismatch": _fraction_text(base_leftover + base_shortage),
        "improvement": _fraction_text(base_leftover + base_shortage - leftover - shortage),
        "graded_sizes": graded,
        "ungraded_sizes": [size for size, _ in basis if size not in graded],
        "zero_basis_sizes": [size for size in graded if basis_by_size.get(size, 0) == 0],
        "grade_issues": issues,
        "rows": rows,
    }
