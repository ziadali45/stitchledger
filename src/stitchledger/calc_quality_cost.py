"""Rework, audit-score and inspection-cost arithmetic split from quality calculators."""

from __future__ import annotations

from stitchledger.engine import calcs_from, model_rows

_QUALITY_COST_ROWS_1 = model_rows(
    "quality",
    "audit-score|points_earned points_possible critical_findings:i=0|"
    "earned:decimal:points_earned,possible:decimal:points_possible,"
    "critical:integer:critical_findings|score=pct(earned, possible)|-|score_pct=score;"
    "grade='fail_critical' if critical > 0 else 'excellent' if score >= 90 else "
    "'acceptable' if score >= 75 else 'improvement_required' if score >= 60 else 'fail';"
    "critical_findings=critical|Weighted compliance score; critical findings cap the grade.",
    "sample-size|expected_rate_pct margin_pct z=1.96|"
    "expected_rate_pct:decimal:expected_rate_pct,margin_pct:decimal:margin_pct,z:decimal:z|"
    "rate=expected_rate_pct / 100;margin=margin_pct / 100;"
    "!2:out_of_range:expected rate in (0,100) and margin positive::"
    "not 0 < rate < 1 or margin <= 0;n=z * z * rate * (1 - rate) / (margin * margin)|-|"
    "sample_size=ceil(n);exact=v.quantize(n)|"
    "Sample size to estimate a defect rate within a margin (normal approx).",
    "measurement-tolerance|spec_cm actual_cm tolerance_cm|spec:positive:spec_cm,"
    "actual:decimal:actual_cm,tolerance:positive:tolerance_cm|deviation=actual - spec|pass "
    "fail abs(deviation) <= tolerance|deviation_cm=v.quantize(deviation, '0.01');"
    "deviation_pct=pct(deviation, spec);within_tolerance=abs(deviation) <= tolerance;"
    "margin_cm=v.quantize(tolerance - abs(deviation), '0.01')|One measurement against spec "
    "plus/minus tolerance, exact deviation..",
    "rework-cost|quantity:i minutes_each labour_rate_cents_per_minute:i "
    "material_cents_each:i=0|qty:integer+dec:quantity,minutes:decimal:minutes_each,"
    "rework_cost_rate:integer+dec:labour_rate_cents_per_minute,"
    "material:integer+dec:material_cents_each|rework_cost_total=qty * (minutes * "
    "rework_cost_rate + material)|-|rework_cost_cents=ceil(rework_cost_total);"
    "cost_per_piece_cents=ceil(rework_cost_total / qty) if qty else 0|Repair loop cost..",
    "inspection-cost|sample_size:i minutes_each inspector_rate_cents_per_minute:i lots:i=1|"
    "sample:integer+dec:sample_size,minutes:decimal:minutes_each,"
    "inspection_cost_rate:integer+dec:inspector_rate_cents_per_minute,lots:integer+dec:lots|"
    "inspection_cost_total=sample * minutes * inspection_cost_rate * lots|-|"
    "inspection_minutes=v.quantize(sample * minutes * lots);"
    "inspection_cost_cents=ceil(inspection_cost_total)|Inspector time and cost..",
    "first-pass-yield|inspected:i passed_first_time:i|inspected:integer:inspected,"
    "passed_first:integer:passed_first_time|!2:out_of_range:passed_first_time must be within "
    "inspected::inspected <= 0 or passed_first > inspected;rework=inspected - passed_first|"
    "='good' if passed_first * 100 >= inspected * 95 else 'watch' if passed_first * 100 >= "
    "inspected * 90 else 'poor'|first_pass_yield_pct=pct(Decimal(passed_first), "
    "Decimal(inspected));rework_units=rework;rework_pct=pct(Decimal(rework), "
    "Decimal(inspected))|Share of units passing inspection without rework, with rework load..",
    "shade-band|delta_e tolerance=1.5|delta:decimal:delta_e,tolerance:positive:tolerance|"
    "ratio=delta / tolerance|='pass' if ratio <= 1 else 'borderline' if ratio <= "
    "Decimal('1.25') else 'fail'|delta_e=v.quantize(delta, '0.01');"
    "tolerance=v.quantize(tolerance, '0.01');utilisation_pct=pct(delta, tolerance);"
    "band='invisible' if delta < 1 else 'slight' if delta < 2 else 'visible' if delta < 3.5 "
    "else 'obvious'|Delta-E shade verdict against buyer tolerance bands..",
    "escape-rate|packed_pieces:i escaped_defects:i|packed:positive_int+dec:packed_pieces,"
    "escaped:integer+dec:escaped_defects|-|-|escape_ppm=int((escaped * 1000000 / "
    "packed).to_integral_value());escape_pct=pct(escaped, packed)|Defects escaping endline "
    "inspection into packed cartons..",
)

QUALITY_COST_CALCS = calcs_from(__name__) + _QUALITY_COST_ROWS_1
