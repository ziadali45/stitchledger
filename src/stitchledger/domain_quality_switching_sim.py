"""Switching-rule simulation for a stated lot history.

Replays stated accept/reject outcomes through the declared
normal/tightened/reduced switching rules and enumerates every
accept/reject path over the same horizon for the exact severity
probabilities, priced at the single plan's acceptance probability
from domain_quality_sampling.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, localcontext
from fractions import Fraction
from math import comb

from stitchledger.domain_quality_sampling import MAX_LOT_HISTORY, rate_text, render, render_decimal
from stitchledger.domain_switching import STATES, LotResult, SwitchingReplay
from stitchledger.errors import fail
from stitchledger.render import Payload

# A switching replay snapshot: everything the next lot's judgement
# reads. Switch counts and trigger text are reporting, not state.
_Snapshot = tuple[str, tuple[str, ...], int, int]
# Path-enumeration key: snapshot plus ever-tightened / ever-reduced.
_PathKey = tuple[_Snapshot, bool, bool]


def parse_lot_history(text: str) -> list[str]:
    """The --lot-history sequence as accept/reject results, oldest first."""
    stated = text.strip().upper()
    if not stated:
        return []
    if len(stated) > MAX_LOT_HISTORY or any(letter not in "AR" for letter in stated):
        fail(
            "bad_lot_history",
            "lot_history must state up to "
            f"{MAX_LOT_HISTORY} lot outcomes as A (accept) and R (reject), "
            "like 'AAARAAAAAA'",
            field="lot_history",
        )
    return ["accept" if letter == "A" else "reject" for letter in stated]


def _snapshot(replay: SwitchingReplay) -> _Snapshot:
    return (
        replay.state,
        tuple(replay.normal_window),
        replay.accept_run,
        replay.tightened_rejects,
    )


def _restore(snapshot: _Snapshot) -> SwitchingReplay:
    replay = SwitchingReplay()
    replay.state = snapshot[0]
    replay.normal_window = list(snapshot[1])
    replay.accept_run = snapshot[2]
    replay.tightened_rejects = snapshot[3]
    return replay


def _path_probability(counts: list[int], acceptance: Fraction, horizon: int) -> Decimal:
    """Exact path counts priced at one per-lot acceptance probability.

    ``counts[a]`` is the number of accept/reject paths reaching a
    state with ``a`` accepts, enumerated as integers; the price
    sum_a counts[a] q^a (1-q)^(horizon-a) is evaluated in
    eighty-digit Decimal, so the only rounding is the rendering.
    """
    with localcontext() as context:
        context.prec = 80
        q = Decimal(acceptance.numerator) / Decimal(acceptance.denominator)
        total = sum(
            (
                Decimal(count) * q**accepts * (1 - q) ** (horizon - accepts)
                for accepts, count in enumerate(counts)
                if count
            ),
            Decimal(0),
        )
    return total


def switching_payload(
    history: list[str], base_acceptance: list[tuple[Decimal, Fraction]]
) -> Payload:
    """Replay a stated history, then price severity over the same horizon.

    The replay applies the declared switching rules (the same
    replay the switching board uses) lot by lot. The probability
    rows enumerate every accept/reject path of the same length
    starting from normal, holding each lot's acceptance
    probability at the stated single plan's Pa for that rate:
    severity-specific plans are not stated, so the simulation
    isolates the switching dynamics rather than inventing
    tightened and reduced plans.
    """
    replay = SwitchingReplay()
    trace: list[Payload] = []
    lots_by_state: dict[str, int] = dict.fromkeys(STATES, 0)
    for index, result in enumerate(history, start=1):
        before, after, trigger = replay.judge(
            LotResult(code=f"lot-{index}", po="", inspected_date="", result=result)
        )
        lots_by_state[before] += 1
        trace.append(
            {
                "lot": index,
                "result": result,
                "state_before": before,
                "state_after": after,
                "trigger": trigger,
            }
        )

    horizon = len(history)
    # Path counts by (snapshot, ever tightened, ever reduced),
    # indexed by accepts so far; see _path_probability.
    paths: dict[_PathKey, list[int]] = {
        (_snapshot(SwitchingReplay()), False, False): [1]
    }
    for step in range(horizon):
        following: dict[_PathKey, list[int]] = {}
        for (snapshot, ever_tightened, ever_reduced), counts in paths.items():
            for result in ("accept", "reject"):
                advanced = _restore(snapshot)
                advanced.judge(
                    LotResult(code="lot", po="", inspected_date="", result=result)
                )
                key = (
                    _snapshot(advanced),
                    ever_tightened or advanced.state == "tightened",
                    ever_reduced or advanced.state == "reduced",
                )
                merged = following.setdefault(key, [0] * (step + 2))
                shift = 1 if result == "accept" else 0
                for accepts, count in enumerate(counts):
                    if count:
                        merged[accepts + shift] += count
        paths = following

    def aggregate(wanted: Callable[[_PathKey], bool]) -> list[int]:
        total = [0] * (horizon + 1)
        for key, counts in paths.items():
            if wanted(key):
                for accepts, count in enumerate(counts):
                    total[accepts] += count
        return total

    def state_counts(state: str) -> list[int]:
        return aggregate(lambda key: key[0][0] == state)

    accepted = history.count("accept")
    rejected = horizon - accepted
    rate_rows: list[Payload] = []
    for rate, acceptance in base_acceptance:
        with localcontext() as context:
            context.prec = 80
            q = Decimal(acceptance.numerator) / Decimal(acceptance.denominator)
            observed = q**accepted * (1 - q) ** rejected
            at_least_observed_rejects = sum(
                (
                    Decimal(comb(horizon, rejects))
                    * (1 - q) ** rejects
                    * q ** (horizon - rejects)
                    for rejects in range(rejected, horizon + 1)
                ),
                Decimal(0),
            )
        rate_rows.append(
            {
                "defect_rate_pct": rate_text(rate),
                "acceptance_probability_per_lot": render(acceptance, "0.000001"),
                "expected_accepted_lots": render(acceptance * horizon, "0.0001"),
                "state_probabilities": {
                    state: render_decimal(
                        _path_probability(
                            state_counts(state),
                            acceptance,
                            horizon,
                        ),
                        "0.000001",
                    )
                    for state in STATES
                },
                "ever_tightened_probability": render_decimal(
                    _path_probability(aggregate(lambda key: key[1]), acceptance, horizon),
                    "0.000001",
                ),
                "ever_reduced_probability": render_decimal(
                    _path_probability(aggregate(lambda key: key[2]), acceptance, horizon),
                    "0.000001",
                ),
                "observed_history_probability": render_decimal(observed, "0.000001"),
                "at_least_observed_rejects_probability": render_decimal(
                    at_least_observed_rejects, "0.000001"
                ),
            }
        )
    return {
        "basis": (
            "Switching replay under the declared rules: normal to tightened "
            "on two rejects in five consecutive lots, tightened to normal "
            "after five consecutive accepts, tightened to discontinued "
            "after five cumulative tightened rejects, normal to reduced "
            "after ten consecutive accepts, reduced to normal on a reject. "
            "Probability rows enumerate every accept/reject path of the "
            "stated history length from normal, holding per-lot acceptance "
            "at the stated single plan's Pa for that rate, since no "
            "severity-specific plans are stated."
        ),
        "history": "".join("A" if result == "accept" else "R" for result in history),
        "lots": horizon,
        "accepted": accepted,
        "rejected": rejected,
        "switches": replay.switches,
        "final_state": replay.state,
        "last_trigger": replay.last_trigger,
        "lots_by_state": lots_by_state,
        "rows": trace,
        "rate_rows": rate_rows,
    }
