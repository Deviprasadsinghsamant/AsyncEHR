"""Check starts before receipt replay. Existing linked episodes retain completion paths."""

from backend.clinical.records import as_date, record_key, ref
from backend.facilities.directory import DIRECTORY_KEY
from backend.features import policy
from backend.scheduling.queue import day_key


def chart(tx, cmd, actor, now):
    action, d = cmd.action, cmd.data
    if action not in (
        "availability",
        "publish",
        "reserve",
        "kpis",
        "catalogue-change",
        "save",
        "sign",
        "request-report",
        "ai-permission",
        "book",
        "register",
        "track-plan",
    ):
        return
    live = tx.get("live", {})
    if action in ("book", "register", "reserve"):
        policy.check_intake(live, now)
    if action == "book" and live.get("outpatientV2"):
        policy.ensure(
            live,
            "opd.parallel",
            now,
            policy.site_for(tx.get(DIRECTORY_KEY, {}), d.get("assignment")),
        )
    if action == "kpis":
        policy.ensure(live, "analytics.kpi", now)
    if action == "request-report":
        policy.ensure(live, "patient.upload_requested", now)
    if action == "track-plan" or (
        action == "catalogue-change" and d.get("kind") == "plans"
    ):
        policy.ensure(live, "care.plans", now)
    if action in ("availability", "publish", "reserve") and not (
        action == "publish" and d.get("withdraw")
    ):
        site = ""
        if live.get("outpatientV2") and action != "availability":
            lane = d.get("assignment")
            if action == "reserve":
                slots = tx.get(day_key(as_date(d.get("day"))), {}).get("sessions", [])
                lane = next(
                    (x["assignment"] for x in slots if x["id"] == d.get("id")), None
                )
            site = policy.site_for(tx.get(DIRECTORY_KEY, {}), lane)
            policy.ensure(live, "opd.parallel", now, site)
        policy.ensure(live, "patient.booking", now, site)
    if action in ("save", "sign"):
        site = ""
        if d.get("entry") and live.get("outpatientV2"):
            site = tx.get("encounter-" + ref(d["entry"]), {}).get("facility", "")
        if d.get("referral"):
            policy.ensure(live, "opd.referrals", now, site)
        if d.get("treatment") is not None and not policy.enabled(
            live, "care.plans", now
        ):
            source = (
                tx.get("encounter-" + ref(d["entry"]), {})
                if live.get("outpatientV2") and d.get("entry")
                else tx.get(record_key(ref(cmd.patient)), {})
            )
            prior = source.get("draft") or {}
            if not (
                prior.get("owner") == actor["id"]
                and prior.get("treatment")
                and isinstance(d["treatment"], dict)
                and prior["treatment"]["id"] == d["treatment"].get("id")
            ):
                policy.ensure(live, "care.plans", now)


def operation(tx, cmd, plan, now):
    action, d = cmd.action, cmd.data
    if action == "request-file":
        policy.ensure(tx.get("live", {}), "patient.upload_requested", now)
    if action == "release":
        order = tx.get("order-" + ref(d.get("id")), {})
        if order.get("allowRelease") is False:
            policy.ensure(
                tx.get("live", {}),
                "diagnostics.release",
                now,
                order.get("facility", ""),
            )


def coverage(tx, cmd, plan, now):
    d = cmd.data
    if cmd.action == "coverage" and isinstance(d.get("lanes"), list):
        for lane in d["lanes"]:
            policy.ensure(
                tx.get("live", {}), "intake.vitals", now, policy.site_for(plan, lane)
            )


def admission(tx, action, site, now):
    if action == "request":
        policy.ensure(tx.get("live", {}), "ward.admit", now, site)
    if action in ("receive-stock", "prescribe"):
        policy.ensure(tx.get("live", {}), "pharmacy.dispense", now, site)


def hospital(tx, module, action, site, now):
    if action == "admit":
        policy.ensure(tx.get("live", {}), "ward.admit", now, site)
    if action == "create" or (
        module == "exchange"
        and action in ("export", "send", "import", "retry", "amend")
    ):
        policy.ensure(tx.get("live", {}), "hospital." + module, now, site)
