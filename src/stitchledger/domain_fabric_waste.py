"""Fabric waste by style and marker, with the savings opportunity.

The ``fabric_waste`` mode of the existing ``planning cut-efficiency``
leaf, not a new command: without it the leaf answers exactly as
before; with it the leaf prices each marker's waste and the saving
from raising efficiency to a stated target, style by style.

Semantics, stated once so every figure reconciles:

* Gross fabric is ``marker_length_m x plies`` metres; efficiency
  splits it exactly into useful fabric and waste.  Plans are the
  current book as of the answer date, as on the base leaf; cancelled
  plans and plans on cancelled orders are excluded and counted,
  never dropped silently.  Unmeasured efficiency (zero) states no
  waste and no saving and stays out of every total.
* Fabric is priced from the style's BOM: the consumption-weighted
  mean of its fabric lines' unit costs, cents per metre, exact.  A
  style with no fabric line, a line not priced per metre, or an
  unpriced line has no honest price: markers state metres but no
  cents, the style is named unpriced, and cent totals cover priced
  markers only (``priced_saving_m`` states the metres they price).
* Saving to ``target_efficiency_bp`` holds useful fabric fixed:
  ``gross x (target - efficiency) / target`` metres, floored at
  zero at or past the target.  Metres are exact rationals; cents
  round half-up once per marker and totals sum marker cents, so
  the table foots even when ``top`` truncates it (omitted markers
  are summed, not vanished).  Markers rank by saving cents with
  competition ranks; unpriced/unmeasured rank last, unranked.
  Style rows roll the legs up with gross-weighted efficiency and
  cumulative saving share; the Pareto prefix covers at least
  eighty percent of priced saving.  Markers are also read against
  the BOM allowance per garment (consumption grossed by wastage):
  eating more than costing allowed is ``over_allowance``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from fractions import Fraction

from stitchledger import validate as v
from stitchledger.domain_cut_efficiency import cut_efficiency_board
from stitchledger.errors import refuse
from stitchledger.records import fetch_record
from stitchledger.render import Payload, board_payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_decimal, row_int, row_text

_STATUSES = ("all", "planned", "cutting", "cut")
_DEFAULTS: dict[str, object] = {
    "target_efficiency_bp": 8500,
    "min_saving_cents": 0,
    "style_code": "",
    "status": "all",
    "top": 0,
}


def _round_half_up(value: Fraction) -> int:
    """Exact rational as an integer, half-up, rounded once."""
    magnitude = abs(value)
    whole = magnitude.numerator // magnitude.denominator
    if magnitude - whole >= Fraction(1, 2):
        whole += 1
    return -whole if value < 0 else whole


def _text(value: Fraction, places: str) -> str:
    """Exact rational as display text, half-up at stated places."""
    return str(Decimal(_round_half_up(value / Fraction(Decimal(places)))) * Decimal(places))


def _maybe(value: Fraction | None, places: str = "0.0001") -> str | None:
    """Exact figure as text, or None where no figure is stated."""
    return _text(value, places) if value is not None else None


def _share(part: int | None, total: int) -> str | None:
    """Share of a cent total as percent text, None if unpriced/zero."""
    return _text(Fraction(part) * 100 / total, "0.01") if part is not None and total else None


@dataclass(frozen=True)
class _Terms:
    """One style's fabric price and BOM allowance, or why neither."""

    price: Fraction | None
    allowance_m: Fraction | None
    fabric_codes: list[str]
    unpriced_reason: str | None


def _terms(session: Session, style_ids: set[int]) -> dict[int, _Terms]:
    """Consumption-weighted fabric price and allowance per style."""
    lines: dict[int, list[dict[str, object]]] = {sid: [] for sid in style_ids}
    if style_ids:
        marks = ", ".join("?" for _ in style_ids)
        for row in session.fetchall(
            declared_sql(
                "SELECT style_id, item_code, consumption, unit, wastage_bp,"
                " unit_cost_cents FROM bom_lines WHERE item_kind = 'fabric'"
                " AND style_id IN (",
                marks,
                ") ORDER BY style_id, item_code",
            ),
            tuple(sorted(style_ids)),
        ):
            lines[row_int(row, "style_id")].append(row)
    terms: dict[int, _Terms] = {}
    for style_id, bom in lines.items():
        codes = [row_text(row, "item_code") for row in bom]
        if not bom:
            terms[style_id] = _Terms(None, None, codes, "no_fabric_bom")
            continue
        cons = [Fraction(row_decimal(r, "consumption")) for r in bom]
        allowance = sum(
            (
                c * (10000 + row_int(r, "wastage_bp")) / 10000
                for c, r in zip(cons, bom, strict=True)
            ),
            Fraction(0),
        )
        consumption = sum(cons, Fraction(0))
        if any(row_text(r, "unit") != "metre" for r in bom):
            reason: str | None = "fabric_not_per_metre"
        elif any(row_int(r, "unit_cost_cents") <= 0 for r in bom):
            reason = "unpriced_fabric_line"
        elif not consumption:
            reason = "zero_fabric_consumption"
        else:
            reason = None
        priced = sum(
            (c * row_int(r, "unit_cost_cents") for c, r in zip(cons, bom, strict=True)), Fraction(0)
        )
        price = priced / consumption if reason is None else None
        terms[style_id] = _Terms(price, allowance, codes, reason)
    return terms


@dataclass
class _Marker:
    """One marker's exact legs; None states no figure, never zero."""

    code: str
    po: str
    style: str
    style_name: str
    status: str
    marker_length_m: str
    plies: int
    planned_qty: int
    efficiency_bp: int
    gross_m: Fraction
    term: _Terms
    useful_m: Fraction | None = None
    waste_m: Fraction | None = None
    saving_m: Fraction | None = None
    waste_cost_cents: int | None = None
    saving_cents: int | None = None
    variance_pct: Fraction | None = None
    rank: int | None = None
    below_target: bool | None = None

    @property
    def measured(self) -> bool:
        return self.waste_m is not None

    @property
    def state(self) -> str:
        if not self.measured:
            return "unmeasured"
        if self.term.price is None:
            return "unpriced"
        return "below_target" if self.below_target else "meets_target"

    def payload(self, total_saving_cents: int) -> Payload:
        price, planned = self.term.price, self.planned_qty
        per_garment = (
            self.saving_m * price / planned
            if self.saving_m is not None and price is not None and planned
            else None
        )
        return {
            "rank": self.rank,
            "cut_plan": self.code,
            "po": self.po,
            "style": self.style,
            "style_name": self.style_name,
            "status": self.status,
            "marker_length_m": self.marker_length_m,
            "plies": self.plies,
            "planned_qty": planned,
            "efficiency_bp": self.efficiency_bp,
            "gross_m": _text(self.gross_m, "0.0001"),
            "useful_m": _maybe(self.useful_m),
            "waste_m": _maybe(self.waste_m),
            "waste_pct": _maybe(
                Fraction(10000 - self.efficiency_bp) / 100 if self.measured else None, "0.01"
            ),
            "fabric_codes": self.term.fabric_codes,
            "fabric_price_cents_per_m": _maybe(price),
            "unpriced_reason": self.term.unpriced_reason,
            "waste_cost_cents": self.waste_cost_cents,
            "saving_m": _maybe(self.saving_m),
            "saving_cents": self.saving_cents,
            "saving_share_pct": _share(self.saving_cents, total_saving_cents),
            "saving_cents_per_garment": _maybe(per_garment),
            "marker_m_per_garment": _maybe(self.gross_m / planned if planned else None),
            "bom_allowance_m_per_garment": _maybe(self.term.allowance_m),
            "allowance_variance_pct": _maybe(self.variance_pct, "0.01"),
            "below_target": self.below_target,
            "over_allowance": self.variance_pct > 0 if self.variance_pct is not None else None,
            "state": self.state,
        }


@dataclass
class _Style:
    """One style's accumulated legs; cents integer, metres exact."""

    code: str
    name: str
    plans: int = 0
    planned_pieces: int = 0
    gross_m: Fraction = Fraction(0)
    useful_m: Fraction = Fraction(0)
    waste_m: Fraction = Fraction(0)
    saving_m: Fraction = Fraction(0)
    waste_cost_cents: int | None = 0
    saving_cents: int | None = 0
    below_target: int = 0
    marker_codes: list[str] = field(default_factory=list)

    def add(self, marker: _Marker) -> None:
        self.plans += 1
        self.planned_pieces += marker.planned_qty
        self.gross_m += marker.gross_m
        self.useful_m += marker.useful_m or Fraction(0)
        self.waste_m += marker.waste_m or Fraction(0)
        self.saving_m += marker.saving_m or Fraction(0)
        self.below_target += bool(marker.below_target)
        self.marker_codes.append(marker.code)
        if marker.waste_cost_cents is None or marker.saving_cents is None:
            self.waste_cost_cents = self.saving_cents = None
        elif self.waste_cost_cents is not None and self.saving_cents is not None:
            self.waste_cost_cents += marker.waste_cost_cents
            self.saving_cents += marker.saving_cents


def fabric_waste(
    session: Session,
    *,
    as_of: date,
    target_efficiency_bp: int = 8500,
    min_saving_cents: int = 0,
    style_code: str = "",
    status: str = "all",
    top: int = 0,
) -> Payload:
    """Waste and target saving per marker, rolled up by style."""
    target_bp = v.require_range(
        v.parse_int(target_efficiency_bp, "target_efficiency_bp"), "target_efficiency_bp", 1, 10000
    )
    floor_cents = v.require_range(
        v.parse_int(min_saving_cents, "min_saving_cents"), "min_saving_cents", 0, 10**12
    )
    limit = v.require_range(v.parse_int(top, "top"), "top", 0, 500)
    if status not in _STATUSES:
        refuse(
            "bad_requirement",
            f"status must be one of {', '.join(_STATUSES)}, got {status!r}",
            field="status",
        )
    style_id = (
        row_int(fetch_record(session, "style", style_code.strip()), "id")
        if style_code.strip()
        else None
    )
    rows = session.fetchall(
        "SELECT cp.code, cp.marker_length_m, cp.plies, cp.efficiency_bp,"
        " cp.planned_qty, cp.status, po.code AS po_code,"
        " po.status AS po_status, po.style_id, s.code AS style_code,"
        " s.name AS style_name FROM cut_plans cp"
        " JOIN purchase_orders po ON po.id = cp.po_id"
        " JOIN styles s ON s.id = po.style_id ORDER BY cp.code"
    )
    if style_id is not None:
        rows = [row for row in rows if row_int(row, "style_id") == style_id]
    terms = _terms(session, {row_int(row, "style_id") for row in rows})

    cancelled = cancelled_po = filtered = 0
    markers: list[_Marker] = []
    styles: dict[str, _Style] = {}
    for row in rows:
        if row_text(row, "status") == "cancelled":
            cancelled += 1
            continue
        if row_text(row, "po_status") == "cancelled":
            cancelled_po += 1
            continue
        if status != "all" and row_text(row, "status") != status:
            filtered += 1
            continue
        term = terms[row_int(row, "style_id")]
        efficiency_bp = row_int(row, "efficiency_bp")
        gross = Fraction(row_decimal(row, "marker_length_m")) * row_int(row, "plies")
        marker = _Marker(
            code=row_text(row, "code"),
            po=row_text(row, "po_code"),
            style=row_text(row, "style_code"),
            style_name=row_text(row, "style_name"),
            status=row_text(row, "status"),
            marker_length_m=str(row_decimal(row, "marker_length_m")),
            plies=row_int(row, "plies"),
            planned_qty=row_int(row, "planned_qty"),
            efficiency_bp=efficiency_bp,
            gross_m=gross,
            term=term,
        )
        if 0 < efficiency_bp <= 10000:
            marker.below_target = efficiency_bp < target_bp
            marker.useful_m = gross * efficiency_bp / 10000
            marker.waste_m = gross - marker.useful_m
            marker.saving_m = (
                gross * (target_bp - efficiency_bp) / target_bp
                if efficiency_bp < target_bp
                else Fraction(0)
            )
            if term.price is not None:
                marker.waste_cost_cents = _round_half_up(marker.waste_m * term.price)
                marker.saving_cents = _round_half_up(marker.saving_m * term.price)
            if marker.planned_qty and term.allowance_m:
                marker.variance_pct = (gross / marker.planned_qty / term.allowance_m - 1) * 100
            styles.setdefault(marker.style, _Style(marker.style, marker.style_name)).add(marker)
        markers.append(marker)

    measured = [m for m in markers if m.measured]
    priced = [m for m in measured if m.saving_cents is not None]
    saving_cents = sum(m.saving_cents or 0 for m in priced)
    waste_cost = sum(m.waste_cost_cents or 0 for m in priced)
    gross_total = sum((m.gross_m for m in measured), Fraction(0))
    useful_total = sum((m.useful_m or Fraction(0) for m in measured), Fraction(0))
    waste_total = sum((m.waste_m or Fraction(0) for m in measured), Fraction(0))
    saving_m = sum((m.saving_m or Fraction(0) for m in measured), Fraction(0))
    priced_saving_m = sum((m.saving_m or Fraction(0) for m in priced), Fraction(0))

    markers.sort(
        key=lambda m: (
            m.saving_cents is None,
            -(m.saving_cents or 0),
            -(m.waste_m or Fraction(0)),
            m.code,
        )
    )
    rank, previous = 0, None
    for position, marker in enumerate([m for m in markers if m.saving_cents is not None], 1):
        if marker.saving_cents != previous:
            rank, previous = position, marker.saving_cents
        marker.rank = rank

    ordered = sorted(
        styles.values(), key=lambda s: (s.saving_cents is None, -(s.saving_cents or 0), s.code)
    )
    style_rows: list[Payload] = []
    cumulative, pareto = 0, []
    for roll in ordered:
        if roll.saving_cents is not None:
            if saving_cents and cumulative * 100 < 80 * saving_cents:
                pareto.append(roll.code)
            cumulative += roll.saving_cents
        style_rows.append(
            {
                "style": roll.code,
                "style_name": roll.name,
                "plans": roll.plans,
                "planned_pieces": roll.planned_pieces,
                "marker_codes": roll.marker_codes,
                "gross_m": _text(roll.gross_m, "0.0001"),
                "waste_m": _text(roll.waste_m, "0.0001"),
                "weighted_efficiency_bp": _maybe(
                    roll.useful_m * 10000 / roll.gross_m if roll.gross_m else None, "0.01"
                ),
                "waste_cost_cents": roll.waste_cost_cents,
                "saving_m": _text(roll.saving_m, "0.0001"),
                "saving_cents": roll.saving_cents,
                "saving_share_pct": _share(roll.saving_cents, saving_cents),
                "cumulative_share_pct": _share(
                    cumulative if roll.saving_cents is not None else None, saving_cents
                ),
                "below_target_plans": roll.below_target,
                "state": "unpriced" if roll.saving_cents is None else "priced",
            }
        )
    shown = markers[:limit] if limit else markers
    omitted = markers[len(shown) :]
    unpriced_styles = sorted(s.code for s in styles.values() if s.saving_cents is None)
    verdict = (
        "fabric_waste_no_plans"
        if not measured
        else "fabric_waste_unpriced"
        if unpriced_styles
        else "fabric_waste_opportunity"
        if saving_cents > 0 and saving_cents >= floor_cents
        else "fabric_waste_minimal"
    )
    worst = min(measured, key=lambda m: (m.efficiency_bp, m.code), default=None)
    largest = [m for m in markers if m.saving_cents is not None]
    return board_payload(
        as_of,
        [m.payload(saving_cents) for m in shown],
        verdict,
        mode="fabric_waste",
        target_efficiency_bp=target_bp,
        min_saving_cents=floor_cents,
        style_code=style_code.strip() or None,
        status=status,
        plans=len(markers),
        measured_plans=len(measured),
        unmeasured_plans=len(markers) - len(measured),
        unpriced_plans=len(measured) - len(priced),
        unpriced_styles=unpriced_styles,
        cancelled_plans=cancelled,
        cancelled_po_plans=cancelled_po,
        filtered_plans=filtered,
        planned_pieces=sum(m.planned_qty for m in measured),
        gross_m=_text(gross_total, "0.0001"),
        useful_m=_text(useful_total, "0.0001"),
        waste_m=_text(waste_total, "0.0001"),
        waste_pct=_maybe(waste_total * 100 / gross_total if gross_total else None, "0.01"),
        weighted_efficiency_bp=_maybe(
            useful_total * 10000 / gross_total if gross_total else None, "0.01"
        ),
        waste_cost_cents=waste_cost,
        saving_m=_text(saving_m, "0.0001"),
        priced_saving_m=_text(priced_saving_m, "0.0001"),
        saving_cents=saving_cents,
        saving_pct_of_waste_cost=_share(saving_cents, waste_cost),
        below_target_plans=sum(1 for m in measured if m.below_target),
        meets_target_plans=sum(1 for m in measured if not m.below_target),
        over_allowance_plans=sum(
            1 for m in measured if m.variance_pct is not None and m.variance_pct > 0
        ),
        largest_saving_marker=largest[0].code if largest and saving_cents else None,
        worst_efficiency_marker=worst.code if worst else None,
        omitted_plans=len(omitted),
        omitted_saving_cents=sum(m.saving_cents or 0 for m in omitted),
        pareto_styles=pareto,
        styles=style_rows,
    )


def cut_efficiency_or_waste(
    session: Session,
    *,
    as_of: date,
    mode: str = "efficiency",
    target_efficiency_bp: int = 8500,
    min_saving_cents: int = 0,
    style_code: str = "",
    status: str = "all",
    top: int = 0,
) -> Payload:
    """Cut-efficiency board, or fabric waste in fabric_waste mode.

    Waste-only parameters in the default mode refuse, never ignore.
    """
    stated = {
        "target_efficiency_bp": target_efficiency_bp,
        "min_saving_cents": min_saving_cents,
        "style_code": style_code,
        "status": status,
        "top": top,
    }
    if mode == "efficiency":
        ignored = [n for n, value in stated.items() if value != _DEFAULTS[n]]
        if ignored:
            refuse(
                "bad_requirement",
                f"{', '.join(ignored)} need mode=fabric_waste",
                parameters=ignored,
            )
        return cut_efficiency_board(session, as_of=as_of)
    if mode != "fabric_waste":
        refuse("bad_requirement", f"mode must be efficiency or fabric_waste, got {mode!r}")
    return fabric_waste(
        session,
        as_of=as_of,
        target_efficiency_bp=target_efficiency_bp,
        min_saving_cents=min_saving_cents,
        style_code=style_code,
        status=status,
        top=top,
    )


__all__ = ["cut_efficiency_or_waste", "fabric_waste"]
