"""Service-specific outpatient plans and release-only patient summaries."""

from backend.clinical.records import (
    as_date,
    check,
    document,
    fields,
    record_key,
    require,
)
from backend.clinical.tasks import task
from backend.features import policy

REVIEW_FIELDS = {
    "intervalChanges": "Changes since the last visit",
    "tolerance": "Medication use and tolerance",
    "monitoring": "Home readings and monitoring",
    "barriers": "Concerns and barriers to care",
}
PUBLIC = "nextStep nextStepHi goal goalHi"
PRIVATE = "problem goal progress actions teamTask"


def handout(data):
    require(
        isinstance(data, dict) and set(data) <= set(PUBLIC.split() + ["reviewDate"]),
        "Check patient instructions.",
    )
    clean = fields(data, PUBLIC, 600, True)
    if data.get("reviewDate"):
        clean["reviewDate"] = str(as_date(data["reviewDate"]))
    return {k: v for k, v in clean.items() if v}


def validate(raw):
    require(
        isinstance(raw, dict)
        and set(raw)
        <= set(PRIVATE.split() + ["revision", "state", "due", "carryReminder"]),
        "Invalid care plan fields.",
    )
    revision = raw.get("revision")
    require(type(revision) is int and revision >= 0, "Refresh the plan revision.")
    state = raw.get("state", "Active")
    require(state in ("Active", "Completed", "On hold"), "Choose a care plan status.")
    clean = fields(raw, PRIVATE, 1000, True)
    if raw.get("carryReminder") is True:
        clean["carryReminder"] = True
    clean["due"] = str(as_date(raw["due"])) if raw.get("due") else ""
    return {**clean, "revision": revision, "state": state}


def reminder(tx, plan):
    key = plan.get("task")
    if not key:
        return ""
    return tx.get("task-" + key, {}).get("state", "Open")


def attach(tx, row, chart):
    if (row.get("form") or {}).get("kind") not in ("general", "generic"):
        return
    p = tx.get(record_key(row["patient"]))
    current = p.get("continuity", {}).get(row["service"])
    if current:
        chart["carePlan"] = {**current, "taskState": reminder(tx, current)}


def save(tx, row, raw, now):
    require(
        row["form"]["kind"] in ("general", "generic"),
        "Use the specialty treatment plan.",
    )
    plan = validate(raw)
    p = tx.get(record_key(row["patient"]))
    current = p.get("continuity", {}).get(row["service"], {})
    check(
        current.get("revision", 0) == plan["revision"],
        "Care plan changed. Reopen the chart and review the current version.",
    )
    if (
        not current
        or current.get("state") == "Completed"
        and plan["state"] != "Completed"
    ):
        policy.ensure(tx.get("live", {}), "care.plans", now)
    return plan


def commit(tx, p, row, actor, now, cmd):
    """Called inside signing. A replay of the sign receipt cannot post another recall."""
    draft = p["draft"]
    raw = draft.get("carePlan")
    if not raw:
        return {}
    plan = save(tx, row, raw, now)
    require(
        any(plan[k] for k in ("problem", "goal", "actions", "progress")),
        "Enter a plan detail or remove the empty plan.",
    )
    current = p.setdefault("continuity", {}).get(row["service"], {})
    previous = reminder(tx, current)
    carry = plan.pop("carryReminder", False)
    if carry:
        check(
            previous in ("Open", "Acknowledged"),
            "The previous reminder was resolved. Refresh the plan before signing.",
        )
    if previous in ("Open", "Acknowledged"):
        check(
            all(current[k] == plan[k] for k in ("due", "teamTask")),
            "Close the previous team follow-up in Pending actions before replacing it.",
        )
        plan["task"] = current["task"]
    elif plan["due"] or plan["teamTask"]:
        require(
            plan["due"] and plan["teamTask"], "Add both a follow-up task and its date."
        )
        require(
            plan["state"] != "Completed",
            "Remove the new reminder before completing this plan.",
        )
        linked = task(
            tx,
            p,
            {
                "kind": "Recall",
                "due": plan["due"],
                "text": plan["teamTask"],
                "facility": row["facility"],
                "service": row["service"],
            },
            actor,
            now,
        )
        linked["source"] = row["id"]
        plan["task"] = linked["id"]
    require(
        not (cmd.get("recallDue") and plan.get("task")),
        "Use one follow-up reminder per visit.",
    )
    plan.update(
        revision=plan["revision"] + 1,
        updated=now.isoformat(),
        author=actor["name"],
        entry=row["id"],
    )
    p["continuity"][row["service"]] = plan
    draft["carePlan"] = plan
    return {"planRevision": plan["revision"], "planTask": plan.get("task")}


def overview(tx, p, actor, chart, now):
    # Derive all links from the already permission-filtered timeline. Never read
    # staff plans, drafts or encounter notes for this projection.
    result = {"asOf": now.isoformat()}
    scope = actor["scope"]
    if scope == "Patient" and chart.get("queueEnabled"):
        from backend.scheduling.visibility import personal

        result["queue"] = personal(tx, actor, now)
    if scope == "Patient":
        today = str(now.date())
        result["tests"] = sorted(
            (x for x in p.get("testSlots", {}).values() if x["start"][:10] >= today),
            key=lambda x: x["start"],
        )
    if scope in ("Patient", "Family"):
        latest = next((m for m in chart["timeline"] if m["kind"] == "Summary"), None)
        if latest:
            if latest["status"] != "Issued":
                result["amended"] = True
            else:
                doc = document(tx, p, latest["id"])
                content = doc["content"]
                result["visit"] = {
                    "id": latest["id"],
                    "at": doc["at"],
                    "author": doc["author"],
                    **{
                        k: content[k]
                        for k in (
                            "facility",
                            "specialty",
                            "complaint",
                            "exam",
                            "assessment",
                            "plan",
                            "advice",
                            "followUp",
                            "tests",
                            "instructions",
                        )
                        if content.get(k)
                    },
                }
    return result
