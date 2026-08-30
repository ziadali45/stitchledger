"""Workforce planning: hiring/training pipeline vs skill demand.

Cross-training asks who could deepen a skill against a flat target.
Workforce planning asks the timed question: week by week over a
stated horizon, does certified depth meet stated demand per skill,
and what exact pipeline of internal training starts and external
hires closes the gap, given that certificates expire mid-horizon,
trainer capacity is shared, and a person can only train once?

Supply is employed depth, not paper depth: a certificate counts
only while its operator is active on a line, from its issue week
until the week its expiry falls before. Certificates held by
operators no longer rostered are named as a count, never silently
counted or dropped. Demand is stated per skill
(``demand="sewing:12,overlock:4"``); skills the spec does not name
demand ``target_per_skill``. Depth is per skill, so one operator
certified in two skills is depth in both -- but a trainee is
booked to exactly one skill, because training time is not depth.

Each week the plan first starts internal training (at most
``trainer_capacity`` starts, productive ``training_weeks`` later,
candidates active grade A/B not already certified in the skill,
best grade first), then places external hires (at most
``hires_per_week``, productive ``hire_lead_weeks`` later, hired
already certified). Both pipelines allocate to the skill with the
largest projected gap at or after the productive week -- projected
against expiry and already-scheduled completions, so a certificate
cliff later in the horizon attracts pipeline now -- ties by skill
name. Nothing is scheduled to become productive beyond the
horizon: a start that cannot help inside the stated window is not
this plan's answer, and the remaining gap is reported unclosed
rather than papered over. Costs are stated integer cents per
trainee and per hire, summed exactly. Nothing is written.
"""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger import validate as v
from stitchledger.domain_coverage import cross_training_plan
from stitchledger.errors import refuse
from stitchledger.render import Payload, board_payload
from stitchledger.store import Session

SKILLS = ("sewing", "overlock", "flatlock", "quality", "cutting", "pressing")

_WORKFORCE_DEFAULTS: dict[str, object] = {
    "demand": "",
    "horizon_weeks": 12,
    "trainer_capacity": 2,
    "training_weeks": 4,
    "hires_per_week": 1,
    "hire_lead_weeks": 6,
    "hire_cost_cents": 0,
    "training_cost_cents": 0,
}


def _demand(spec: str, target: int) -> dict[str, int]:
    """Stated demand per skill; unnamed skills demand the target."""
    demand = dict.fromkeys(SKILLS, target)
    if not spec.strip():
        return demand
    seen: set[str] = set()
    for entry in spec.split(","):
        skill, sep, count = entry.strip().partition(":")
        if not sep or skill not in SKILLS or skill in seen:
            refuse(
                "bad_requirement",
                f"demand entry {entry!r} must name one skill once, as skill:count",
                entry=entry,
            )
        seen.add(skill)
        demand[skill] = v.require_range(
            v.parse_int(count.strip(), f"demand[{skill}]"), f"demand[{skill}]", 0, 10_000
        )
    return demand


def _roster(session: Session) -> dict[str, str]:
    """Active operators by code, best grade where lines repeat a code."""
    roster: dict[str, str] = {}
    rows = session.fetchall(
        "SELECT operator_code, skill_grade FROM line_operators WHERE status = 'active'"
    )
    for row in rows:
        code, grade = str(row["operator_code"]), str(row["skill_grade"])
        if code not in roster or grade < roster[code]:
            roster[code] = grade
    return roster


def _certificates(session: Session) -> dict[str, list[tuple[str, date, date]]]:
    """Active certificates per skill: (operator, issued, expiry)."""
    certs: dict[str, list[tuple[str, date, date]]] = {skill: [] for skill in SKILLS}
    rows = session.fetchall(
        "SELECT operator_code, skill, issued_date, expiry_date"
        " FROM operator_certifications WHERE status = 'active'"
    )
    for row in rows:
        skill = str(row["skill"])
        if skill in certs:
            certs[skill].append(
                (
                    str(row["operator_code"]),
                    v.parse_date(str(row["issued_date"]), "issued_date"),
                    v.parse_date(str(row["expiry_date"]), "expiry_date"),
                )
            )
    return certs


def workforce_plan(
    session: Session,
    *,
    as_of: date,
    target_per_skill: int = 3,
    demand: str = "",
    horizon_weeks: int = 12,
    trainer_capacity: int = 2,
    training_weeks: int = 4,
    hires_per_week: int = 1,
    hire_lead_weeks: int = 6,
    hire_cost_cents: int = 0,
    training_cost_cents: int = 0,
) -> Payload:
    """Weekly supply vs demand per skill, with the closing pipeline."""
    target = v.require_range(
        v.parse_int(target_per_skill, "target_per_skill"), "target_per_skill", 0, 50
    )
    horizon = v.require_range(v.parse_int(horizon_weeks, "horizon_weeks"), "horizon_weeks", 1, 52)
    trainers = v.require_range(
        v.parse_int(trainer_capacity, "trainer_capacity"), "trainer_capacity", 0, 100
    )
    training = v.require_range(
        v.parse_int(training_weeks, "training_weeks"), "training_weeks", 1, 52
    )
    hires_cap = v.require_range(
        v.parse_int(hires_per_week, "hires_per_week"), "hires_per_week", 0, 100
    )
    lead = v.require_range(
        v.parse_int(hire_lead_weeks, "hire_lead_weeks"), "hire_lead_weeks", 0, 52
    )
    hire_cost = v.require_range(
        v.parse_int(hire_cost_cents, "hire_cost_cents"), "hire_cost_cents", 0, 10**9
    )
    training_cost = v.require_range(
        v.parse_int(training_cost_cents, "training_cost_cents"), "training_cost_cents", 0, 10**9
    )
    wanted = _demand(demand, target)
    roster = _roster(session)
    certs = _certificates(session)
    week_starts = [as_of + timedelta(weeks=week) for week in range(horizon)]

    # Base certified depth per skill per week, expiry and issue exact.
    base: dict[str, list[int]] = {}
    not_rostered: dict[str, int] = {}
    expiring: dict[str, int] = {}
    certified_codes: dict[str, set[str]] = {}
    for skill in SKILLS:
        held = certs[skill]
        certified_codes[skill] = {code for code, _, _ in held}
        not_rostered[skill] = len({code for code, _, _ in held if code not in roster})
        base[skill] = [
            len(
                {
                    code
                    for code, issued, expiry in held
                    if code in roster and issued <= start <= expiry
                }
            )
            for start in week_starts
        ]
        first = {
            code
            for code, issued, expiry in held
            if code in roster and issued <= week_starts[0] <= expiry
        }
        last = {
            code
            for code, issued, expiry in held
            if code in roster and issued <= week_starts[-1] <= expiry
        }
        expiring[skill] = len(first - last)

    # Scheduled completions: productive week -> added depth, per skill.
    scheduled: dict[str, list[int]] = {skill: [0] * horizon for skill in SKILLS}
    trainees: dict[str, list[Payload]] = {skill: [] for skill in SKILLS}
    hire_starts: dict[str, list[int]] = {skill: [] for skill in SKILLS}
    booked: set[str] = set()

    def future_gap(skill: str, from_week: int) -> int:
        """Largest projected shortfall at/after a productive week."""
        gap = 0
        added = 0
        for week in range(horizon):
            added += scheduled[skill][week]
            if week >= from_week:
                gap = max(gap, wanted[skill] - base[skill][week] - added)
        return gap

    def candidates(skill: str) -> list[str]:
        return sorted(
            (
                code
                for code, grade in roster.items()
                if grade in ("A", "B") and code not in certified_codes[skill] and code not in booked
            ),
            key=lambda code: (roster[code], code),
        )

    def pick(productive: int, needs_candidate: bool) -> str | None:
        ranked = sorted(
            (-future_gap(skill, productive), skill)
            for skill in SKILLS
            if future_gap(skill, productive) > 0 and (not needs_candidate or candidates(skill))
        )
        return ranked[0][1] if ranked else None

    for week in range(horizon):
        productive = week + training
        if productive < horizon:
            for _ in range(trainers):
                skill = pick(productive, needs_candidate=True)
                if skill is None:
                    break
                operator = candidates(skill)[0]
                booked.add(operator)
                scheduled[skill][productive] += 1
                trainees[skill].append(
                    {"operator": operator, "start_week": week, "productive_week": productive}
                )
        productive = week + lead
        if productive < horizon:
            for _ in range(hires_cap):
                skill = pick(productive, needs_candidate=False)
                if skill is None:
                    break
                scheduled[skill][productive] += 1
                hire_starts[skill].append(week)

    rows: list[Payload] = []
    for skill in SKILLS:
        supply: list[int] = []
        added = 0
        for week in range(horizon):
            added += scheduled[skill][week]
            supply.append(base[skill][week] + added)
        gaps = [max(wanted[skill] - depth, 0) for depth in supply]
        closure = next((week for week in range(horizon) if not any(gaps[week:])), None)
        rows.append(
            {
                "skill": skill,
                "demand": wanted[skill],
                "certified_now": base[skill][0],
                "certified_final_week": base[skill][-1],
                "certified_not_rostered": not_rostered[skill],
                "expiring_during_horizon": expiring[skill],
                "trainees": trainees[skill],
                "trainee_count": len(trainees[skill]),
                "hire_start_weeks": hire_starts[skill],
                "hire_count": len(hire_starts[skill]),
                "supply_by_week": supply,
                "gap_by_week": gaps,
                "peak_gap": max(gaps),
                "end_gap": gaps[-1],
                "operator_weeks_short": sum(gaps),
                "first_short_week": next((week for week, gap in enumerate(gaps) if gap), None),
                "closure_week": closure,
            }
        )
    rows.sort(key=lambda row: (-int(row["operator_weeks_short"]), str(row["skill"])))  # type: ignore[arg-type]
    trainee_total = sum(len(trainees[skill]) for skill in SKILLS)
    hire_total = sum(len(hire_starts[skill]) for skill in SKILLS)
    short_total = sum(int(row["operator_weeks_short"]) for row in rows)  # type: ignore[arg-type]
    unclosed = [str(row["skill"]) for row in rows if row["closure_week"] is None]
    if not short_total:
        verdict = "workforce_covered"
    elif unclosed:
        verdict = "workforce_gap_unclosed"
    else:
        verdict = "workforce_plan_closes"
    return board_payload(
        as_of,
        rows,
        verdict,
        mode="workforce",
        horizon_weeks=horizon,
        target_per_skill=target,
        trainer_capacity=trainers,
        training_weeks=training,
        hires_per_week=hires_cap,
        hire_lead_weeks=lead,
        total_demand=sum(wanted.values()),
        total_certified_now=sum(base[skill][0] for skill in SKILLS),
        trainees=trainee_total,
        hires=hire_total,
        training_cost_cents=training_cost * trainee_total,
        hire_cost_cents=hire_cost * hire_total,
        total_cost_cents=training_cost * trainee_total + hire_cost * hire_total,
        operator_weeks_short=short_total,
        skills_short=[str(row["skill"]) for row in rows if row["operator_weeks_short"]],
        skills_unclosed=unclosed,
        worst_skill=str(rows[0]["skill"]) if short_total else None,
    )


def cross_training_or_workforce(
    session: Session,
    *,
    as_of: date,
    target_per_skill: int = 3,
    mode: str = "cross_training",
    demand: str = "",
    horizon_weeks: int = 12,
    trainer_capacity: int = 2,
    training_weeks: int = 4,
    hires_per_week: int = 1,
    hire_lead_weeks: int = 6,
    hire_cost_cents: int = 0,
    training_cost_cents: int = 0,
) -> Payload:
    """Cross-training depth, or workforce pipeline in workforce mode.

    The default mode is the cross-training board unchanged; stating
    a workforce-only parameter there refuses rather than silently
    ignoring it, so a mistyped mode cannot answer the wrong question.
    """
    stated = {
        "demand": demand,
        "horizon_weeks": horizon_weeks,
        "trainer_capacity": trainer_capacity,
        "training_weeks": training_weeks,
        "hires_per_week": hires_per_week,
        "hire_lead_weeks": hire_lead_weeks,
        "hire_cost_cents": hire_cost_cents,
        "training_cost_cents": training_cost_cents,
    }
    if mode == "cross_training":
        ignored = [name for name, value in stated.items() if value != _WORKFORCE_DEFAULTS[name]]
        if ignored:
            refuse(
                "bad_requirement", f"{', '.join(ignored)} need mode=workforce", parameters=ignored
            )
        return cross_training_plan(session, as_of=as_of, target_per_skill=target_per_skill)
    if mode != "workforce":
        refuse("bad_requirement", f"mode must be cross_training or workforce, got {mode!r}")
    return workforce_plan(
        session,
        as_of=as_of,
        target_per_skill=target_per_skill,
        demand=demand,
        horizon_weeks=horizon_weeks,
        trainer_capacity=trainer_capacity,
        training_weeks=training_weeks,
        hires_per_week=hires_per_week,
        hire_lead_weeks=hire_lead_weeks,
        hire_cost_cents=hire_cost_cents,
        training_cost_cents=training_cost_cents,
    )


__all__ = ["cross_training_or_workforce", "workforce_plan"]
