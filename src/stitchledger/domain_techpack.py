"""Tech-pack completeness: can this style actually be made and costed?

A style is production-ready only when its bill of material names the
fabric and trims, its operation bulletin sums to the header SMV, size
grading rules exist, and material cost alone does not already exceed
the target cost. The check names every gap so merchandising fixes
the pack instead of discovering the hole at cutting.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int


def tech_pack_check(session: Session, style_id: int) -> Payload:
    """Completeness verdict for one style tech pack, gaps named."""
    style = get_record(session, entity("style"), style_id)
    bom = session.fetchall(
        "SELECT item_kind, item_code, consumption, wastage_bp, unit_cost_cents"
        " FROM bom_lines WHERE style_id = ? ORDER BY item_kind, item_code",
        (style_id,),
    )
    kinds = {str(row["item_kind"]) for row in bom}
    material_cost = Decimal(0)
    for row in bom:
        consumption = row_decimal(row, "consumption")
        wastage = Decimal(row_int(row, "wastage_bp")) / 10_000
        material_cost += consumption * (1 + wastage) * Decimal(row_int(row, "unit_cost_cents"))
    operations = session.fetchone(
        "SELECT COUNT(*) AS operations,"
        " COALESCE(SUM(CAST(smv_minutes AS REAL)), 0) AS bulletin_smv"
        " FROM operations WHERE style_id = ?",
        (style_id,),
    )
    operation_count = row_int(operations, "operations") if operations else 0
    bulletin_smv = Decimal(str(operations["bulletin_smv"])) if operations else Decimal(0)
    header_smv = row_decimal(style, "smv_minutes")
    smv_difference = bulletin_smv - header_smv
    grade = session.fetchone(
        "SELECT COUNT(*) AS rules, COUNT(DISTINCT measurement) AS measurements,"
        " COUNT(DISTINCT size) AS sizes FROM grade_rules WHERE style_id = ?",
        (style_id,),
    )
    grade_rules = row_int(grade, "rules") if grade else 0
    target_cost = row_int(style, "target_cost_cents")
    missing: list[str] = []
    if "fabric" not in kinds:
        missing.append("no_fabric_bom")
    if not kinds.intersection({"trim", "accessory", "label", "thread", "packaging"}):
        missing.append("no_trim_bom")
    if not operation_count:
        missing.append("no_operations")
    elif abs(smv_difference) > Decimal("0.01"):
        missing.append("smv_mismatch")
    if not grade_rules:
        missing.append("no_grade_rules")
    if not target_cost:
        missing.append("target_cost_missing")
    elif material_cost > Decimal(target_cost):
        missing.append("material_over_target")
    return {
        "style": style["code"],
        "category": style["category"],
        "status": style["status"],
        "bom_lines": len(bom),
        "bom_kinds": sorted(kinds),
        "material_cost_cents": str(v.quantize(material_cost)),
        "target_cost_cents": target_cost,
        "material_share_of_target_pct": v.percent_text(
            int(v.quantize(material_cost, "1")), target_cost
        ),
        "operations": operation_count,
        "bulletin_smv": str(v.quantize(bulletin_smv, "0.0001")),
        "header_smv": str(v.quantize(header_smv, "0.0001")),
        "smv_difference": str(v.quantize(smv_difference, "0.0001")),
        "grade_rules": grade_rules,
        "grade_measurements": row_int(grade, "measurements") if grade else 0,
        "grade_sizes": row_int(grade, "sizes") if grade else 0,
        "missing": missing,
        "verdict": "ready" if not missing else "incomplete",
    }
