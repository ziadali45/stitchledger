"""Depth outcomes: boundaries, refusals and exact values.

This suite pins behaviour at the edges the family suites state only
in passing: half-up rounding at exact halves, parser refusals that
must stay typed, and calculator answers one unit past a threshold.
Expected values are stated from the arithmetic itself (published
normal quantiles, known arctangents, hand-checked break-even and
EOQ roots), so a failure names a real regression, not a reshuffle.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from tests.conftest import assert_calc_refusal, calc_cases, calc_refusals, calc_rows, refusal_rows
from tests.conftest import refused_call as depth_refused_call

from stitchledger import calc_expr, validate
from stitchledger.engine import run_calc

# Text, code and email gates: trimming is stated, controls refuse.

TEXT_ACCEPTED = (
    ("  Northwind Traders  ", "buyer_name", "Northwind Traders"),
    ("tab\tinside", "note_text", "tab\tinside"),
    ("line one\nline two", "address_block", "line one\nline two"),
    ("x" * 200, "longest_name", "x" * 200),
    ("  multi   spaces   kept  ", "spaced_name", "multi   spaces   kept"),
)

OPTIONAL_TEXT_ACCEPTED = (
    ("", "empty_note", ""),
    ("  ", "blank_note_refused_below", None),
    ("  care label  ", "care_note", "care label"),
)

CODE_ACCEPTED = (
    ("PO-1", "PO-1"),
    ("A", "A"),
    ("ST_100.2/B", "ST_100.2/B"),
    ("a" * 64, "a" * 64),
    ("  R-77  ", "R-77"),
)

EMAIL_ACCEPTED = (("orders@example.com", "orders@example.com"), ("a@b.co", "a@b.co"))


def test_text_gates_trim_and_keep_inner_shape() -> None:
    """Required text trims only the ends; inner tabs and newlines stay.

    The 200-character row sits exactly on the stated ceiling, so an
    off-by-one in the length gate fails here rather than in a create.
    """
    for raw_text, text_field, trimmed_text in TEXT_ACCEPTED:
        assert validate.require_text(raw_text, text_field) == trimmed_text, text_field
    for optional_raw, optional_field, optional_expected in OPTIONAL_TEXT_ACCEPTED:
        if optional_expected is None:
            blank_error = depth_refused_call(validate.optional_text, optional_raw, optional_field)
            assert blank_error.code == "blank_field", optional_field
        else:
            assert validate.optional_text(optional_raw, optional_field) == optional_expected
    for raw_code, accepted_code in CODE_ACCEPTED:
        assert validate.require_code(raw_code) == accepted_code, raw_code
    for raw_email, accepted_email in EMAIL_ACCEPTED:
        assert validate.require_email(raw_email) == accepted_email, raw_email


TEXT_REFUSED = (
    ("", "empty_name", "blank_field"),
    ("bad\x00name", "nul_name", "control_character"),
    ("bad\x07name", "bell_name", "control_character"),
    ("bad\x7fname", "del_name", "control_character"),
    ("x" * 201, "overlong_name", "field_too_long"),
)

CODE_REFUSED = (
    ("-PO-1", "bad_code"),
    ("PO 1", "bad_code"),
    ("a" * 65, "field_too_long"),
    ("", "blank_field"),
    ("   ", "blank_field"),
)

EMAIL_REFUSED = (
    ("plainaddress", "bad_email"),
    ("missing-dot@example", "bad_email"),
    ("@example.com", "bad_email"),
    (" \t ", "blank_field"),
)


def test_text_code_email_refusals_stay_typed() -> None:
    """Every malformed identity input refuses with its stable code.

    Exit code 2 marks unusable input; a bare ValueError or a silent
    trim-to-empty would break the CLI error contract downstream.
    """
    for refused_text, refused_field, refused_code in TEXT_REFUSED:
        text_error = depth_refused_call(validate.require_text, refused_text, refused_field)
        assert (text_error.code, text_error.exit_code) == (refused_code, 2), refused_field
        assert text_error.details["field"] == refused_field
    for refused_code_value, code_refusal in CODE_REFUSED:
        code_error = depth_refused_call(validate.require_code, refused_code_value)
        assert code_error.code == code_refusal, refused_code_value
    for refused_email, email_refusal in EMAIL_REFUSED:
        email_error = depth_refused_call(validate.require_email, refused_email)
        assert email_error.code == email_refusal, refused_email
    short_limit_error = depth_refused_call(validate.require_text, "abcd", "short_field", max_len=3)
    assert short_limit_error.code == "field_too_long"
    assert validate.require_text("abc", "short_field", max_len=3) == "abc"


# Integer and decimal parsers: plain notation only, exact magnitudes.

INT_ACCEPTED = (
    (0, "zero_count", 0),
    ("42", "text_count", 42),
    (" 42 ", "padded_count", 42),
    ("+42", "signed_count", 42),
    (10**18 - 1, "largest_count", 10**18 - 1),
    (-(10**18 - 1), "smallest_count", -(10**18 - 1)),
    ("999999999999999999", "eighteen_digits", 999999999999999999),
)

INT_REFUSED = (
    (True, "bool_count"),
    (10**18, "too_large_count"),
    (-(10**18), "too_small_count"),
    ("1000000000000000000", "nineteen_digits"),
    ("4.0", "decimal_count"),
    ("1_000", "underscore_count"),
    ("  ", "blank_count"),
)


def test_integer_parser_accepts_plain_forms_only() -> None:
    """Integers parse from int or plain signed text, capped at 18 digits.

    Booleans refuse even though Python subclasses them from int, and
    the cap keeps a paste error from becoming a ledger quantity.
    """
    for int_raw, int_field, int_expected in INT_ACCEPTED:
        assert validate.parse_int(int_raw, int_field) == int_expected, int_field
    for int_bad, int_bad_field in INT_REFUSED:
        int_error = depth_refused_call(validate.parse_int, int_bad, int_bad_field)
        assert int_error.code == "bad_integer", int_bad_field
        assert int_error.exit_code == 2, int_bad_field


INT_RANGE_CASES = (
    ("bp_at_zero", 0, 0, 10_000, 0),
    ("bp_at_full", 10_000, 0, 10_000, 10_000),
    ("hour_last", 23, 0, 23, 23),
)

INT_RANGE_REFUSED = (("bp_below_zero", -1, 0, 10_000), ("bp_above_full", 10_001, 0, 10_000))


def test_integer_ranges_include_both_endpoints() -> None:
    """Range gates are inclusive; one past either end refuses.

    Basis-point fields live on 0..10000, so both endpoints are real
    factory values (no wastage, total wastage), never errors.
    """
    for range_field, range_raw, range_low, range_high, range_expected in INT_RANGE_CASES:
        ranged = validate.int_range(range_raw, range_field, range_low, range_high)
        assert ranged == range_expected, range_field
    for over_field, over_raw, over_low, over_high in INT_RANGE_REFUSED:
        over_error = depth_refused_call(
            validate.int_range, over_raw, over_field, over_low, over_high
        )
        assert over_error.code == "out_of_range", over_field
    assert validate.int_ranges(horizon=(12, 1, 52), crews=(3, 1, 9)) == (12, 3)
    assert validate.positive_int(1, "first_piece") == 1
    assert validate.nonnegative_int(0, "zero_pieces") == 0
    assert validate.positive_int(10_000_000, "ceiling_pieces") == 10_000_000
    zero_positive = depth_refused_call(validate.positive_int, 0, "zero_positive")
    assert zero_positive.code == "out_of_range"
    past_ceiling = depth_refused_call(validate.nonnegative_int, 10_000_001, "past_ceiling")
    assert past_ceiling.code == "out_of_range"
    custom_ceiling = depth_refused_call(validate.positive_int, 51, "custom_ceiling", high=50)
    assert custom_ceiling.code == "out_of_range"


DECIMAL_ACCEPTED = (
    ("12.5", "half_metres", "12.5"),
    (".5", "leading_dot", "0.5"),
    ("-0", "minus_zero_decimal", "-0"),
    (" 12.50 ", "padded_decimal", "12.50"),
    (Decimal("3.140"), "decimal_passthrough", "3.140"),
    ("0.000000000000000000000000000001", "tiny_decimal", "1E-30"),
    ("123456789012345678901234567890", "thirty_digits", "123456789012345678901234567890"),
)

DECIMAL_REFUSED = (
    ("1e3", "scientific_decimal"),
    ("1_000", "underscore_decimal"),
    ("inf", "infinite_decimal"),
    (True, "bool_decimal"),
    ("1234567890123456789012345678901", "thirty_one_digits"),
    (Decimal("Infinity"), "decimal_infinity"),
)


def test_decimal_parser_keeps_plain_notation_exact() -> None:
    """Decimals accept plain notation and keep stated scale intact.

    Scientific and underscore forms refuse so stored text always
    reads back as the quantity that was stated, digit for digit.
    """
    for dec_raw, dec_field, dec_expected in DECIMAL_ACCEPTED:
        assert str(validate.parse_decimal(dec_raw, dec_field)) == dec_expected, dec_field
    for dec_bad, dec_bad_field in DECIMAL_REFUSED:
        dec_error = depth_refused_call(validate.parse_decimal, dec_bad, dec_bad_field)
        assert dec_error.code == "bad_decimal", dec_bad_field
        assert dec_error.exit_code == 2, dec_bad_field


DECIMAL_RANGE_CASES = (
    ("gsm_low_edge", "50", "50", "400", False, "50"),
    ("gsm_high_edge", "400", "50", "400", False, "400"),
    ("shrinkage_zero_allowed", "0", "0", "30", True, "0"),
)

DECIMAL_RANGE_REFUSED = (
    ("gsm_below", "49.999", "50", "400", False),
    ("gsm_above", "400.001", "50", "400", False),
    ("zero_not_stated", "0", "0", "30", False),
)


def test_decimal_ranges_state_zero_explicitly() -> None:
    """A zero lower bound means positive unless zero is declared real.

    Shrinkage of exactly zero is a measurement; an unstated quantity
    of zero is an absence, and the two must not collapse together.
    """
    for band_field, band_raw, band_low, band_high, band_zero, band_expected in DECIMAL_RANGE_CASES:
        banded = validate.decimal_range(
            band_raw, band_field, band_low, band_high, allow_zero=band_zero
        )
        assert str(banded) == band_expected, band_field
    for out_field, out_raw, out_low, out_high, out_zero in DECIMAL_RANGE_REFUSED:
        out_error = depth_refused_call(
            validate.decimal_range, out_raw, out_field, out_low, out_high, allow_zero=out_zero
        )
        assert out_error.code == "out_of_range", out_field
    paired = validate.decimal_ranges(width=("180", "50", "400"), shrink=("0", "0", "30", True))
    assert paired == (Decimal("180"), Decimal("0"))


MONEY_ACCEPTED = (
    ("0.01", "one_cent", 1),
    ("12.34", "typical_price", 1234),
    ("12", "whole_price", 1200),
    ("99999999.99", "largest_price", 9_999_999_999),
    ("100000000.00", "money_ceiling", 10_000_000_000),
)

MONEY_REFUSED = (
    ("12.345", "fractional_cent_price", "fractional_cents"),
    ("0.001", "tenth_cent_price", "fractional_cents"),
)


def test_money_parsing_refuses_fractional_cents() -> None:
    """Money lands in exact integer cents; fractional cents refuse.

    Rounding a stated price would invent or destroy a fraction of a
    cent on every garment, so the parser refuses instead of rounding.
    """
    for money_raw, money_field, money_cents in MONEY_ACCEPTED:
        assert validate.parse_money_cents(money_raw, money_field) == money_cents, money_field
    for money_bad, money_bad_field, money_code in MONEY_REFUSED:
        money_error = depth_refused_call(validate.parse_money_cents, money_bad, money_bad_field)
        assert money_error.code == money_code, money_bad_field
    assert validate.money_range("0.01", "smallest_charge") == 1
    assert validate.money_range("0", "free_charge", allow_zero=True) == 0
    assert validate.money_range("100000000.00", "ceiling_charge") == 10_000_000_000
    zero_charge = depth_refused_call(validate.money_range, "0", "zero_charge")
    assert zero_charge.code == "out_of_range"
    negative_charge = depth_refused_call(validate.money_range, "-0.01", "negative_charge")
    assert negative_charge.code == "out_of_range"
    past_money_ceiling = depth_refused_call(
        validate.money_range, "100000000.01", "past_money_ceiling"
    )
    assert past_money_ceiling.code == "out_of_range"


FORMAT_MONEY_CASES = (
    (0, "0.00"),
    (1, "0.01"),
    (100, "1.00"),
    (123456, "1234.56"),
    (-1, "-0.01"),
    (-123456, "-1234.56"),
    (10_000_000_000, "100000000.00"),
)


def test_format_money_pads_and_signs_exactly() -> None:
    """Cents render with two fraction digits and a leading sign only.

    Negative sub-dollar amounts keep the sign on the zero whole part,
    so a credit of five cents never reads as a charge.
    """
    for cents_value, money_text in FORMAT_MONEY_CASES:
        assert validate.format_money(cents_value) == money_text, cents_value
        assert validate.parse_money_cents(money_text, "round_trip") == cents_value


# Dates, choices, basis points and the shared rounding rules.

DATE_ACCEPTED = (
    ("2026-03-31", date(2026, 3, 31)),
    ("2024-02-29", date(2024, 2, 29)),
    ("2200-12-31", date(2200, 12, 31)),
    (" 2026-01-05 ", date(2026, 1, 5)),
    (date(2026, 6, 15), date(2026, 6, 15)),
)

DATE_REFUSED = (
    "2026-02-29",
    "1900-02-29",
    "2026-13-01",
    "20260331",
    "2026-W14-2",
    "1899-12-31",
    "2201-01-01",
    "",
    datetime(2026, 3, 31, 9, 0),
)


def test_dates_are_strict_canonical_days() -> None:
    """Only YYYY-MM-DD inside 1900..2200 parses; datetimes refuse.

    Compact and week dates would break the string comparisons boards
    rely on, and a datetime carries a time the ledger never stated.
    """
    for date_raw, date_expected in DATE_ACCEPTED:
        assert validate.parse_date(date_raw, "ship_date") == date_expected, date_raw
    for date_bad in DATE_REFUSED:
        date_error = depth_refused_call(validate.parse_date, date_bad, "ship_date")
        assert date_error.code == "bad_date", date_bad


CHOICE_CASES = (("sea", ("sea", "air", "road"), "sea"),)

CHOICE_REFUSED = (("rail", ("sea", "air", "road")), ("", ("sea", "air")))


def test_choices_match_exactly_after_trimming() -> None:
    """Choice fields trim padding but never fold case or guess synonyms.

    A stored ``SEA`` would split every board grouping by method, so
    the gate refuses it at entry instead of normalising silently.
    """
    for choice_raw, choice_set, choice_expected in CHOICE_CASES:
        assert validate.require_choice(choice_raw, "method", choice_set) == choice_expected
    for choice_bad, choice_bad_set in CHOICE_REFUSED:
        choice_error = depth_refused_call(
            validate.require_choice, choice_bad, "method", choice_bad_set
        )
        assert choice_error.code in ("bad_choice", "blank_field"), choice_bad


BP_CASES = ((0, "0"), (2500, "0.25"), (9999, "0.9999"), (10_000, "1"))

BP_REFUSED = (-1, 10_001, "12.5", True, "full")


def test_basis_points_convert_without_float_drift() -> None:
    """Basis points become exact Decimal fractions, endpoints included.

    9999bp is 0.9999 exactly; routing through a binary float would
    state a longer tail and drift every efficiency figure.
    """
    for bp_raw, bp_fraction_text in BP_CASES:
        assert str(validate.bp_fraction(bp_raw, "efficiency_bp")) == bp_fraction_text
        assert validate.bp_range(bp_raw, "efficiency_bp") == int(bp_raw)
    for bp_bad in BP_REFUSED:
        bp_error = depth_refused_call(validate.bp_fraction, bp_bad, "efficiency_bp")
        assert bp_error.exit_code == 2, bp_bad


ESCAPE_LIKE_CASES = (
    ("plain", "plain"),
    ("100%", "100\\%"),
    ("a_b", "a\\_b"),
    ("%_\\", "\\%\\_\\\\"),
    ("50%_off\\today", "50\\%\\_off\\\\today"),
)


def test_escape_like_makes_search_text_literal() -> None:
    """LIKE wildcards in buyer search text match themselves only.

    The backslash escapes first; escaping percent first would double
    the inserted backslashes and reopen the wildcard it just closed.
    """
    for like_raw, like_escaped in ESCAPE_LIKE_CASES:
        assert validate.escape_like(like_raw) == like_escaped, like_raw


QUANTIZE_CASES = (
    ("2.345", "0.01", "2.35"),
    ("2.335", "0.01", "2.34"),
    ("-2.345", "0.01", "-2.35"),
    ("2.5", "1", "3"),
    ("-2.5", "1", "-3"),
    ("1.23455", "0.0001", "1.2346"),
    ("99.995", "0.01", "100.00"),
    ("0", "0.01", "0.00"),
)

PERCENT_TEXT_CASES = (
    (1, 8, "12.50"),
    (2, 3, "66.67"),
    (1, 3, "33.33"),
    (50, 50, "100.00"),
    (1, 160, "0.63"),
    (5, 0, "0.00"),
)


def test_half_up_rounding_at_exact_halves() -> None:
    """Exact halves round away from zero, matching SQL dec_round.

    Half-even would round 2.345 down to 2.34 and put calculator,
    domain and report arithmetic in disagreement at the boundary.
    """
    for quant_raw, quant_places, quant_expected in QUANTIZE_CASES:
        quantized = validate.quantize(Decimal(quant_raw), quant_places)
        assert str(quantized) == quant_expected, quant_raw
    for pct_part, pct_whole, pct_expected in PERCENT_TEXT_CASES:
        assert validate.percent_text(pct_part, pct_whole) == pct_expected, (pct_part, pct_whole)
    assert validate.percent_text(3, 0, zero="n/a") == "n/a"
    assert validate.percent_text(3, -1, zero="—") == "—"


# Shared calculator arithmetic against published mathematical values.

PCT_CASES = (
    ("1", "8", "12.50"),
    ("2", "3", "66.67"),
    ("1", "3", "33.33"),
    ("9", "8", "112.50"),
    ("1", "160", "0.63"),
    ("12345", "100000", "12.35"),
)

RATIO_CASES = (
    ("1", "3", "0.0001", "0.3333"),
    ("2", "3", "0.0001", "0.6667"),
    ("355", "113", "0.0001", "3.1416"),
    ("1", "8", "0.01", "0.13"),
    ("-1", "8", "0.01", "-0.13"),
    ("0", "9", "0.0001", "0.0000"),
)

CEIL_FLOOR_CASES = (
    ("0", 0, 0),
    ("0.1", 1, 0),
    ("1", 1, 1),
    ("-0.1", 0, -1),
    ("-1", -1, -1),
    ("123456789.5", 123456790, 123456789),
)


def test_pct_ratio_and_whole_unit_rounding() -> None:
    """Percent and ratio quantize half-up; ceil/floor face the right way.

    Negative halves round away from zero in pct/ratio, while ceil of
    a negative fraction moves toward zero and floor away from it.
    """
    for pct_num, pct_den, pct_value in PCT_CASES:
        assert str(calc_expr.pct(Decimal(pct_num), Decimal(pct_den))) == pct_value
    for ratio_num, ratio_den, ratio_places, ratio_value in RATIO_CASES:
        ratio_result = calc_expr.ratio(Decimal(ratio_num), Decimal(ratio_den), ratio_places)
        assert str(ratio_result) == ratio_value, (ratio_num, ratio_den)
    for whole_raw, ceil_expected, floor_expected in CEIL_FLOOR_CASES:
        assert calc_expr.ceil(Decimal(whole_raw)) == ceil_expected, whole_raw
        assert calc_expr.floor(Decimal(whole_raw)) == floor_expected, whole_raw
    pct_zero_error = depth_refused_call(calc_expr.pct, Decimal(1), Decimal(0))
    assert pct_zero_error.code == "division_by_zero"
    ratio_zero_error = depth_refused_call(calc_expr.ratio, Decimal(1), Decimal(0))
    assert ratio_zero_error.code == "division_by_zero"


BATH_CASES = (("125", "8", "1000"), ("62.5", "6.4", "400.00"), ("1000", "4.5", "4500.0"))

TEX_CASES = (
    ("10", "59.0540"),
    ("16", "36.9088"),
    ("20", "29.5270"),
    ("30", "19.6847"),
    ("7", "84.3629"),
    ("12.5", "47.2432"),
)


def test_bath_volume_and_yarn_count_conversion() -> None:
    """Bath litres multiply weight by liquor ratio; tex inverts Ne.

    Tex is grams per kilometre, so a finer count (higher Ne) must
    answer a smaller tex; the table pins that direction exactly.
    """
    for fabric_kg, liquor_ratio, bath_expected in BATH_CASES:
        bath_result = calc_expr.bath_litres(Decimal(fabric_kg), Decimal(liquor_ratio))
        assert str(bath_result) == bath_expected, fabric_kg
    for ne_count, tex_expected in TEX_CASES:
        tex_result = calc_expr.tex_from_ne(Decimal(ne_count)).quantize(Decimal("0.0001"))
        assert str(tex_result) == tex_expected, ne_count


POISSON_CASES = (
    (80, 3, "0.025", "0.857123"),
    (80, 7, "0.025", "0.998903"),
    (125, 5, "0.04", "0.615961"),
    (200, 7, "0.015", "0.988095"),
    (50, 0, "0.02", "0.367879"),
    (315, 10, "0.01", "0.999563"),
    (100, 0, "0", "1.000000"),
    (0, 0, "0.05", "1.000000"),
)


def test_poisson_acceptance_matches_published_tables() -> None:
    """Acceptance probabilities match the Poisson CDF at lambda=n*p.

    The zero-rate rows answer exactly one: a defect-free process is
    accepted with certainty, never 0.999999 through series drift.
    """
    for sample_n, accept_c, defect_rate, accept_prob in POISSON_CASES:
        poisson_result = calc_expr.poisson_acceptance(sample_n, accept_c, Decimal(defect_rate))
        assert str(poisson_result.quantize(Decimal("0.000001"))) == accept_prob, sample_n


NORMAL_QUANTILE_CASES = (
    ("0.000001", "-4.753424"),
    ("0.001", "-3.090232"),
    ("0.025", "-1.959964"),
    ("0.05", "-1.644854"),
    ("0.25", "-0.674490"),
    ("0.5", "0.000000"),
    ("0.75", "0.674490"),
    ("0.95", "1.644854"),
    ("0.975", "1.959964"),
    ("0.999", "3.090232"),
    ("0.999999", "4.753424"),
)


def test_normal_quantile_matches_published_z_values() -> None:
    """Quantiles match published z tables across all three branches.

    Rows straddle the 0.02425 branch seams and mirror around 0.5, so
    a sign slip in either tail branch fails against its mirror row.
    """
    for probability_text, z_expected in NORMAL_QUANTILE_CASES:
        z_result = calc_expr.normal_quantile(Decimal(probability_text))
        assert str(z_result.quantize(Decimal("0.000001"))) == z_expected, probability_text
    for bad_probability in ("0", "1", "-0.5", "1.5", "2"):
        prob_error = depth_refused_call(calc_expr.normal_quantile, Decimal(bad_probability))
        assert prob_error.code == "bad_probability", bad_probability


ATAN_CASES = (
    ("0", "0.000000"),
    ("0.5", "26.565051"),
    ("0.5773502691896258", "30.000000"),
    ("1", "45.000000"),
    ("1.7320508075688772", "60.000000"),
    ("2", "63.434949"),
    ("10", "84.289407"),
    ("-1", "-45.000000"),
)


def test_atan_degrees_known_angles_and_sign() -> None:
    """Arctangent answers known angles in degrees, sign following input.

    Ratios above one take the complement branch; the 2 and 0.5 rows
    must sum to ninety degrees, which pins both branches at once.
    """
    for atan_ratio, angle_expected in ATAN_CASES:
        angle_result = calc_expr.atan_degrees(Decimal(atan_ratio))
        assert str(angle_result.quantize(Decimal("0.000001"))) == angle_expected, atan_ratio
    complement_sum = calc_expr.atan_degrees(Decimal(2)) + calc_expr.atan_degrees(Decimal("0.5"))
    assert str(complement_sum.quantize(Decimal("0.000001"))) == "90.000000"


def test_paired_lengths_and_declared_constants() -> None:
    """Paired lists refuse on mismatch; declared constants stay exact.

    Model rows reference these constants by name, so a silent edit to
    a conversion factor would move every calculator that states it.
    """
    assert calc_expr.paired_lengths([Decimal(1), Decimal(2)], [3, 4], "sizes/quantities") == 2
    assert calc_expr.paired_lengths([], [], "empty pair") == 0
    mismatch_error = depth_refused_call(
        calc_expr.paired_lengths, [Decimal(1)], [1, 2], "sizes/quantities"
    )
    assert mismatch_error.code == "length_mismatch"
    assert "1 != 2" in mismatch_error.message
    assert Decimal("590.54") == calc_expr.TEX_PER_NE
    assert Decimal("4.186") == calc_expr.WATER_KJ_PER_LITRE_DEGREE
    assert Decimal("2.257") == calc_expr.STEAM_MJ_PER_KG
    assert Decimal(3600) == calc_expr.KJ_PER_KWH
    assert Decimal("39.3701") == calc_expr.PER_METRE
    assert Decimal("2.54") == calc_expr.CM_PER_INCH
    assert Decimal("3.141592653589793") == calc_expr.PI
    declared_constant_names = (
        "TEX_PER_NE WATER_KJ_PER_LITRE_DEGREE STEAM_MJ_PER_KG KJ_PER_KWH "
        "PER_METRE PI CM_PER_INCH GREY_SCALE_DELTA_E"
    )
    assert set(calc_expr.MODEL_CONSTANTS) == set(declared_constant_names.split())
    grey_grades = [Decimal(text) for text in ("5", "4.5", "4", "3.5", "3", "2.5", "2", "1.5", "1")]
    grey_deltas = [calc_expr.GREY_SCALE_DELTA_E[grade] for grade in grey_grades]
    assert grey_deltas == [
        Decimal(text) for text in ("0.0", "0.8", "1.7", "2.5", "3.4", "4.8", "6.8", "9.6", "13.6")
    ]
    assert grey_deltas == sorted(grey_deltas)


# Calculator boundaries: verdicts flip one unit past the threshold.

FINANCE_DEPTH_CASES = calc_rows(
    "break-even|price_cents,variable_cost_cents,fixed_cost_cents",
    "850;610;1200000|break_even_pieces=5000;contribution_cents=240",
    "1000;1;999999|break_even_pieces=1001;contribution_cents=999",
    "2;1;1|break_even_pieces=1;contribution_cents=1",
    "450;449;240000|break_even_pieces=240000;contribution_cents=1",
    "margin-of-safety|break_even_pieces,price_cents,actual_pieces",
    "10000;850;15000|buffer_pieces=5000;buffer_pct=33.33;verdict=safe",
    "10000;850;10000|buffer_pieces=0;buffer_pct=0.00;verdict=below_break_even",
    "4999;2000;5000|buffer_pieces=1;buffer_pct=0.02;verdict=safe",
    "12344;77;12345|buffer_pieces=1;buffer_pct=0.01;buffer_revenue_cents=77;verdict=safe",
)


@calc_cases(FINANCE_DEPTH_CASES, "finance")
def test_finance_calculator_depth_outcomes() -> None:
    """Break-even ceilings and the safety buffer at exactly zero.

    999999 fixed cents over 999 contribution needs 1001 pieces, not
    1000: the ceiling is the whole point of a break-even answer.
    """


PLANNING_DEPTH_CASES = calc_rows(
    "safety-stock|daily_demand_sd,lead_time_days,z",
    "12.5;9;1.65|safety_stock_units=62;exact_units=61.88",
    "12.5;9;2.33|safety_stock_units=88;exact_units=87.38",
    "0;9;1.65|safety_stock_units=0;exact_units=0.00",
    "7.25;4;~|safety_stock_units=24;exact_units=23.93",
    "reorder-point|lead_time_days,safety_stock,daily_usage",
    "6;300;120.5|reorder_point=1023.00;lead_time_demand=723.00",
    "6;~;120.5|reorder_point=723.00;lead_time_demand=723.00",
    "0;50;10|reorder_point=50.00;lead_time_demand=0.00",
    "eoq|order_cost_cents,holding_cost_cents_per_unit_year,annual_demand",
    "4500;180;12000|eoq_units=775;orders_per_year=15.49",
    "500;500;1000|eoq_units=45;orders_per_year=22.36",
    "30000;240;250000|eoq_units=7906;orders_per_year=31.62",
    "absenteeism-cover|absence_bp,operators_required",
    "800;40|roster_operators=44;floaters=4",
    "0;40|roster_operators=40;floaters=0",
    "2500;40|roster_operators=54;floaters=14",
    "400;25|roster_operators=27;floaters=2",
    "9999;60|roster_operators=600000;floaters=599940",
)


@calc_cases(PLANNING_DEPTH_CASES, "planning")
def test_planning_calculator_depth_outcomes() -> None:
    """Safety stock, reorder point, EOQ and absence cover ceilings.

    Each answer ceilings to whole units: 61.88 safety units stock
    62, and a 9999bp absence rate states its absurd roster plainly
    instead of clamping it into a plausible-looking lie.
    """


QUALITY_DEPTH_CASES = calc_rows(
    "aql-plan|aql,lot_size",
    "2.5;1000|code_letter=J;sample_size=80;accept_no=7;reject_no=8;aql=2.5",
    "2.5;90|code_letter=E;sample_size=13;accept_no=1;reject_no=2",
    "2.5;91|code_letter=F;sample_size=20;accept_no=2;reject_no=3",
    "aql-verdict|aql,defects_found,lot_size",
    "2.5;7;1000|accept_no=7;reject_no=8;verdict=accept",
    "2.5;8;1000|accept_no=7;reject_no=8;verdict=reject",
    "1.0;3;1000|accept_no=3;reject_no=4;verdict=accept",
    "2.5;14;10000|code_letter=L;sample_size=200;verdict=accept",
    "2.5;15;10000|code_letter=L;sample_size=200;verdict=reject",
    "acceptance-probability|accept_no,defect_rate_pct,sample_size",
    "3;2.5;80|lambda=2.0000;acceptance_probability=0.8571;producer_risk_pct=14.29",
    "7;2.5;80|lambda=2.0000;acceptance_probability=0.9989;producer_risk_pct=0.11",
    "5;4;125|lambda=5.0000;acceptance_probability=0.6160;producer_risk_pct=38.40",
    "0;2;50|lambda=1.0000;acceptance_probability=0.3679;producer_risk_pct=63.21",
    "aoq|sample_size,accept_no,defect_rate_pct,lot_size",
    "80;3;2.5;1000|acceptance_probability=0.8571;aoq_pct=1.9714;screening_share_pct=14.29",
    "80;3;0.5;1000|acceptance_probability=0.9992;aoq_pct=0.4596;screening_share_pct=0.08",
    "125;5;4;5000|acceptance_probability=0.6160;aoq_pct=2.4022;screening_share_pct=38.40",
    "50;1;6.5;300|acceptance_probability=0.1648;aoq_pct=0.8926;screening_share_pct=83.52",
    "200;7;1.5;10000|acceptance_probability=0.9881;aoq_pct=1.4525;screening_share_pct=1.19",
    "abrasion-cycle-margin|min_cycles,cycles",
    "20000;25000|margin_cycles=5000;margin_pct_of_min=25.00;verdict=abrasion_held",
    "20000;20000|margin_cycles=0;margin_pct_of_min=0.00;verdict=abrasion_held",
    "20000;19999|margin_cycles=-1;margin_pct_of_min=-0.01;verdict=abrasion_weak",
    "10000;9999|margin_cycles=-1;margin_pct_of_min=-0.01;verdict=abrasion_weak",
    "approval-buffer|days_to_cutting,expected_approval_days,production_window_days",
    "30;12;45|buffer_days=18;buffer_pct_of_window=40.00;verdict=safe",
    "12;12;45|buffer_days=0;buffer_pct_of_window=0.00;verdict=tight",
    "11;12;45|buffer_days=-1;buffer_pct_of_window=-2.22;verdict=cutting_at_risk",
)


@calc_cases(QUALITY_DEPTH_CASES, "quality")
def test_quality_calculator_depth_outcomes() -> None:
    """AQL accept/reject edges, AOQ screening and margin verdicts.

    Defects exactly at the accept number accept; one more rejects.
    Lot 90 and 91 straddle a code-letter seam in the sampling table.
    """


PRODUCTION_DEPTH_CASES = calc_rows(
    "overtime-cost|hourly_rate_cents,multiplier,operators,overtime_hours",
    "1800;1.5;24;12.5|overtime_cost_cents=810000;premium_cents=270000",
    "1800;2;24;12.5|overtime_cost_cents=1080000;premium_cents=540000",
    "999;~;1;0.5|overtime_cost_cents=750;premium_cents=250;overtime_cost_usd=7.50",
    "1325;1.75;13;7.75|overtime_cost_cents=233615;premium_cents=100121",
    "machine-utilisation|machines,shift_minutes,downtime_minutes_per_machine",
    "40;480;36|utilisation_pct=92.50;lost_machine_minutes=1440.00",
    "40;480;0|utilisation_pct=100.00;running_machine_minutes=19200.00",
    "40;480;480|utilisation_pct=0.00;running_machine_minutes=0.00",
    "12;~;60|utilisation_pct=87.50;available_machine_minutes=5760.00",
)


@calc_cases(PRODUCTION_DEPTH_CASES, "production")
def test_production_calculator_depth_outcomes() -> None:
    """Overtime premium splits and utilisation at both extremes.

    Zero downtime states 100.00 and a fully stopped shift 0.00;
    neither extreme clamps, errors, or rounds into the other.
    """


LOGISTICS_DEPTH_CASES = calc_rows(
    "air-freight-chargeable-weight|pieces,length_cm,width_cm,height_cm,"
    "actual_kg_per_piece,rate_cents_per_kg,divisor",
    "500;60;40;40;8;320;~|chargeable_kg_per_piece=16.0000;basis=volumetric;"
    "freight_charge_cents=2560000;verdict=repack_worthwhile",
    "500;60;40;40;20;320;~|chargeable_kg_per_piece=20.0000;basis=actual;"
    "freight_charge_cents=3200000;verdict=packing_density_ok",
    "1;10;10;10;0.1;999;~|chargeable_total_kg=0.1667;freight_charge_cents=167",
    "2000;45;35;25;6.25;275;~|chargeable_total_kg=13125.0000;freight_charge_cents=3609375",
    "120;55;40;35;12.8;390;~|volumetric_kg_per_piece=12.8333;chargeable_total_kg=1540.0000",
    "amendment-impact-cost|old_quantity,new_quantity,unit_price_cents,"
    "produced_pieces,stranded_cost_cents_per_piece",
    "1000;800;625;600;120|delta_pieces=-200;stranded_pieces=0;verdict=quantity_reduction_absorbed",
    "1000;1000;625;600;120|delta_pieces=0;net_impact_cents=0;verdict=no_change",
    "100;50;10000;100;5000|stranded_pieces=50;stranded_cost_cents=250000;"
    "net_impact_cents=-750000;verdict=quantity_cut_strands_production",
    "3000;2500;333;2600;95|stranded_pieces=100;"
    "net_impact_cents=-176000;verdict=quantity_cut_strands_production",
)


@calc_cases(LOGISTICS_DEPTH_CASES)
def test_logistics_calculator_depth_outcomes() -> None:
    """Chargeable weight picks the heavier basis; cuts strand output.

    The 12.8kg row sits a hair under its 12.8333 volumetric weight,
    so the basis flips on a thirtieth of a kilogram, as billed.
    """


DEPTH_CALC_REFUSALS = refusal_rows(
    "break-even|fixed_cost_cents=1200000;price_cents=610;variable_cost_cents=610|no_contribution",
    "break-even|fixed_cost_cents=500000;price_cents=600;variable_cost_cents=625|no_contribution",
    "aql-plan|lot_size=8;aql=6.5|bad_choice",
    "aql-plan|lot_size=500000;aql=0.65|bad_choice",
    "abrasion-cycle-margin|cycles=0;min_cycles=20000",
    "approval-buffer|days_to_cutting=0;expected_approval_days=0;production_window_days=45",
    "amendment-impact-cost|old_quantity=500;new_quantity=0;unit_price_cents=999",
    "safety-stock|daily_demand_sd=-1;lead_time_days=9",
    "eoq|annual_demand=0;order_cost_cents=4500;holding_cost_cents_per_unit_year=180",
    "machine-utilisation|machines=0;downtime_minutes_per_machine=30",
    "absenteeism-cover|operators_required=40;absence_bp=10000",
    "overtime-cost|overtime_hours=-1;hourly_rate_cents=1800;operators=24",
)


@calc_refusals(DEPTH_CALC_REFUSALS)
def test_depth_calculator_refusals() -> None:
    """Boundary inputs that state no real quantity refuse typed.

    Price equal to variable cost contributes nothing per garment, so
    break-even is undefined rather than infinite or zero pieces.
    """


def test_calc_dispatch_refuses_unknown_names_and_params() -> None:
    """The calc dispatcher refuses unknown calculators and parameters.

    A mistyped parameter name must not be silently ignored while the
    calculator answers from defaults the caller never stated.
    """
    break_even_params = {"fixed_cost_cents": "100", "price_cents": "10", "variable_cost_cents": "5"}
    assert_calc_refusal("no-such-calculator-depth", {}, code="unknown_calc")
    assert_calc_refusal(
        "break-even", {**break_even_params, "fixed_cost": "100"}, code="unknown_param"
    )
    missing_fixed = {k: v for k, v in break_even_params.items() if k != "fixed_cost_cents"}
    assert_calc_refusal("break-even", missing_fixed, code="blank_field")
    assert_calc_refusal(
        "break-even", {**break_even_params, "fixed_cost_cents": ""}, code="blank_field"
    )
    dispatched = run_calc(
        "break-even",
        {"fixed_cost_cents": "1200000", "price_cents": "850", "variable_cost_cents": "610"},
    )
    assert dispatched["calc"] == "break-even"
    assert dispatched["group"] == "finance"
    assert dispatched["break_even_pieces"] == 5000
