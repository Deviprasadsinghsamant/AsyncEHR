"""Permission-bound action pages. All keys are derived from the current tenant."""

from datetime import timedelta

from fastapi import HTTPException, Query, Request

from backend.auth import jobs
from backend.auth.permissions import CLINICIANS, LEGACY, allow
from backend.clinical import intake
from backend.clinical.records import check
from backend.clinical.service import audit
from backend.expansion import service
from backend.operations.common import FINANCE, OPERATOR, VERIFY, sites
from backend.scheduling.queue import day_key
from backend.scheduling.roster import roster
from backend.wards import directory, rollout, views

from .projections import finance, orders, page


def positions(tx, actor, plan, day):
    """The same person in each of their jobs.

    A manager can always work the front desk and the billing desk. Their own list
    shows that work only while nobody else in the clinic does it.
    """
    found = [actor]
    if not plan.get("outpatientV2"):
        return found
    for job in jobs.GIVEN:
        if job != actor["role"] and jobs.places(actor, job, day, implied=False):
            found.append(jobs.act_as(actor, (job,), day, implied=False))
    held = {x["role"] for x in found}

    def alone(site, *names):
        return not any(
            jobs.others(tx, plan, actor, name, site, day, implied=False)
            for name in names
        )

    for job, names in (
        (jobs.FRONT, (jobs.FRONT,)),
        (jobs.SUPERVISOR, FINANCE),
    ):
        if held & set(names) or not jobs.places(actor, job, day):
            continue
        where = [
            k
            for k, r in plan["items"].items()
            if r["kind"] == "facility"
            and r["active"]
            and allow(actor, "directory.manage", k)
            and alone(k, *names)
        ]
        if where:
            found.append(dict(actor, role=job, post=actor["role"], where=where))
    return found


def merge(views):
    """One list. The same task is shown once, for the first job it belongs to."""
    items, more = {}, {}
    for view in views:
        for x in view.items:
            old = items.get(x["key"])
            if old and (old["title"] == x["title"] or x["kind"] == "queue"):
                continue
            if old:
                x = dict(x, key=x["key"] + ":" + view.role)
            if "post" in view.actor:
                x = dict(x, job=view.role)
            items[x["key"]] = x
        more.update({x["source"]: x for x in view.more})
    return list(items.values()), list(more.values())


class Worklist:
    def __init__(self, tx, actor, plan, now, source, before):
        self.tx, self.actor, self.plan, self.now = tx, actor, plan, now
        self.role, self.me = actor["role"], actor["id"]
        self.today = str(now.date())
        self.source, self.before = source, before
        self.items = []
        self.more = []
        self.sources = set()
        self.locations = {}
        self.workflow = None
        self.warnings = []
        self.site = ""

    def add(
        self,
        kind,
        key,
        title,
        subject="",
        owner="",
        due=None,
        urgent=False,
        detail="",
        suffix="",
        **extra,
    ):
        self.items.append(
            dict(
                key=":".join((kind, self.site, key, suffix)),
                kind=kind,
                id=key,
                title=title,
                subject=subject,
                owner=owner or self.role,
                due=due or None,
                urgent=bool(urgent),
                detail=detail,
                facility=self.site,
                location=self.locations.get(self.site, ""),
                **extra,
            )
        )

    def window(self, source, title, items=None, key=None):
        self.sources.add(source)
        if self.source and self.source != source:
            return []
        if key:
            entries, more = page(self.tx, key, self.before)
        else:
            start = 0 if not self.source else self.before
            entries = items[start : start + 3]
            more = start + 3 if len(items) > start + 3 else -1
        if more >= 0:
            self.more.append(dict(source=source, label=title, before=more))
        return entries

    def clinic(self):
        tx, me, role = self.tx, self.me, self.role
        multi = self.plan.get("outpatientV2")
        if role == "Nurse" and multi:
            lanes = intake.duties(tx, self.actor, self.now)
        elif multi and role in (*CLINICIANS, "Reception"):
            lanes = roster(tx, self.now.date(), self.actor)
        else:
            lanes = {}
        if multi and not self.source:
            from .routing import queue

            queue(self)
        if role in (*CLINICIANS, "Reception", "Nurse"):
            if not self.source:
                if role == "Dentist":
                    inbox = tx.get("inbox", {})
                    for x in inbox.get("items", []):
                        if multi and (x["kind"] != "Report received" or x.get("order")):
                            continue
                        if x["state"] in ("Open", "Acknowledged"):
                            self.add(
                                "inbox",
                                x["id"],
                                x["kind"],
                                x["name"],
                                "Clinic inbox",
                                x["due"],
                            )
                    for issue in [] if multi else inbox.get("deliveryIssues", []):
                        self.add(
                            "inbox",
                            issue["id"],
                            "Review delivery failure",
                            owner="Clinic inbox",
                            urgent=True,
                            suffix="delivery",
                        )
                if role in CLINICIANS and multi:
                    for r in tx.get("referrals-" + me, {}).values():
                        incoming = (
                            r["receiver"] == me
                            and lanes.get(r["to"], {}).get("state") == "Active"
                        )
                        if (
                            r["sender"] == me
                            and r["status"] == "Pending"
                            and r["due"] <= self.today
                        ):
                            self.add(
                                "referral",
                                r["id"],
                                "Check pending referral",
                                r["name"],
                                r["recipient"],
                                r["due"],
                                detail="Awaiting acceptance",
                            )
                        if (incoming and r["status"] in ("Pending", "Accepted")) or (
                            r["sender"] == me and r["status"] == "Returned"
                        ):
                            self.add(
                                "referral",
                                r["id"],
                                {
                                    "Pending": "Accept referral",
                                    "Accepted": "Send return report",
                                    "Returned": "Review return report",
                                }[r["status"]],
                                r["name"],
                                self.actor["name"],
                                r["due"],
                                detail=r["status"],
                            )
                    for key, r in tx.get("private-alerts-" + me, {}).items():
                        self.add(
                            "private",
                            key,
                            "Review access to your private notes",
                            r["label"],
                            self.actor["name"],
                            r["at"][:10],
                            detail=r["name"] + " · " + r["reason"],
                        )
                    for r in tx.get("unfinished-" + me, {}).values():
                        self.add(
                            "draft",
                            r["id"],
                            "Finish consultation",
                            r["name"],
                            self.actor["name"],
                            detail=r["serviceName"],
                            dental=r["dental"],
                            lane=r["assignment"],
                        )
                if role == "Reception":
                    for r in tx.get(day_key(self.now.date()), {}).get(
                        "appointments", []
                    ):
                        if r["status"] == "Scheduled" and (
                            not multi or r.get("assignment") in lanes
                        ):
                            self.add(
                                "appointment",
                                r["id"],
                                "Check in appointment",
                                r["name"],
                                "Reception",
                                self.today + "T" + r["time"],
                                detail=r.get("dentist", ""),
                                lane=r.get("assignment", ""),
                            )
            ids = sorted(lanes) if multi else ([""] if role in LEGACY else [])
            selected = self.window("lanes", "More outpatient queues", ids)
            tx.prefetch(["lane-" + k for k in selected if k])
            for lane in selected:
                context = lanes.get(lane, {})
                self.site = context.get("facility", "")
                if self.site:
                    self.locations[self.site] = context["facilityName"]
                for t in tx.get("lane-" + lane if lane else "live", {}).get(
                    "active", []
                ):
                    state = t["status"]
                    urgent = t.get("urgent") and not t.get("acknowledged")
                    if role == "Nurse":
                        if state != "Intake" and not (
                            urgent and state in ("Waiting", "In consultation")
                        ):
                            continue
                        title = "Review urgent intake" if urgent else "Record vitals"
                    elif role == "Reception":
                        if state == "In consultation":
                            continue
                        title = "Manage queue"
                    else:
                        title = (
                            "Resume visit"
                            if state == "In consultation"
                            else "Review queue"
                        )
                    self.add(
                        "intake" if role == "Nurse" else "queue",
                        t["id"],
                        title,
                        t["name"],
                        self.actor["name"]
                        if role == "Nurse"
                        else context.get("dentist", "Clinic team"),
                        urgent=urgent or t.get("priority"),
                        detail=" · ".join(
                            filter(
                                None,
                                [
                                    str(t.get("token") or ""),
                                    state,
                                    context.get("roomName"),
                                ],
                            )
                        ),
                        lane=lane,
                    )
        self.site = ""
        if self.source:
            return
        if self.role == "Facility admin" and not self.plan.get("revision"):
            self.add("settings", "setup", "Set up your facility")
        for key, entry in self.plan.get("items", {}).items():
            self.site = entry.get("facility", key)
            if not allow(self.actor, "directory.manage", self.site) or not entry.get(
                "active"
            ):
                continue
            if entry["kind"] == "facility":
                self.locations[key] = entry["name"]
                config = self.plan.get("operations", {}).get(key, {})
                if (
                    not self.plan.get("outpatientV2")
                    or config.get("paused")
                    or not config.get("enabled")
                ):
                    self.add(
                        "settings",
                        key,
                        "Review service setup",
                        entry["name"],
                        "Facility manager",
                    )
            until = entry.get("validThrough")
            if until and until <= str(self.now.date() + timedelta(days=14)):
                self.add(
                    "settings",
                    key,
                    "Review expiring coverage",
                    entry.get("name", entry["kind"]),
                    "Facility manager",
                    until,
                )
        self.site = ""

    def bookings(self):
        if self.source or not self.plan.get("outpatientV2"):
            return
        from backend.operations.bookings import pending

        def locate(site, name):
            self.site = site
            self.locations[site] = name

        pending(self.tx, self.actor, self.plan, self.now, self.add, locate)
        from backend.transfers.cases import pending as transfers

        transfers(self.tx, self.actor, self.plan, self.now, self.add, locate)
        from backend.safety.register import pending as safety

        safety(self.tx, self.actor, self.plan, self.now, self.add, locate)
        from backend.housekeeping.report import pending as housekeeping

        housekeeping(self.tx, self.actor, self.plan, self.now, self.add, locate)
        from backend.rota.report import pending as rosters

        rosters(self.tx, self.actor, self.plan, self.now, self.add, locate)
        self.site = ""

    def operations(self):
        if self.role not in (
            *CLINICIANS,
            *OPERATOR,
            VERIFY,
            *FINANCE,
        ) or not self.plan.get("outpatientV2"):
            return
        enabled = sites(self.tx, self.actor, self.plan, self.now)
        self.locations.update(enabled)
        for site, name in enabled.items():
            self.site = site
            if not self.plan.get("operations", {}).get(site, {}).get("enabled"):
                if self.role == "Finance supervisor" and not self.source:
                    self.add("tariff", site, "Review pricing and activate", name)
                continue
            kinds = ("accounts", "shifts") if self.role in FINANCE else ("orders",)
            for k in kinds:
                key = k + "-" + site
                if self.source and self.source != key:
                    continue
                rows = self.window(key, "Earlier " + k + " · " + name, key=key)
                if k == "orders":
                    if not self.source and self.role in (*CLINICIANS, VERIFY):
                        from .deadlines import priority

                        extra, missing, overflow = priority(self.tx, key, self.now)
                        rows = rows + extra
                        if missing:
                            self.warnings.append(
                                f"{name} · {missing} older pages awaiting reconciliation. Refresh to check the next two."
                            )
                        if overflow:
                            self.warnings.append(
                                f"{name} · More deadline pages. Load earlier orders before handover."
                            )
                    orders(
                        self.tx,
                        self.actor,
                        site,
                        self.now,
                        rows,
                        self.add,
                        not self.source,
                    )
                else:
                    finance(
                        self.actor,
                        k,
                        rows,
                        self.add,
                        # Nobody else may approve a till, so its own cashier does.
                        k == "shifts"
                        and not jobs.others(
                            self.tx,
                            self.plan,
                            self.actor,
                            jobs.SUPERVISOR,
                            site,
                            self.today,
                        ),
                    )

    def pharmacy(self):
        """Prescriptions to fill today, and orders and tills to approve."""
        manages = self.actor.get("directoryScope")
        if (
            self.source
            or not self.plan.get("outpatientV2")
            or not (manages or self.role in ("Pharmacist", "Finance supervisor"))
        ):
            return
        from backend.pharmacy import buying, counter, shop

        for site, name in shop.places(self.tx, self.actor, self.plan, self.now).items():
            self.site = site
            self.locations[site] = name
            if self.role == "Pharmacist":
                rows = self.tx.get(counter.day_key(site, self.today), {}).values()
                waiting = [x for x in rows if x["state"] == counter.WAITING]
                if waiting:
                    self.add(
                        "counter",
                        site,
                        "Fill prescriptions",
                        f"{len(waiting)} waiting",
                        "Pharmacy",
                    )
            else:
                for x in self.tx.get("shop-open-" + site, {}).values():
                    if x["status"] == buying.WAITING:
                        self.add(
                            "counter",
                            x["id"],
                            "Approve a purchase order",
                            x["supplierName"],
                            "Facility manager or finance",
                            detail=buying.rupees(x["total"]),
                        )
                # Finance supervisors already see every till in their own list.
                if self.role == "Finance supervisor":
                    continue
                for x in counter.differences(self.tx, site):
                    self.add(
                        "counter",
                        site,
                        "Approve a till difference",
                        x["till"],
                        "Facility manager",
                        detail=buying.rupees(abs(x["variance"])),
                        suffix=x["id"],
                    )

    def wards(self, book):
        self.site = book["facility"]
        self.locations[self.site] = self.plan["items"][self.site]["name"]
        if self.role == "Pharmacist":
            if not self.source:
                for k, r in self.tx.get("pharmacy-queue", {}).items():
                    if r["state"] == "Dispensed":
                        continue
                    title = {
                        "Ordered": "Verify medicine",
                        "Verified": "Dispense medicine",
                    }.get(r["state"], "Reconcile remaining stock")
                    self.add(
                        "pharmacy",
                        k,
                        title,
                        r["name"],
                        "Pharmacy",
                        r.get("start"),
                        detail=r["medicine"],
                    )
            return
        if (
            directory.manager(self.actor, book)
            and not self.source
            and (book["paused"] or not book["wards"])
        ):
            self.add(
                "wardSetup", self.site, "Review ward setup", owner="Facility manager"
            )
        ids = sorted(
            k
            for k in book["wards"]
            if directory.access(self.tx, book, self.actor, k, self.now)
        )
        for wid in self.window("wards", "More wards", ids):
            board = views.project(
                self.tx, book, self.actor, directory.ward(self.tx, wid), self.now
            )
            for r in board["queue"]:
                if self.role == "Reception":
                    if r["status"] == "Admitted":
                        continue
                    title = "Coordinate admission"
                elif self.me == r.get("handover"):
                    title = "Review shift handover"
                elif self.me not in (r["doctor"], r["nurse"]):
                    continue
                elif r["status"] != "Admitted":
                    title = "Review admission"
                elif r.get("review"):
                    title = "Review correction"
                elif r.get("stage"):
                    title = "Review discharge"
                elif r.get("transfer"):
                    title = "Review transfer"
                elif r.get("tasks") or r.get("due"):
                    title = "Review bedside work"
                else:
                    continue
                self.add(
                    "ward",
                    r["id"],
                    title,
                    r["label"],
                    self.actor["name"],
                    r.get("due") or (r.get("hold") or {}).get("expires"),
                    r.get("escalated"),
                    board["name"] + " · " + r["status"],
                    ward=wid,
                )
            if self.role in CLINICIANS:
                for r in self.tx.get("ward-follow-" + wid, {}).values():
                    if self.me in (r.get("owner"), r.get("backup")):
                        self.add(
                            "wardFollow",
                            r["id"],
                            "Review discharge follow-up",
                            r["label"],
                            self.actor["name"],
                            r["due"],
                            detail=board["name"],
                            ward=wid,
                        )

    def hospital(self, config):
        self.site = config["site"]
        self.locations[self.site] = self.plan["items"][self.site]["name"]
        for m, (title, *_) in service.MODULES.items():
            if not service.access(config, self.actor, m):
                continue
            rows = self.window(
                "hospital-" + m, "Earlier · " + title, key="hospital-list-" + m
            )
            if not rows:
                continue
            allowed = service.allowed_wards(self.tx, m, self.actor, self.now)
            for r in rows:
                if not service.scope(r, self.actor, allowed):
                    continue
                if not service.menu(dict(r, patient=r.get("linked", True)), self.actor):
                    continue
                if r["status"] in ("Shared", "Closed", "Cancelled"):
                    continue
                self.add(
                    "hospital",
                    r["id"],
                    "Review " + title.lower(),
                    r.get("label") or r.get("title", ""),
                    self.role,
                    r.get("due") or r.get("start"),
                    m == "emergency",
                    r["status"],
                    suffix=m,
                    module=m,
                )


def mount(router, run, store, demo, ward_gate, service_gate):
    @router.get("/actions")
    def pending(
        request: Request,
        source: str = Query("", max_length=80),
        before: int = Query(10000000, ge=0, le=10000000),
    ):
        def read(tx, actor, plan, now):
            views = [
                Worklist(tx, x, plan, now, source, before)
                for x in positions(tx, actor, plan, str(now.date()))
            ]
            for view in views:
                view.clinic()
                view.bookings()
                view.operations()
                view.pharmacy()
            view = views[0]
            if (
                plan.get("outpatientV2")
                and plan.get("wardPilot")
                and rollout.enabled(demo())
            ):
                rollout.boundary(store, demo())
                for gate, collect in [
                    (ward_gate, view.wards),
                    (service_gate, view.hospital),
                ]:
                    try:
                        config = gate(tx, plan, actor, now)
                    except HTTPException as e:
                        if e.status_code != 403:
                            raise
                        continue
                    collect(config)
            check(
                not source or any(source in x.sources for x in views),
                "Access changed. Refresh pending actions.",
                403,
            )
            items, more = merge(views)
            if items:
                audit(tx, actor, "pending-actions", "", now, source or "overview")
            return dict(
                items=items,
                workflow=view.workflow
                or next((x.workflow for x in views if x.workflow), None),
                warnings=list(dict.fromkeys(w for x in views for w in x.warnings)),
                more=more,
                asOf=now.isoformat(),
                today=view.today,
                actor=actor["id"],
            )

        return run(request, read, legacy_read=True)
