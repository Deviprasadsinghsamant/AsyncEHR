"""Resolve request ownership from current duties. Never grant chart access here."""

from datetime import timedelta

from backend.auth.jobs import front, places
from backend.auth.permissions import CLINICIANS, allow
from backend.clinical.records import as_date, check, find, ref, require, string
from backend.facilities.directory import DIRECTORY_KEY
from backend.notifications.reminders import notify
from backend.operations.common import FINANCE
from backend.scheduling.roster import roster

DESK = ("Reschedule", "New visit", "Cancel")
TEAMS = {"Reception": ("Reception",), "Finance": FINANCE, "Clinical": CLINICIANS}
ROLES = (*CLINICIANS, "Reception", *FINANCE)


def group(kind):
    if kind in DESK:
        return "Reception"
    return "Finance" if kind == "Billing correction" else "Clinical"


def facilities(plan):
    return {
        k: v["name"]
        for k, v in plan.get("items", {}).items()
        if v["kind"] == "facility" and v["active"]
    }


def options(tx, plan, day):
    lanes = roster(tx, day, {"role": "Patient"})
    return [
        dict(
            id=k,
            name=name,
            services={
                a["service"]: a["serviceName"]
                for a in lanes.values()
                if a["facility"] == k
            },
        )
        for k, name in facilities(plan).items()
    ]


class Routing:
    def __init__(self, tx, plan, now):
        self.tx, self.plan, self.now = tx, plan, now
        self.day = str(now.date())
        self.people = {
            x["id"]: x for x in tx.get("org-staff", {}).values() if x["enabled"]
        }
        self.sites = facilities(plan)
        self.settings = tx.get("workflow-settings", {})
        self.lanes = roster(tx, now.date(), {"role": "Reception"})

    def away(self, uid):
        return self.settings.get("away", {}).get(uid, "") >= self.day

    def team(self, site, kind, service=""):
        if site not in self.sites:
            return {}
        roles = TEAMS[group(kind)]
        grants = self.plan.get("operations", {}).get(site, {}).get("grants", {})
        eligible = {
            a["providerId"]
            for a in self.lanes.values()
            if a["facility"] == site
            and a["state"] == "Active"
            and (not service or a["service"] == service)
        }
        found = {
            uid: r["name"]
            for uid, r in self.people.items()
            if (
                r["role"] in roles
                and (
                    uid in eligible
                    if roles == CLINICIANS
                    else grants.get(uid, "") >= self.day
                    if roles == FINANCE
                    else True
                )
            )
            or any({"*", site} & places(r, job, self.day, False) for job in roles)
        }
        if found or roles == CLINICIANS:
            return found
        # Nobody holds this job here, so the facility's managers answer.
        return {
            uid: r["name"]
            for uid, r in self.people.items()
            if r.get("directoryScope") in ("*", site)
        }

    def status(self, row):
        site = row.get("facility") or self.plan["primary"]
        team = self.team(site, row["kind"], row.get("service", ""))
        available = {k: v for k, v in team.items() if not self.away(k)}
        owner = row.get("assigned", "")
        if owner not in available:
            owner = next(iter(available)) if len(available) == 1 else ""
        offer = row.get("offer", {})
        if (
            offer.get("to") not in available
            or offer.get("through", "") < self.day
            or offer.get("by") != owner
        ):
            offer = {}
        return site, team, available, owner, offer

    def inspect(self, row, actor):
        site, team, active, owner, offer = self.status(row)
        uid = actor["id"]
        late = row["due"] < self.day
        offered = offer.get("to") == uid
        mine = owner == uid
        allowed = uid in team
        can_read = allowed and (mine or offered)
        pool = allowed and uid in active and not owner
        exception = (not active or late) and (
            allow(actor, "directory.manage", site) or actor["role"] == "Reception"
        )
        if not (can_read or pool or exception or (late and allowed and uid in active)):
            return
        actions = []
        if offered:
            actions = ["accept", "decline"]
        elif mine:
            actions = ["acknowledge", "close"]
            if offer:
                actions.append("cancel-offer")
            elif len(active) > 1:
                actions.append("offer")
        elif allowed and uid in active:
            actions = ["takeover" if owner else "claim"]
        detail = "Waiting for cover" if offer else row["state"]
        if not active:
            detail = "No active cover · arrange staffing"
        elif not owner:
            detail = "Awaiting assignment"
        return dict(
            id=row["id"],
            facility=site,
            team=group(row["kind"]),
            revision=row.get("revision", 0),
            owner=team.get(owner, group(row["kind"])),
            kind=row["kind"] if allowed else group(row["kind"]) + " request",
            name=row["name"] if can_read else "",
            due=row["due"],
            state=detail,
            handover=bool(offer),
            unassigned=not owner,
            escalated=late or not active,
            actions=actions,
            readable=can_read,
            recipient=offer.get("name", "") if can_read else "",
            choices={k: v for k, v in active.items() if k != uid} if mine else {},
        )


def route(tx, row, data, actor, now):
    if not tx.get("live", {}).get("outpatientV2") or row["kind"] == "Report received":
        return False
    plan = tx.get(DIRECTORY_KEY, {})
    router = Routing(tx, plan, now)
    facility = data.get("facility") or plan["primary"]
    require(
        isinstance(facility, str) and facility in router.sites,
        "Select a current facility.",
    )
    service = data.get("service") or ""
    if service:
        require(
            group(row["kind"]) == "Clinical"
            and any(
                l["facility"] == facility and l["service"] == service
                for l in router.lanes.values()
            ),
            "Choose a service at this facility.",
        )
    row.update(
        facility=facility,
        service=service,
        revision=1,
        assigned=actor["id"] if actor["role"] in CLINICIANS else "",
    )
    _, _, _, owner, _ = router.status(row)
    row["assigned"] = owner
    if owner and row["kind"] != "Recall":
        notify(tx, "staff-" + owner, "incoming", now)
    tx.put(
        "request-event-" + row["id"] + "-1",
        dict(
            action="route",
            by=actor["id"],
            at=now.isoformat(),
            facility=facility,
            team=group(row["kind"]),
            owner=owner,
            due=row["due"],
        ),
    )
    return True


def tasks(tx):
    return [
        x
        for x in tx.get("inbox", {}).get("items", [])
        if x["kind"] != "Report received" and x["state"] in ("Open", "Acknowledged")
    ]


def queue(view):
    actor, tx, now = view.actor, view.tx, view.now
    if view.role not in ROLES and not actor.get("directoryScope"):
        return
    router = Routing(tx, view.plan, now)
    view.locations.update(router.sites)
    view.workflow = dict(
        away=router.settings.get("away", {}).get(view.me, "")
        if router.away(view.me)
        else "",
        canPause=view.role in ROLES,
        revision=router.settings.get("revision", 0),
        policies={
            s: dict(name=n, **router.settings.get("sites", {}).get(s, {}))
            for s, n in router.sites.items()
            if allow(actor, "directory.manage", s)
        },
    )
    for row in tasks(tx):
        item = router.inspect(row, actor)
        if not item:
            continue
        view.site = item["facility"]
        title = "Review handover" if "accept" in item["actions"] else item["kind"]
        view.add(
            "case",
            row["id"],
            title,
            item["name"],
            item["owner"],
            item["due"],
            item["escalated"],
            item["state"],
            handover=item["handover"],
            unassigned=item["unassigned"],
            escalated=item["escalated"],
        )
    for issue in tx.get("inbox", {}).get("deliveryIssues", []):
        if can_recover(issue, actor, view.plan):
            view.site = issue.get("facility") or view.plan["primary"]
            view.add(
                "delivery",
                issue["id"],
                "Resolve failed notification",
                issue["reason"],
                "Delivery follow-up",
                issue["at"],
                True,
                "Use a verified alternative channel",
                escalated=True,
            )
    view.site = ""


def can_recover(issue, actor, plan):
    site = issue.get("facility") or plan["primary"]
    return (
        actor["role"] == "Reception"
        or allow(actor, "directory.manage", site)
        or issue.get("staff") == actor["id"]
    )


def recipient(tx, actor, plan, now, key):
    from backend.clinical.records import record_key
    from backend.clinical.service import audit

    issue = find(tx.get("inbox", {}).get("deliveryIssues", []), ref(key))
    check(can_recover(issue, actor, plan), "Delivery assignment changed.", 403)
    pid = ""
    label = "Clinical team · verify the original notification with the shift lead"
    if issue.get("staff"):
        person = next(
            (x for x in tx.get("org-staff", {}).values() if x["id"] == issue["staff"]),
            None,
        )
        if person:
            label = person["name"] + " · " + person["role"]
    elif (
        front(actor, str(now.date()))["role"] == "Reception"
        and issue.get("target") != "doctor"
    ):
        pid = ref(issue["target"])
        p = tx.get(record_key(pid))
        if p:
            label = (
                p["name"]
                + " · Chart "
                + pid[-6:].upper()
                + " · Phone ending "
                + p["phone"][-4:]
            )
    elif issue.get("target") != "doctor":
        label = "Patient notification · coordinate verification with reception"
    audit(tx, actor, "delivery-review", pid, now, key)
    return dict(recipient=label)


def detail(tx, actor, plan, now, key):
    from backend.clinical.service import audit

    row = find(tasks(tx), ref(key))
    item = Routing(tx, plan, now).inspect(row, actor)
    check(item, "Request no longer available.", 403)
    if item["readable"]:
        item.update(
            text=row["text"],
            reply=row.get("reply", ""),
            at=row["at"],
            chart=row["patient"][-6:].upper(),
            note=row.get("offer", {}).get("reason", "") if item["handover"] else "",
        )
    audit(
        tx, actor, "request-open", row["patient"] if item["readable"] else "", now, key
    )
    return item


def change(tx, actor, plan, now, action, data):
    from backend.clinical.records import integer
    from backend.clinical.service import audit
    from backend.clinical.tasks import resolve_task

    uid = actor["id"]
    if action in ("availability", "policy"):
        s = tx.get("workflow-settings", {})
        check(
            s.get("revision", 0) == data.get("revision"), "Settings changed. Refresh."
        )
        site = ""
        if action == "availability":
            check(actor["role"] in ROLES, "Staff access required.", 403)
            through = string(data.get("through", ""), 10, True)
            if through:
                require(
                    now.date() <= as_date(through) <= now.date() + timedelta(days=90),
                    "Choose up to 90 days.",
                )
            s["away"] = {
                k: v
                for k, v in s.get("away", {}).items()
                if v >= str(now.date()) and k != uid
            }
            if through:
                s["away"][uid] = through
        else:
            site = ref(data.get("facility"))
            check(
                site in facilities(plan) and allow(actor, "directory.manage", site),
                "Facility manager required.",
                403,
            )
            routine = integer(data.get("routine"), 10080, 1)
            s.setdefault("sites", {})[site] = dict(
                urgent=integer(data.get("urgent"), min(1440, routine), 0),
                routine=routine,
            )
        s["revision"] = s.get("revision", 0) + 1
        tx.put("workflow-settings", s)
        audit(tx, actor, "workflow-" + action, "", now, site or uid)
        tx.put(
            "workflow-change-" + str(s["revision"]),
            dict(
                actor=uid,
                at=now.isoformat(),
                action=action,
                facility=site,
                settings=s["sites"][site] if site else through,
            ),
        )
        return {"ok": True}
    key = ref(data.get("id"))
    inbox = tx.get("inbox", {})
    if action == "recover":
        issue = find(inbox.get("deliveryIssues", []), key)
        check(can_recover(issue, actor, plan), "Delivery assignment changed.", 403)
        reason = string(data.get("reason"), 500)
        inbox["deliveryIssues"].remove(issue)
        tx.put("inbox", inbox)
        tx.put(
            "delivery-resolution-" + key,
            dict(issue=issue, by=uid, at=now.isoformat(), reason=reason),
        )
        audit(tx, actor, "delivery-recovery", "", now, key)
        return {"ok": True}
    row = find(tasks(tx), key)
    item = Routing(tx, plan, now).inspect(row, actor)
    check(
        item and action in item["actions"],
        "This request is no longer assigned to you.",
        403,
    )
    check(
        item["revision"] == data.get("revision"), "Request changed. Refresh and review."
    )
    event = dict(
        action=action, by=uid, at=now.isoformat(), previous=row.get("assigned", "")
    )
    row["revision"] = item["revision"] + 1
    row["assigned"] = uid
    row["facility"] = item["facility"]
    if action in ("acknowledge", "close"):
        row.pop("offer", None)
        resolve_task(
            tx,
            dict(
                id=key,
                state="Closed" if action == "close" else "Acknowledged",
                reply=string(data.get("reply"), 500),
            ),
            actor,
            now,
            routed=True,
        )
        event["reply"] = row["reply"]
    else:
        if action in ("takeover", "offer", "decline", "cancel-offer"):
            event["reason"] = string(data.get("reason"), 300)
        if action == "offer":
            to = ref(data.get("to"))
            check(to in item["choices"], "Choose another active colleague.")
            through = as_date(data.get("through"))
            require(
                now.date() <= through <= now.date() + timedelta(days=30),
                "Choose up to 30 days.",
            )
            row["offer"] = dict(
                to=to,
                by=uid,
                name=item["choices"][to],
                through=str(through),
                reason=event["reason"],
            )
            event.update(to=to, through=str(through))
            notify(tx, "staff-" + to, "incoming", now)
        else:
            offer = row.pop("offer", {})
            if action == "decline":
                row["assigned"] = offer["by"]
            if action in ("accept", "decline"):
                notify(tx, "staff-" + offer["by"], "update", now)
        tx.put("inbox", inbox)
    event["owner"] = row["assigned"]
    tx.put("request-event-" + key + "-" + str(row["revision"]), event)
    audit(tx, actor, "request-" + action, row["patient"], now, key)
    return {"ok": True}
