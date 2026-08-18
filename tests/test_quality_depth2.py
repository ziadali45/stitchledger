"""Double-sampling, sequential and switching outcomes vs exact oracles.

Expected values are recomputed here from math.comb in rational
arithmetic -- joint stage distributions, SPRT path enumeration,
brute-force switching paths -- never copied from the
implementation's output.
"""

from __future__ import annotations

import itertools
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from math import comb

import pytest
from tests.conftest import Cli


def _render(value: Fraction, places: str) -> str:
    with localcontext() as context:
        context.prec = 60
        rendered = (Decimal(value.numerator) / Decimal(value.denominator)).quantize(
            Decimal(places), rounding=ROUND_HALF_UP
        )
    return str(abs(rendered) if rendered == 0 else rendered)


def _binomial_pmf(sample: int, rate_pct: str) -> list[Fraction]:
    p = Fraction(Decimal(rate_pct)) / 100
    return [
        Fraction(comb(sample, k)) * p**k * (1 - p) ** (sample - k)
        for k in range(sample + 1)
    ]


def _hypergeometric_pmf(lot: int, defectives: int, sample: int) -> dict[int, Fraction]:
    return {
        k: Fraction(
            comb(defectives, k) * comb(lot - defectives, sample - k), comb(lot, sample)
        )
        for k in range(max(0, sample - (lot - defectives)), min(defectives, sample) + 1)
    }


def test_double_sampling_binomial_exact(factory: Cli) -> None:
    plain = factory.ok("quality aql-oc", lot_size=3200, sample_size=200, accept_no=14)
    assert plain["double_sampling"] is None
    assert plain["sequential_sampling"] is None
    assert plain["switching_simulation"] is None

    payload = factory.negative(
        "quality aql-oc",
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        double_plan="50:2:6:50:6",
    )
    double = payload["double_sampling"]
    assert (double["first_sample"], double["first_accept"], double["first_reject"]) == (
        50,
        2,
        6,
    )
    assert (double["second_sample"], double["second_accept"]) == (50, 6)

    def oracle(rate: str) -> dict[str, Fraction]:
        first = _binomial_pmf(50, rate)
        second = _binomial_pmf(50, rate)
        accept_first = sum(first[:3], Fraction(0))
        reject_first = sum(first[6:], Fraction(0))
        continue_probability = sum(first[3:6], Fraction(0))
        accept_second = sum(
            (first[k] * sum(second[: 7 - k], Fraction(0)) for k in range(3, 6)),
            Fraction(0),
        )
        acceptance = accept_first + accept_second
        p = Fraction(Decimal(rate)) / 100
        escaped = p * (accept_first * 950 + accept_second * 900)
        return {
            "acceptance": acceptance,
            "accept_first": accept_first,
            "reject_first": reject_first,
            "continue": continue_probability,
            "accept_second": accept_second,
            "asn": 50 + 50 * continue_probability,
            "aoq": escaped * 100 / 1000,
            "ati": accept_first * 50 + accept_second * 100 + (1 - acceptance) * 1000,
            "escaped": escaped,
        }

    for row, rate in zip(double["rows"], ["1", "2.5", "5", "10"], strict=True):
        expected = oracle(rate)
        assert row["acceptance_probability"] == _render(expected["acceptance"], "0.000001")
        assert row["accept_first_probability"] == _render(
            expected["accept_first"], "0.000001"
        )
        assert row["reject_first_probability"] == _render(
            expected["reject_first"], "0.000001"
        )
        assert row["continue_probability"] == _render(expected["continue"], "0.000001")
        assert row["accept_second_probability"] == _render(
            expected["accept_second"], "0.000001"
        )
        assert row["reject_second_probability"] == _render(
            expected["continue"] - expected["accept_second"], "0.000001"
        )
        assert row["average_sample_number"] == _render(expected["asn"], "0.0001")
        assert row["aoq_pct"] == _render(expected["aoq"], "0.000001")
        assert row["average_total_inspection"] == _render(expected["ati"], "0.0001")
        assert row["expected_escaped_defectives"] == _render(expected["escaped"], "0.0001")
        stage_total = sum(
            Decimal(row[key])
            for key in (
                "accept_first_probability",
                "reject_first_probability",
                "continue_probability",
            )
        )
        assert abs(stage_total - 1) <= Decimal("0.000002")

    producer, consumer = oracle("2.5"), oracle("10")
    assert double["producer_risk_pct"] == _render(
        (1 - producer["acceptance"]) * 100, "0.0001"
    )
    assert double["consumer_risk_pct"] == _render(consumer["acceptance"] * 100, "0.0001")
    assert double["producer_average_sample_number"] == _render(producer["asn"], "0.0001")
    assert double["consumer_average_sample_number"] == _render(consumer["asn"], "0.0001")
    # The double plan inspects far less on average than the fixed
    # eighty, at the price of higher producer risk: a trade-off,
    # not dominance, and consumer risk still breaks its limit.
    assert Decimal(double["producer_average_sample_number"]) < 80
    assert Decimal(double["producer_risk_delta_pct"]) > 0
    assert Decimal(double["consumer_risk_delta_pct"]) < 0
    assert double["risk_dominance"] == "trade_off"
    assert double["balanced"] is False


def _sequential_oracle(
    max_sample: int, branch: object
) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    """(acceptance, ASN, truncated, forced accept) by path enumeration.

    ``branch(inspected, found)`` is the exact probability the next
    piece is defective. Wald bounds are the likelihood ratios
    2/19 (accept) and 18 (reject) between 2.5% and 10% anchors;
    truncation forces the side the evidence favours.
    """
    p0, p1 = Fraction(25, 1000), Fraction(10, 100)
    # Boundary defect counts per inspected total, from the exact
    # likelihood ratio stepped across defectives at each total.
    accept_max: list[int] = []
    reject_min: list[int] = []
    forced_accept_max = -1
    for inspected in range(max_sample + 1):
        ratio = ((1 - p1) / (1 - p0)) ** inspected
        step = p1 * (1 - p0) / (p0 * (1 - p1))
        accept_bound, reject_bound = -1, inspected + 1
        for defectives in range(inspected + 1):
            if ratio <= Fraction(2, 19):
                accept_bound = defectives
            if ratio >= 18 and reject_bound == inspected + 1:
                reject_bound = defectives
            if inspected == max_sample and ratio <= 1:
                forced_accept_max = defectives
            ratio *= step
        accept_max.append(accept_bound)
        reject_min.append(reject_bound)
    continuing: dict[int, Fraction] = {0: Fraction(1)}
    acceptance = asn = truncated = forced_accept = Fraction(0)
    for inspected in range(1, max_sample + 1):
        following: dict[int, Fraction] = {}
        for found, probability in continuing.items():
            defective = branch(inspected, found)  # type: ignore[operator]
            for is_defective, share in ((1, defective), (0, 1 - defective)):
                if not share:
                    continue
                path = probability * share
                total = found + is_defective
                if total <= accept_max[inspected]:
                    acceptance += path
                    asn += path * inspected
                elif total >= reject_min[inspected]:
                    asn += path * inspected
                elif inspected == max_sample:
                    truncated += path
                    asn += path * inspected
                    if total <= forced_accept_max:
                        acceptance += path
                        forced_accept += path
                else:
                    following[total] = following.get(total, Fraction(0)) + path
        continuing = following
        if not continuing:
            break
    return acceptance, asn, truncated, forced_accept


def test_sequential_binomial_exact(factory: Cli) -> None:
    payload = factory.negative(
        "quality aql-oc",
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        sequential_max_sample=150,
    )
    sequential = payload["sequential_sampling"]
    assert sequential["max_sample"] == 150
    assert sequential["accept_likelihood_ratio_max"] == "2/19"
    assert sequential["reject_likelihood_ratio_min"] == "18"
    for row, rate in zip(sequential["rows"], ["1", "2.5", "5", "10"], strict=True):
        p = Fraction(Decimal(rate)) / 100
        acceptance, asn, truncated, forced = _sequential_oracle(
            150, lambda inspected, found, p=p: p
        )
        assert row["acceptance_probability"] == _render(acceptance, "0.000001")
        assert row["rejection_probability"] == _render(1 - acceptance, "0.000001")
        assert row["average_sample_number"] == _render(asn, "0.0001")
        assert row["sample_saving_vs_single"] == _render(80 - asn, "0.0001")
        assert row["truncated_probability"] == _render(truncated, "0.000001")
        assert row["forced_accept_probability"] == _render(forced, "0.000001")
        assert row["forced_reject_probability"] == _render(truncated - forced, "0.000001")
    producer = _sequential_oracle(150, lambda inspected, found: Fraction(25, 1000))
    consumer = _sequential_oracle(150, lambda inspected, found: Fraction(10, 100))
    assert sequential["producer_risk_pct"] == _render((1 - producer[0]) * 100, "0.0001")
    assert sequential["consumer_risk_pct"] == _render(consumer[0] * 100, "0.0001")
    assert sequential["producer_average_sample_number"] == _render(producer[1], "0.0001")
    assert sequential["consumer_truncated_probability"] == _render(consumer[2], "0.000001")
    # Achieved risks sit near, not on, the nominal 5/10 limits and
    # the ASN saving against the fixed sample is real at both anchors.
    assert Decimal(sequential["producer_average_sample_number"]) < 80
    assert Decimal(sequential["consumer_average_sample_number"]) < 80
    assert sequential["risk_dominance"] == "trade_off"


def test_double_and_sequential_hypergeometric_exact(factory: Cli) -> None:
    payload = factory.negative(
        "quality aql-oc",
        lot_size=200,
        sample_size=32,
        accept_no=3,
        defect_rates_pct="2.5,10",
        model="hypergeometric",
        double_plan="20:1:4:20:3",
        sequential_max_sample=80,
    )
    for row, defectives in zip(payload["double_sampling"]["rows"], [5, 20], strict=True):
        first = _hypergeometric_pmf(200, defectives, 20)
        accept_first = sum(
            (prob for k, prob in first.items() if k <= 1), Fraction(0)
        )
        reject_first = sum(
            (prob for k, prob in first.items() if k >= 4), Fraction(0)
        )
        accept_second = Fraction(0)
        escaped = sum(
            (prob * (defectives - k) for k, prob in first.items() if k <= 1),
            Fraction(0),
        )
        for k in (2, 3):
            # Second stage draws without replacement from the
            # remainder the first stage left behind.
            second = _hypergeometric_pmf(180, defectives - k, 20)
            for j, prob in second.items():
                if k + j <= 3:
                    accept_second += first[k] * prob
                    escaped += first[k] * prob * (defectives - k - j)
        acceptance = accept_first + accept_second
        assert row["acceptance_probability"] == _render(acceptance, "0.000001")
        assert row["accept_first_probability"] == _render(accept_first, "0.000001")
        assert row["reject_first_probability"] == _render(reject_first, "0.000001")
        assert row["accept_second_probability"] == _render(accept_second, "0.000001")
        assert row["expected_escaped_defectives"] == _render(escaped, "0.0001")
        assert row["average_total_inspection"] == _render(
            accept_first * 20 + accept_second * 40 + (1 - acceptance) * 200, "0.0001"
        )
    for row, defectives in zip(
        payload["sequential_sampling"]["rows"], [5, 20], strict=True
    ):
        acceptance, asn, truncated, forced = _sequential_oracle(
            80,
            lambda inspected, found, d=defectives: Fraction(d - found, 200 - inspected + 1),
        )
        assert row["acceptance_probability"] == _render(acceptance, "0.000001")
        assert row["average_sample_number"] == _render(asn, "0.0001")
        assert row["truncated_probability"] == _render(truncated, "0.000001")
        assert row["forced_accept_probability"] == _render(forced, "0.000001")


def _switching_oracle(history: str) -> tuple[str, bool, bool]:
    """(final state, ever tightened, ever reduced) under the declared rules."""
    state, window, run, tightened_rejects = "normal", [], 0, 0
    ever_tightened = ever_reduced = False
    for letter in history:
        result = "accept" if letter == "A" else "reject"
        if state == "discontinued":
            pass
        elif state == "reduced":
            if result == "reject":
                state, window, run = "normal", [], 0
        elif state == "tightened":
            if result == "accept":
                run += 1
                if run >= 5:
                    state, window, run, tightened_rejects = "normal", [], 0, 0
            else:
                run = 0
                tightened_rejects += 1
                if tightened_rejects >= 5:
                    state = "discontinued"
        else:
            window = [*window[-4:], result]
            run = run + 1 if result == "accept" else 0
            if window.count("reject") >= 2:
                state, run, tightened_rejects = "tightened", 0, 0
            elif run >= 10:
                state, run = "reduced", 0
        ever_tightened = ever_tightened or state == "tightened"
        ever_reduced = ever_reduced or state == "reduced"
    return state, ever_tightened, ever_reduced


def test_switching_replay_and_exact_probabilities(factory: Cli) -> None:
    history = "RAR" + "A" * 15 + "R"
    payload = factory.negative(
        "quality aql-oc",
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        defect_rates_pct="5",
        lot_history=history,
    )
    switching = payload["switching_simulation"]
    assert switching["history"] == history
    assert (switching["lots"], switching["accepted"], switching["rejected"]) == (19, 16, 3)
    assert switching["switches"] == 4
    assert switching["final_state"] == "normal"
    assert switching["lots_by_state"] == {
        "normal": 13,
        "tightened": 5,
        "reduced": 1,
        "discontinued": 0,
    }
    transitions = [
        (row["lot"], row["state_before"], row["state_after"])
        for row in switching["rows"]
        if row["state_before"] != row["state_after"]
    ]
    assert transitions == [
        (3, "normal", "tightened"),
        (8, "tightened", "normal"),
        (18, "normal", "reduced"),
        (19, "reduced", "normal"),
    ]
    assert "two of five" in switching["rows"][2]["trigger"]
    assert "ten consecutive" in switching["rows"][17]["trigger"]

    discontinued = factory.negative(
        "quality aql-oc",
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        defect_rates_pct="5",
        lot_history="RAR" + "R" * 5 + "A",
    )["switching_simulation"]
    assert discontinued["final_state"] == "discontinued"
    assert discontinued["lots_by_state"]["discontinued"] == 1
    assert "discontinued" in discontinued["last_trigger"]

    # Probability rows against brute-force enumeration of every
    # path of a shorter horizon, weighted exactly at Pa(5%).
    short = "RAR" + "A" * 11
    rate_row = factory.negative(
        "quality aql-oc",
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        defect_rates_pct="5",
        lot_history=short,
    )["switching_simulation"]["rate_rows"][0]
    q = sum(_binomial_pmf(80, "5")[:8], Fraction(0))
    horizon = len(short)
    # Tally paths by outcome and accepts first, then price the
    # tallies: weighting every path separately would raise the
    # exact Pa fraction to a power thousands of times.
    tallies: dict[tuple[str, bool, bool, int], int] = {}
    for path in itertools.product("AR", repeat=horizon):
        final, tightened, reduced = _switching_oracle("".join(path))
        key = (final, tightened, reduced, path.count("A"))
        tallies[key] = tallies.get(key, 0) + 1
    state_probabilities = dict.fromkeys(
        ("normal", "tightened", "reduced", "discontinued"), Fraction(0)
    )
    ever_tightened = ever_reduced = Fraction(0)
    for (final, tightened, reduced, accepts), count in tallies.items():
        weight = count * q**accepts * (1 - q) ** (horizon - accepts)
        state_probabilities[final] += weight
        ever_tightened += weight if tightened else Fraction(0)
        ever_reduced += weight if reduced else Fraction(0)
    assert rate_row["acceptance_probability_per_lot"] == _render(q, "0.000001")
    assert rate_row["expected_accepted_lots"] == _render(q * horizon, "0.0001")
    for state, probability in state_probabilities.items():
        assert rate_row["state_probabilities"][state] == _render(probability, "0.000001")
    assert rate_row["ever_tightened_probability"] == _render(ever_tightened, "0.000001")
    assert rate_row["ever_reduced_probability"] == _render(ever_reduced, "0.000001")
    observed_accepts, observed_rejects = short.count("A"), short.count("R")
    assert rate_row["observed_history_probability"] == _render(
        q**observed_accepts * (1 - q) ** observed_rejects, "0.000001"
    )
    at_least = sum(
        (
            Fraction(comb(horizon, rejects))
            * (1 - q) ** rejects
            * q ** (horizon - rejects)
            for rejects in range(observed_rejects, horizon + 1)
        ),
        Fraction(0),
    )
    assert rate_row["at_least_observed_rejects_probability"] == _render(
        at_least, "0.000001"
    )
    total = sum(Decimal(value) for value in rate_row["state_probabilities"].values())
    assert abs(total - 1) <= Decimal("0.000002")


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"double_plan": "50:2:6:50"}, "bad_double_plan"),
        ({"double_plan": "50:5:6:50:6"}, "bad_double_plan"),
        ({"double_plan": "50:2:52:50:6"}, "bad_double_plan"),
        ({"double_plan": "50:2:6:50:2"}, "bad_double_plan"),
        ({"double_plan": "50:2:6:50:101"}, "bad_double_plan"),
        ({"double_plan": "600:2:6:600:6"}, "sample_exceeds_lot"),
        ({"sequential_max_sample": 301}, "out_of_range"),
        ({"sequential_max_sample": -1}, "out_of_range"),
        ({"lot_history": "AAXA"}, "bad_lot_history"),
        ({"lot_history": "A" * 201}, "bad_lot_history"),
    ],
)
def test_depth_refusals(factory: Cli, fields: dict, code: str) -> None:
    factory.refused(
        "quality aql-oc",
        expect=2,
        error=code,
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        **fields,
    )


def test_sequential_refusals_need_their_own_lot(factory: Cli) -> None:
    factory.refused(
        "quality aql-oc",
        expect=2,
        error="sequential_exceeds_lot",
        lot_size=100,
        sample_size=10,
        accept_no=1,
        sequential_max_sample=150,
    )
    factory.refused(
        "quality aql-oc",
        expect=2,
        error="bad_sequential_plan",
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        ltpd_pct="100",
        sequential_max_sample=150,
    )
