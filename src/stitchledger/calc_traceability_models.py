"""Traceability arithmetic: labels, RFID and product passports.

Buyers increasingly buy the data trail with the garment. These
calculators state label print capacity, RFID tag cost, scan
accuracy, passport data completeness and chain-of-custody
coverage so traceability is priced, not promised.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("planning")


@C("labels:i print_rate_per_minute:i printers:i")
def label_print_capacity(values: Values) -> CalcResult:
    """Label printing hours for a run at stated printer rate.

    Labels over rate times printers is elapsed print time;
    stated beside run size it stops packing waiting on care
    labels nobody scheduled.
    """
    label_count = values.positive_int("labels")
    rate = values.positive_int("print_rate_per_minute")
    printer_count = values.positive_int("printers")
    minutes = Decimal(label_count) / (rate * printer_count)
    return "labels_slow" if minutes > 480 else "labels_held", {
        "elapsed_minutes": v.quantize(minutes),
        "elapsed_hours": v.quantize(minutes / 60),
        "labels_per_hour": rate * printer_count * 60,
    }


@C("tags:i tag_cost:m garments:i")
def rfid_tag_cost_per_garment(values: Values) -> CalcResult:
    """RFID tag cost per garment and run total at stated tag price.

    Tags per garment times tag cost is traceability unit cost;
    run total beside it states the invoice the buyer mandate
    creates before it is accepted.
    """
    tag_count = values.positive_int("tags")
    tag_cents = values.positive_int("tag_cost")
    garment_count = values.positive_int("garments")
    per_garment = ceil(Decimal(tag_count * tag_cents) / garment_count)
    return "tags_dear" if per_garment > 20 else "tags_standard", {
        "cents_per_garment": per_garment,
        "run_cost_cents": tag_count * tag_cents,
        "tags_per_garment": v.quantize(Decimal(tag_count) / garment_count, "0.0001"),
    }


@C("scans:i missed:i")
def scan_accuracy_rate(values: Values) -> CalcResult:
    """Barcode scan accuracy and missed-scan rate from counts.

    Missed scans over total states data-trail leakage; accuracy
    beside it is the figure a traceability audit actually
    samples, not the scanner specification sheet.
    """
    scan_count = values.positive_int("scans")
    missed_count = values.integer("missed")
    if missed_count < 0 or missed_count > scan_count:
        raise out_of_range("missed must be between zero and scans", field="missed")
    accuracy = Decimal(scan_count - missed_count) / scan_count
    return "scans_leaky" if accuracy < Decimal("0.99") else "scans_held", {
        "accuracy_pct": v.quantize(accuracy * 100),
        "missed_rate_pct": v.quantize(Decimal(missed_count) * 100 / scan_count),
        "missed": missed_count,
    }


@C("fields_present:i fields_required:i")
def passport_data_completeness(values: Values) -> CalcResult:
    """Product passport data completeness against required fields.

    Present over required fields states passport readiness;
    missing count beside it is the data collection work list,
    priced before a regulation deadline prices it for you.
    """
    present_count = values.positive_int("fields_present")
    required_count = values.positive_int("fields_required")
    if present_count > required_count:
        raise out_of_range("fields_present cannot exceed fields_required", field="fields_present")
    share = Decimal(present_count) / required_count
    return "passport_incomplete" if share < Decimal("0.9") else "passport_ready", {
        "completeness_pct": v.quantize(share * 100),
        "missing_fields": required_count - present_count,
        "fields_required": required_count,
    }


@C("lots_traced:i lots_total:i")
def chain_of_custody_coverage(values: Values) -> CalcResult:
    """Chain-of-custody coverage share of lots traced to source.

    Traced over total lots states claim substantiation; untraced
    lots beside it bound what marketing may honestly say about
    the same shipment.
    """
    traced_count = values.positive_int("lots_traced")
    total_count = values.positive_int("lots_total")
    if traced_count > total_count:
        raise out_of_range("lots_traced cannot exceed lots_total", field="lots_traced")
    share = Decimal(traced_count) / total_count
    return "custody_partial" if share < Decimal("0.95") else "custody_full", {
        "coverage_pct": v.quantize(share * 100),
        "untraced_lots": total_count - traced_count,
        "lots_total": total_count,
    }


@C("records:i error_rate_bp:bp correction_minutes")
def data_correction_workload(values: Values) -> CalcResult:
    """Data correction workload from record volume and error rate.

    Records times error rate times correction minutes is the
    hidden labour of bad master data; hours stated plainly
    justify validation at entry over repair at audit.
    """
    record_count = values.positive_int("records")
    error_share = values.bp_frac("error_rate_bp")
    minutes_each = values.positive("correction_minutes")
    errors = Decimal(record_count) * error_share
    return "corrections_heavy" if errors * minutes_each > 480 else "corrections_held", {
        "expected_errors": ceil(errors),
        "correction_hours": v.quantize(errors * minutes_each / 60),
        "error_rate_pct": v.quantize(error_share * 100),
    }


@C("cartons:i scan_seconds cartons_per_hour_target:i")
def carton_scan_throughput(values: Values) -> CalcResult:
    """Carton scanning throughput against a stated hourly target.

    Seconds per carton inverted is scans per hour; against
    target it states whether despatch scanning keeps pace with
    packing or becomes the dock bottleneck.
    """
    carton_count = values.positive_int("cartons")
    scan_seconds = values.positive("scan_seconds")
    target_rate = values.positive_int("cartons_per_hour_target")
    per_hour = Decimal(3600) / scan_seconds
    return "scanning_slow" if per_hour < target_rate else "scanning_held", {
        "cartons_per_hour": v.quantize(per_hour),
        "elapsed_hours": v.quantize(Decimal(carton_count) / per_hour),
        "target_per_hour": target_rate,
    }


@C("suppliers:i audits_per_year:i audit_days")
def supplier_audit_coverage(values: Values) -> CalcResult:
    """Supplier audit days per year for a stated audit cadence.

    Suppliers times audits times days is compliance travel
    load; stated annually it budgets the audit programme
    instead of compressing it into quarter-end panic.
    """
    supplier_count = values.positive_int("suppliers")
    audits_each = values.positive_int("audits_per_year")
    days_each = values.positive("audit_days")
    total_days = Decimal(supplier_count * audits_each) * days_each
    return "audit_load_heavy" if total_days > 120 else "audit_load_held", {
        "audit_days_per_year": v.quantize(total_days),
        "audits_per_year": supplier_count * audits_each,
        "suppliers": supplier_count,
    }


@C("claims:i substantiated:i")
def claim_substantiation_rate(values: Values) -> CalcResult:
    """Marketing claim substantiation rate from evidence counts.

    Substantiated over total claims states greenwash exposure;
    unsubstantiated count beside it is the withdrawal list
    before a regulator writes it instead.
    """
    claim_count = values.positive_int("claims")
    substantiated_count = values.integer("substantiated")
    if substantiated_count < 0 or substantiated_count > claim_count:
        raise out_of_range("substantiated must be between zero and claims", field="substantiated")
    share = Decimal(substantiated_count) / claim_count
    return "claims_exposed" if share < Decimal("0.9") else "claims_held", {
        "substantiation_pct": v.quantize(share * 100),
        "unsubstantiated_claims": claim_count - substantiated_count,
        "claims": claim_count,
    }


@C("documents:i pages_per_document:i review_minutes_per_page")
def document_review_workload(values: Values) -> CalcResult:
    """Compliance document review hours from volume and page rate.

    Documents times pages times review minutes is paperwork
    labour; hours stated plainly justify templates and
    pre-approved evidence over bespoke packs per buyer.
    """
    document_count = values.positive_int("documents")
    pages_each = values.positive_int("pages_per_document")
    minutes_each = values.positive("review_minutes_per_page")
    total_minutes = Decimal(document_count * pages_each) * minutes_each
    return "review_heavy" if total_minutes > 2400 else "review_held", {
        "review_hours": v.quantize(total_minutes / 60),
        "total_pages": document_count * pages_each,
        "documents": document_count,
    }


@C("styles:i data_points_per_style:i minutes_per_point")
def style_data_entry_load(values: Values) -> CalcResult:
    """Style master-data entry hours for a season range.

    Styles times data points times minutes is range-setup
    labour; hours beside style count states why late style
    data delays every downstream board.
    """
    style_count = values.positive_int("styles")
    points_each = values.positive_int("data_points_per_style")
    minutes_each = values.positive("minutes_per_point")
    total_minutes = Decimal(style_count * points_each) * minutes_each
    return "data_load_heavy" if total_minutes > 2400 else "data_load_held", {
        "entry_hours": v.quantize(total_minutes / 60),
        "total_data_points": style_count * points_each,
        "styles": style_count,
    }


@C("recalls:i garments_affected:i cost_per_garment:m")
def recall_exposure_cost(values: Values) -> CalcResult:
    """Recall exposure cost from affected garments and unit cost.

    Affected garments times remedy cost is recall exposure;
    per-recall figure beside it states whether quality
    prevention is cheaper than the failure it prevents.
    """
    recall_count = values.positive_int("recalls")
    affected_count = values.positive_int("garments_affected")
    unit_cents = values.positive_int("cost_per_garment")
    total_cents = affected_count * unit_cents
    return "recall_dear" if total_cents > 1000000 else "recall_standard", {
        "total_cost_cents": total_cents,
        "cost_per_recall_cents": ceil(Decimal(total_cents) / recall_count),
        "garments_affected": affected_count,
    }


TRACEABILITY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
