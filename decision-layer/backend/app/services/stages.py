"""Case stage machine and access-level ordering.

Spec (Part 6): Draft → Data Ready → Findings → Action Proposed → Approval →
In Progress → Money Received → Closed. Monotonic forward flow; Closed is terminal.
Access levels (None, View, Comment, Edit, Approve) ranked so that a member
with a higher level covers everything below it.
"""

from __future__ import annotations

STAGE_DRAFT = "draft"
STAGE_DATA_READY = "data_ready"
STAGE_FINDINGS = "findings"
STAGE_ACTION_PROPOSED = "action_proposed"
STAGE_APPROVAL = "approval"
STAGE_IN_PROGRESS = "in_progress"
STAGE_MONEY_RECEIVED = "money_received"
STAGE_CLOSED = "closed"

STAGE_FLOW = (
    STAGE_DRAFT,
    STAGE_DATA_READY,
    STAGE_FINDINGS,
    STAGE_ACTION_PROPOSED,
    STAGE_APPROVAL,
    STAGE_IN_PROGRESS,
    STAGE_MONEY_RECEIVED,
    STAGE_CLOSED,
)

STAGE_LABELS = {
    STAGE_DRAFT: "Draft",
    STAGE_DATA_READY: "Data Ready",
    STAGE_FINDINGS: "Findings",
    STAGE_ACTION_PROPOSED: "Action Proposed",
    STAGE_APPROVAL: "Approval",
    STAGE_IN_PROGRESS: "In Progress",
    STAGE_MONEY_RECEIVED: "Money Received",
    STAGE_CLOSED: "Closed",
}

ACCESS_RANK = {"view": 1, "comment": 2, "edit": 3, "approve": 4}

COMPANY_ROLES = ("admin", "analyst", "executive", "department_user")


def stage_index(stage: str) -> int:
    try:
        return STAGE_FLOW.index(stage)
    except ValueError as exc:
        raise ValueError(f"Unknown stage: {stage!r}") from exc


def next_stage_allowed(current: str, target: str) -> bool:
    """True when transitioning current -> target is permitted.

    Forward transitions only; target must be a stage later than current and
    the case may not pass through Closed (terminal).
    """
    if current == target:
        return False
    if current == STAGE_CLOSED:
        return False
    ci, ti = stage_index(current), stage_index(target)
    return ti > ci


def access_at_least(member_level: str | None, required: str) -> bool:
    if member_level is None:
        return False
    return ACCESS_RANK.get(member_level, 0) >= ACCESS_RANK[required]


def access_rank(level: str | None) -> int:
    return ACCESS_RANK.get(level or "", 0)
