"""TNA owner-load board: critical-path work concentrated by owner.

TNA slippage names late tasks; owner load names the person the
critical path depends on -- open, overdue and blocked tasks per
owner across open orders, so one absence does not stall every
shipment quietly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from stitchledger import domain_analysis_common as analysis
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.render import Payload, board_payload
from stitchledger.store import Session, row_int, row_text

tna_owner_load_board = board_row(
    "tna_owner_load_board",
    "SELECT owner, COUNT(*) AS open_tasks,"
    " COUNT(DISTINCT po_id) AS orders,"
    " SUM(CASE WHEN planned_date < ? AND status IN ('pending', 'blocked')"
    "     THEN 1 ELSE 0 END) AS overdue_tasks,"
    " SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked_tasks,"
    " MIN(planned_date) AS next_due"
    " FROM tna_tasks WHERE status IN ('pending', 'blocked')"
    " GROUP BY owner ORDER BY open_tasks DESC, owner",
    "owner=owner or 'unassigned';open_tasks=open_tasks;orders=orders;"
    "overdue_tasks=overdue_tasks;blocked_tasks=blocked_tasks;"
    "share_pct=pct_of(open_tasks, total_open_tasks);next_due=next_due;"
    "state='loaded' if open_tasks * 100 > 40 * total_open_tasks"
    " or blocked_tasks else 'balanced'",
    "'owners_loaded' if n_state('loaded') else 'owners_balanced'",
    "owners=len(entries);open_tasks=total('open_tasks');loaded_owners=n_state('loaded')",
    doc="""Open TNA tasks, overdue and blocked counts by owner.

    Done tasks are history and stay out; an owner holding over
    forty percent of open tasks, or any blocked task, is named
    loaded rather than left as a single point of failure.
    """,
)


_REBALANCE_DEFAULTS: dict[str, object] = {
    "horizon_days": 14,
    "target_max_share_pct": "40",
    "overdue_weight": "2",
    "blocked_weight": "1.5",
    "max_tasks_per_owner": 0,
    "relief_owners": "",
}


@dataclass(slots=True)
class _RebalanceTask:
    """One open TNA task inside the rebalance horizon."""

    task_id: int
    task_name: str
    po_label: str
    owner: str
    planned: date
    task_status: str
    task_weight: Decimal
    moved: bool = False


@dataclass(kw_only=True)
class _RebalanceOwner:
    """One owner's task list and exact weighted load, before/after."""

    owner_name: str
    tasks: list[_RebalanceTask] = field(default_factory=list)
    load_before: Decimal = Decimal(0)
    tasks_before: int = 0
    moves_in: int = 0
    moves_out: int = 0

    def current_load(self) -> Decimal:
        return sum((held_task.task_weight for held_task in self.tasks), Decimal(0))


def _rebalance_relief_names(spec: str) -> list[str]:
    """Stated relief owners: named once, never the unassigned pool."""
    relief_names: list[str] = []
    for relief_entry in analysis.spec_entries(spec):
        relief_name = relief_entry.strip()
        if not relief_name or relief_name == "unassigned" or relief_name in relief_names:
            analysis.refuse_bad_requirement(
                f"relief owner {relief_entry!r} must name one new owner once", entry=relief_entry
            )
        relief_names.append(relief_name)
    return relief_names


def owner_rebalance_plan(
    session: Session,
    *,
    as_of: date,
    horizon_days: int = 14,
    target_max_share_pct: str = "40",
    overdue_weight: str = "2",
    blocked_weight: str = "1.5",
    max_tasks_per_owner: int = 0,
    relief_owners: str = "",
) -> Payload:
    """Greedy task moves bringing every owner under a stated share.

    The owner-load board names concentration; rebalance mode
    proposes the smallest honest correction. Open tasks planned on
    or before ``as_of + horizon_days`` (overdue work included, it
    is planned in the past) carry an exact Decimal weight: one for
    a pending task, the stated overdue weight when its planned
    date has passed, multiplied by the stated blocked weight when
    blocked, so a blocked overdue task weighs most and is never
    the one proposed for moving. Blocked tasks stay with their
    owner -- moving a blockage hides it -- and the unassigned pool
    is never a donor or a recipient: naming its owner is a
    staffing decision, not a rebalance. Stated relief owners join
    with no load; naming someone who already owns horizon work
    refuses, because they are not relief.

    While an owner exceeds the target share of total weighted load
    (or the stated task cap, when one is stated), the latest-due
    movable task of the most loaded such owner moves to the least
    loaded owner who stays within target and cap after receiving
    it. Each task moves at most once, ties break by owner name,
    and the loop ends balanced, or unresolvable when the remaining
    overload is blocked, unassigned, or every recipient would
    breach target or cap. The plan is a proposal only: no task is
    reassigned and nothing is written.
    """
    rebalance_horizon = v.int_range(horizon_days, "horizon_days", 0, 365)
    rebalance_target_pct = v.decimal_range(target_max_share_pct, "target_max_share_pct", "0", "100")
    rebalance_overdue_weight = v.decimal_range(overdue_weight, "overdue_weight", "1", "10")
    rebalance_blocked_weight = v.decimal_range(blocked_weight, "blocked_weight", "1", "10")
    rebalance_cap = v.int_range(max_tasks_per_owner, "max_tasks_per_owner", 0, 10000)
    rebalance_relief = _rebalance_relief_names(relief_owners)
    rebalance_horizon_end = as_of + timedelta(days=rebalance_horizon)
    rebalance_rows = session.fetchall(
        "SELECT t.id AS rebalance_task_id, t.name AS rebalance_task_name,"
        " t.owner AS rebalance_owner, t.planned_date AS rebalance_planned,"
        " t.status AS rebalance_status, po.code AS rebalance_po"
        " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id WHERE"
        " t.status IN ('pending', 'blocked') AND t.planned_date <= ?"
        " ORDER BY t.planned_date, po.code, t.name",
        (rebalance_horizon_end.isoformat(),),
    )
    rebalance_owners: dict[str, _RebalanceOwner] = {}
    for rebalance_row in rebalance_rows:
        task_owner_name = row_text(rebalance_row, "rebalance_owner") or "unassigned"
        task_planned_day = v.parse_date(
            row_text(rebalance_row, "rebalance_planned"), "planned_date"
        )
        task_status_name = row_text(rebalance_row, "rebalance_status")
        task_weight = rebalance_overdue_weight if task_planned_day < as_of else Decimal(1)
        if task_status_name == "blocked":
            task_weight = task_weight * rebalance_blocked_weight
        rebalance_task = _RebalanceTask(
            task_id=row_int(rebalance_row, "rebalance_task_id"),
            task_name=row_text(rebalance_row, "rebalance_task_name"),
            po_label=row_text(rebalance_row, "rebalance_po"),
            owner=task_owner_name,
            planned=task_planned_day,
            task_status=task_status_name,
            task_weight=task_weight,
        )
        rebalance_owners.setdefault(
            task_owner_name, _RebalanceOwner(owner_name=task_owner_name)
        ).tasks.append(rebalance_task)
    for relief_owner_name in rebalance_relief:
        if relief_owner_name in rebalance_owners:
            analysis.refuse_bad_requirement(
                f"relief owner {relief_owner_name!r} already owns horizon work",
                entry=relief_owner_name,
            )
        rebalance_owners[relief_owner_name] = _RebalanceOwner(owner_name=relief_owner_name)
    for rebalance_owner in rebalance_owners.values():
        rebalance_owner.load_before = rebalance_owner.current_load()
        rebalance_owner.tasks_before = len(rebalance_owner.tasks)
    rebalance_total_load = sum(
        (owner_state.load_before for owner_state in rebalance_owners.values()), Decimal(0)
    )
    rebalance_target_load = rebalance_total_load * rebalance_target_pct / Decimal(100)
    rebalance_moves: list[Payload] = []

    def owner_over_target(candidate: _RebalanceOwner) -> bool:
        over_share = candidate.current_load() > rebalance_target_load
        over_cap = bool(rebalance_cap) and len(candidate.tasks) > rebalance_cap
        return candidate.owner_name != "unassigned" and (over_share or over_cap)

    def rebalance_step() -> str:
        """One greedy move: balanced, moved, or stuck on blocked work."""
        overloaded_owners = [
            owner_state
            for owner_state in rebalance_owners.values()
            if owner_over_target(owner_state)
        ]
        if not overloaded_owners:
            return "balanced"
        donor_owner = max(
            overloaded_owners, key=lambda state: (state.current_load(), state.owner_name)
        )
        movable_tasks = [
            donor_task
            for donor_task in donor_owner.tasks
            if donor_task.task_status == "pending" and not donor_task.moved
        ]
        movable_tasks.sort(
            reverse=True,
            key=lambda donor_task: (donor_task.planned, donor_task.po_label, donor_task.task_name),
        )
        chosen_move: tuple[_RebalanceTask, _RebalanceOwner] | None = None
        for movable_task in movable_tasks:
            recipient_options = [
                recipient_state
                for recipient_state in rebalance_owners.values()
                if recipient_state.owner_name not in (donor_owner.owner_name, "unassigned")
                and recipient_state.current_load() + movable_task.task_weight
                <= rebalance_target_load
                and (not rebalance_cap or len(recipient_state.tasks) < rebalance_cap)
            ]
            if recipient_options and chosen_move is None:
                chosen_recipient = min(
                    recipient_options, key=lambda state: (state.current_load(), state.owner_name)
                )
                chosen_move = (movable_task, chosen_recipient)
        if chosen_move is None:
            return "stuck"
        moving_task, receiving_owner = chosen_move
        donor_owner.tasks.remove(moving_task)
        donor_owner.moves_out += 1
        receiving_owner.tasks.append(moving_task)
        receiving_owner.moves_in += 1
        moving_task.moved = True
        rebalance_moves.append(
            {
                "task": moving_task.task_name,
                "po": moving_task.po_label,
                "planned_date": moving_task.planned.isoformat(),
                "weight": analysis.decimal_text(moving_task.task_weight, "0.01"),
                "from_owner": donor_owner.owner_name,
                "to_owner": receiving_owner.owner_name,
            }
        )
        return "moved"

    rebalance_outcome = "moved"
    while rebalance_outcome == "moved":
        rebalance_outcome = rebalance_step()
    rebalance_unresolvable = rebalance_outcome == "stuck"

    def rebalance_share_text(owner_load: Decimal) -> str | None:
        return analysis.decimal_text(
            owner_load * 100 / rebalance_total_load if rebalance_total_load else None, "0.01"
        )

    rebalance_entries: list[Payload] = []
    for owner_state in sorted(
        rebalance_owners.values(), key=lambda state: (-state.current_load(), state.owner_name)
    ):
        owner_overdue_after = sum(1 for held in owner_state.tasks if held.planned < as_of)
        owner_blocked_after = sum(1 for held in owner_state.tasks if held.task_status == "blocked")
        owner_state_name = analysis.verdict_of(
            (owner_state.owner_name == "unassigned", "unassigned_pool"),
            (owner_over_target(owner_state), "overloaded"),
            default="balanced",
        )
        rebalance_entries.append(
            {
                "owner": owner_state.owner_name,
                "tasks_before": owner_state.tasks_before,
                "tasks_after": len(owner_state.tasks),
                "load_before": analysis.decimal_text(owner_state.load_before, "0.01"),
                "load_after": analysis.decimal_text(owner_state.current_load(), "0.01"),
                "share_before_pct": rebalance_share_text(owner_state.load_before),
                "share_after_pct": rebalance_share_text(owner_state.current_load()),
                "overdue_tasks": owner_overdue_after,
                "blocked_tasks": owner_blocked_after,
                "moves_in": owner_state.moves_in,
                "moves_out": owner_state.moves_out,
                "next_due": min((held.planned for held in owner_state.tasks), default=None),
                "state": owner_state_name,
            }
        )
    for rebalance_entry in rebalance_entries:
        next_due_value = rebalance_entry["next_due"]
        rebalance_entry["next_due"] = (
            next_due_value.isoformat() if isinstance(next_due_value, date) else None
        )
    rebalance_task_total = sum(
        owner_state.tasks_before for owner_state in rebalance_owners.values()
    )
    rebalance_max_share = (
        max(
            (
                owner_state.current_load() * 100 / rebalance_total_load
                for owner_state in rebalance_owners.values()
                if owner_state.owner_name != "unassigned"
            ),
            default=None,
        )
        if rebalance_total_load
        else None
    )
    rebalance_verdict = analysis.verdict_of(
        (rebalance_task_total == 0, "rebalance_no_open_tasks"),
        (rebalance_unresolvable, "rebalance_unresolvable"),
        (bool(rebalance_moves), "rebalance_proposed"),
        default="rebalance_balanced",
    )
    return board_payload(
        as_of,
        rebalance_entries,
        rebalance_verdict,
        mode="rebalance",
        horizon_days=rebalance_horizon,
        owners=len(rebalance_entries),
        horizon_end=rebalance_horizon_end.isoformat(),
        target_max_share_pct=analysis.decimal_text(rebalance_target_pct, "0.01"),
        overdue_weight=analysis.decimal_text(rebalance_overdue_weight, "0.01"),
        blocked_weight=analysis.decimal_text(rebalance_blocked_weight, "0.01"),
        max_tasks_per_owner=rebalance_cap,
        relief_owners=rebalance_relief,
        total_tasks=rebalance_task_total,
        total_load=analysis.decimal_text(rebalance_total_load, "0.01"),
        target_load=analysis.decimal_text(rebalance_target_load, "0.01"),
        max_share_after_pct=analysis.decimal_text(rebalance_max_share, "0.01"),
        unassigned_tasks=analysis.total(
            (entry for entry in rebalance_entries if entry["owner"] == "unassigned"), "tasks_after"
        ),
        blocked_tasks=analysis.total(rebalance_entries, "blocked_tasks"),
        overdue_tasks=analysis.total(rebalance_entries, "overdue_tasks"),
        proposed_moves=len(rebalance_moves),
        moves=rebalance_moves,
    )


def tna_owner_load_or_rebalance(
    session: Session,
    *,
    as_of: date,
    mode: str = "load",
    relief_owners: str = "",
    horizon_days: int = 14,
    overdue_weight: str = "2",
    target_max_share_pct: str = "40",
    blocked_weight: str = "1.5",
    max_tasks_per_owner: int = 0,
) -> Payload:
    """TNA owner load, or its rebalance proposal in rebalance mode.

    The default mode is the owner-load board unchanged; stating a
    rebalance-only parameter there refuses rather than silently
    ignoring it. Rebalance mode proposes moves only and writes
    nothing, so no audit row is owed beyond the leaf's own read.
    """
    rebalance_stated: dict[str, object] = {
        "horizon_days": horizon_days,
        "target_max_share_pct": target_max_share_pct,
        "overdue_weight": overdue_weight,
        "blocked_weight": blocked_weight,
        "max_tasks_per_owner": max_tasks_per_owner,
        "relief_owners": relief_owners,
    }
    return analysis.mode_result(
        mode,
        default="load",
        other="rebalance",
        stated=rebalance_stated,
        defaults=_REBALANCE_DEFAULTS,
        run_default=lambda: tna_owner_load_board(session, as_of=as_of),
        run_other=lambda: owner_rebalance_plan(session, as_of=as_of, **rebalance_stated),  # type: ignore[arg-type]
    )


__all__ = ["owner_rebalance_plan", "tna_owner_load_board", "tna_owner_load_or_rebalance"]
