"""Fabric physical testing: tensile, tear, seam slippage, pilling, abrasion, dimensional
change, skew, bending, Martindale."""

from __future__ import annotations

from stitchledger.engine import calcs_from, model_rows

_FABRIC_PHYSICAL_ROWS_1 = model_rows(
    "quality",
    "spirality-skew|skew_cm width_cm tolerance_pct=3 direction:t=right|skew:decimal,"
    "width:positive,tolerance:positive,direction:text|!2:out_of_range:direction must "
    "be right, left or none:direction:direction not in ('right', 'left', 'none');"
    "skew_pct=pct(skew, width);angle=atan_degrees(skew / width)|='within_tolerance' if "
    "skew_pct <= tolerance else 'outside_tolerance'|skew_cm~=skew;skew_pct=skew_pct;"
    "twist_angle_degrees~0.001=angle;direction='none' if skew == 0 else direction|"
    "Garment twist (spirality) as skew percent and angle over width.",
    "tensile-strength-strip|breaking_force_n specimen_width_cm min_n_per_cm=15|"
    "force:positive,width:positive,minimum:positive|per_cm=force / width|pass fail "
    "per_cm >= minimum|strength_n_per_cm~=per_cm;strength_lbf_per_inch~=per_cm * "
    "Decimal('2.54') / Decimal('4.448');margin_pct=pct(per_cm - minimum, minimum);"
    "min_n_per_cm~=minimum|Strip tensile strength per centimetre of specimen "
    "width.~Buyers specify N/cm (or lbf/inch) so results compare across specimen "
    "widths, the margin against the stated minimum is the pass/fail quantity, stated "
    "beside the converted units.",
    "seam-slippage-load|load_at_opening_n min_load_n=60 opening_mm=6|load:positive,"
    "minimum:positive,opening:positive|-|pass fail load >= minimum|load_n~0.1=load;"
    "opening_mm~0.1=opening;margin_n~0.1=load - minimum;margin_pct=pct(load - minimum, "
    "minimum)|Seam slippage load at a stated seam opening against its minimum.~The "
    "test pulls a seam until it opens the stated millimetres, the load at that opening,"
    " not the breaking load, is what a wearer feels as a grin-through seam. Margin is "
    "stated so a borderline pass is visible before bulk fabric is cut.",
    "dimensional-change|length_before_cm length_after_cm width_before_cm "
    "width_after_cm tolerance_pct=3|length_before:positive,length_after:positive,"
    "width_before:positive,width_after:positive,tolerance:positive|"
    "length_pct=pct(length_after - length_before, length_before);"
    "width_pct=pct(width_after - width_before, width_before);area_before=length_before "
    "* width_before;area_after=length_after * width_after;within=abs(length_pct) <= "
    "tolerance and abs(width_pct) <= tolerance|within_tolerance outside_tolerance "
    "within|length_change_pct=length_pct;width_change_pct=width_pct;"
    "area_change_pct=pct(area_after - area_before, area_before);"
    "tolerance_pct~=tolerance;worst_direction='length' if abs(length_pct) >= "
    "abs(width_pct) else 'width'|Length and width dimensional change after washing, "
    "with area change.~Negative is shrinkage, positive is growth, the sign is kept "
    "because a fabric that grows in width and shrinks in length twists garments even "
    "when both numbers look small. Area change compounds the two directions exactly, "
    "not by adding percents.",
    "martindale-endpoint-margin|cycles_to_endpoint spec_cycles:i|cycles:positive_int,"
    "spec:positive_int|margin_pct=pct(Decimal(cycles - spec), Decimal(spec))|pass fail "
    "cycles >= spec|cycles_to_endpoint=cycles;spec_cycles=spec;margin_cycles=cycles - "
    "spec;margin_pct;grade='upholstery' if cycles >= 20000 else 'apparel' if cycles >= "
    "5000 else 'light'|Martindale abrasion cycles to endpoint against "
    "specification.~Endpoint is two broken threads in woven cloth, the margin over "
    "spec separates upholstery-grade cloth (tens of thousands of cycles) from apparel "
    "that merely passes. Cycles are counted, never estimated from mass loss.",
    "tear-strength-elmendorf|scale_reading pendulum_capacity_n plies:i=1|"
    "reading:positive,capacity:positive,plies:positive_int|"
    "!2:out_of_range:scale_reading is a percentage of capacity:scale_reading:reading > "
    "100;force=reading / 100 * capacity / plies|in_range change_pendulum Decimal(15) "
    "<= reading <= Decimal(85)|tear_force_n~0.001=force;tear_force_gf~0.1=force * "
    "Decimal('101.97');reading_pct~0.1=reading|Elmendorf tear force from scale reading "
    "and pendulum capacity.~The instrument reads percent of pendulum capacity, with "
    "multiple plies torn together the force divides by ply count. Reading outside "
    "15-85% of capacity is outside the accurate range and the verdict says to change "
    "pendulum rather than trust the number.",
    "abrasion-mass-loss|initial_mass_g final_mass_g cycles:i|initial:positive,"
    "final:decimal,cycles:positive_int|!2:out_of_range:final_mass_g must be within "
    "initial_mass_g:final_mass_g:final < 0 or final > initial;loss_g=initial - final;"
    "loss_pct=pct(loss_g, initial)|='low_loss' if loss_pct <= 2 else 'moderate_loss' "
    "if loss_pct <= 5 else 'high_loss'|mass_loss_g~0.001=loss_g;mass_loss_pct=loss_pct;"
    "mg_per_1000_cycles~0.001=loss_g * 1000 / cycles * 1000;remaining_pct=pct(final, "
    "initial)|Abrasion mass loss percent and milligrams per thousand cycles..",
    "fabric-bending-stiffness|bending_length_cm gsm|bending:positive,gsm:positive|"
    "rigidity=Decimal('0.1') * gsm * bending ** 3|='limp' if rigidity < 100 else "
    "'standard' if rigidity <= 1000 else 'boardy'|bending_length_cm~=bending;"
    "flexural_rigidity_mg_cm~0.1=rigidity;drape_index~=Decimal(1000) / (1000 + "
    "rigidity) * 100|Flexural rigidity from bending length and fabric weight.~Shirley "
    "stiffness: rigidity G = 0.1 x GSM x bending length cubed (mg.cm), the cantilever "
    "relation behind drape judgement. The cube is why a small bending-length change "
    "transforms hand feel, the verdict bands separate limp, standard and boardy cloth.",
    "pilling-grade-assess|pilling_grade cycles:i min_grade=3|grade:decimal,"
    "cycles:positive_int,minimum:decimal|!2:out_of_range:pilling_grade must be 1 to 5 "
    "in half steps:pilling_grade:not Decimal(1) <= grade <= Decimal(5) or grade * 2 != "
    "(grade * 2).to_integral_value();points_lost=Decimal(5) - grade|pass fail grade >= "
    "minimum|pilling_grade~0.1=grade;cycles;"
    "cycles_per_grade_point=v.quantize(Decimal(cycles) / points_lost) if points_lost "
    "else None;grade_margin~0.1=grade - minimum|Pilling grade after a stated "
    "Martindale cycle count.~Grade 5 is no pilling, grade 1 severe surface change. The "
    "cycle count is part of the result -- grade 4 at 2000 cycles and grade 4 at 7000 "
    "cycles are different fabrics -- so cycles per grade point lost is stated as a "
    "rough durability index.",
)

FABRIC_PHYSICAL_CALCS = calcs_from(__name__) + _FABRIC_PHYSICAL_ROWS_1
