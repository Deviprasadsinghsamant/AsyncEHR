"""Transition tables are the API and drive the role-specific action menu."""

from backend.admin.subscription import check_intake
from backend.auth.permissions import allow
from backend.billing import accounts
from backend.clinical.records import check, integer, phone_index, ref, uid
from backend.expansion import acute, adapters, finance, specialties, units
from backend.expansion.common import (
    KEY,
    MODULES,
    B,
    D,
    F,
    M,
    N,
    R,
    V,
    field,
    patient,
    require,
)
from backend.interop import facility, partners
from backend.operations.common import listing, publish
from backend.wards import directory
from backend.wards.views import header

ALL = (D, N)
BOTH = (D, M)
OPENERS = dict(
    emergency=(D, N, R),
    specialty=(D,),
    network=BOTH,
    theatre=(D,),
    icu=(D,),
    maternity=(D,),
    blood=(B,),
    claims=(F,),
    device=ALL,
    exchange=(D,),
)
STEPS = {
    "emergency": {
        "Arrived": {"triage": ALL},
        "In care": {"reassess": ALL, "handover": [D], "admit": [D], "dispose": [D]},
        "Handover": {"accept": [N], "cancel-handover": [D]},
        "Awaiting admission": {"reconcile": [D], "reassess": ALL},
    },
    "specialty": {
        "Draft": {"save": [D], "cancel": [D]},
        "Review": {"save": [D], "sign": [D], "cancel": [D]},
        "Signed": {"share": [D]},
        "Shared": {"withdraw": [D]},
    },
    "network": {
        "Requested": {"accept": BOTH, "decline": BOTH, "cancel": BOTH},
        "Accepted": {"return": BOTH},
        "Returned": {"review": BOTH},
        "Declined": {"redirect": BOTH, "review": BOTH},
    },
    "theatre": {
        "Booked": {"prepare": [N], "move": [D], "cancel": [D]},
        "Ready": {"start": [D], "abort": ALL},
        "Operating": {"finish": [D]},
        "Recovery": {"recover": [N]},
        "Cleaning": {"clean": [N]},
    },
    "icu": {
        "Monitoring": {"review": ALL, "step-down": [D]},
        "Handover": {"accept": [N]},
    },
    "maternity": {
        "Monitoring": {"review": ALL, "delivery": [D], "step-down": [D]},
        "Postnatal": {"newborn": ALL, "review": ALL, "step-down": [D]},
        "Handover": {"accept": [N]},
    },
    "blood": {
        "Quarantine": {"clear": [V], "discard": [B, V]},
        "Available": {"reserve": [D], "discard": [B, V]},
        "Reserved": {"match": [V], "cancel": [D, V]},
        "Matched": {"issue": [B], "cancel": [D, V]},
        "Issued": {"receive": [N], "cancel": [V]},
        "At bedside": {"complete": ALL},
    },
    "claims": {
        "Coverage checked": {"authorise": [F], "release": [F]},
        "Authorised": {"submit": [F], "release": [F]},
        "Submitted": {"approve": [F], "deny": [F]},
        "Denied": {"appeal": [F], "release": [F]},
        "Approved": {"remit": [F], "release": [F]},
        "Remitted": {"reconcile": [F], "dispute": [F]},
    },
    "device": {"Staged": {"file": ALL, "reject": ALL}},
    "exchange": {
        "Authorised": {"import": [D], "export": [D], "revoke": [D]},
        "Staged": {"file": [D], "revoke": [D]},
        "Prepared": {"ack": [D], "revoke": [D]},
    },
}


def manager(config, u):
    return allow(u, "directory.manage", config["site"])


def access(config, u, module):
    return (
        isinstance(module, str)
        and module in MODULES
        and config["modules"][module]["grants"].get(u["id"]) == u["role"]
    )


def permit(config, u, a, d):
    module = d.get("module")
    require(isinstance(module, str) and module in MODULES)
    if a == "configure":
        require(manager(config, u))
    else:
        require(access(config, u, module))
    return module


def allowed_wards(tx, m, u, now):
    if m in ("icu", "maternity", "blood", "device", "theatre") and u["role"] in ALL:
        book = tx.get(directory.KEY)
        return {wid for wid in book["wards"] if directory.access(tx, book, u, wid, now)}
    return None


def scope(c, u, wards):
    if wards is not None and c.get("ward") and c["ward"] not in wards:
        return False
    if c["module"] == "theatre":
        return u["id"] in (c["owner"], c["nurse"])
    if (
        c["module"] == "specialty"
        and "_packs" in u
        and c.get("specialty") not in u["_packs"]
    ):
        return False
    if c["module"] in ("specialty", "exchange"):
        return u["id"] == c["owner"]
    if c["module"] == "network":
        return u["id"] in (c["owner"], c["receiver"])
    return True


def menu(c, u):
    m, s = c["module"], c["status"]
    if m == "exchange" and c.get("link"):
        return facility.menu(c) if u["role"] == D else []
    actions = [k for k, v in STEPS[m].get(s, {}).items() if u["role"] in v]
    if m == "emergency":
        if not c.get("patient") and s != "Closed":
            actions = [a for a in actions if a not in ("admit", "dispose")] + ["link"]
            if s == "In care" and u["id"] == c["owner"] and u["role"] == D:
                actions.append("unidentified-exit")
            if u["role"] == R:
                actions.append("register")
        if u["id"] != c.get("receiving"):
            actions = [a for a in actions if a != "accept"]
    elif m == "network":
        actions = [
            a
            for a in actions
            if (a in ("accept", "decline", "return")) == (u["id"] == c["receiver"])
        ]
    elif m == "theatre" and u["id"] not in (c["owner"], c["nurse"]):
        actions = []
    return actions


def row(c):
    return {
        k: c[k]
        for k in (
            "id",
            "module",
            "title",
            "label",
            "status",
            "version",
            "updated",
            "due",
            "start",
            "room",
            "owner",
            "specialty",
            "nurse",
            "receiver",
            "receiving",
            "ward",
            "stay",
        )
        if k in c
    }


def team(tx, config, m):
    return {
        x["id"]: dict(name=x["name"], role=x["role"])
        for x in tx.get("org-staff").values()
        if x["enabled"] and access(config, x, m)
    }


def get_case(tx, m, d, u, now):
    c = tx.get("hospital-" + ref(d.get("id")))
    require(c and c["module"] == m and scope(c, u, allowed_wards(tx, m, u, now)))
    return c


def read(tx, config, u, a, d, now):
    if a == "home":
        admin = manager(config, u)
        modules = {
            k: dict(
                name=title,
                description=description,
                allowed=access(config, u, k),
                **{
                    f: v
                    for f, v in config["modules"][k].items()
                    if f
                    in (
                        "active",
                        "clinical",
                        "operations",
                        "training",
                        "recovery",
                        "revision",
                    )
                },
            )
            for k, (title, roles, description) in MODULES.items()
            if (admin or access(config, u, k))
            and ("_packs" not in u or config["modules"][k].get("evidence"))
        }
        require(modules)
        return dict(staff=u, manager=admin, modules=modules, now=now.isoformat())
    m = permit(config, u, a, d)
    if a == "search":
        require(u["role"] in OPENERS[m] or (m == "blood" and u["role"] == D))
        return dict(
            items=[
                header(p)
                for p in tx.get(phone_index(field(d, "phone", 24)), {}).get(
                    "people", []
                )
            ]
        )
    if a == "invoices":
        require(m == "claims")
        p = patient(tx, d)
        acc = accounts.account(tx, config["site"], p["id"])
        return dict(
            items=[
                dict(id=x["id"], balance=x["balance"])
                for x in acc["invoices"].values()
                if x["balance"] and not x.get("claim")
            ]
        )
    page = integer(d.get("page", -1), 100000, -1)
    if a == "list":
        entries = listing(tx, "hospital-list-" + m, page)
        wards = allowed_wards(tx, m, u, now)
        entries["items"] = [x for x in entries["items"] if scope(x, u, wards)]
        extra = {}
        if m == "exchange":
            extra["partners"] = partners.options(tx, config["site"], "Facility")
        if m == "specialty":
            extra["packs"] = {
                k: v
                for k, v in specialties.PACKS.items()
                if k in u.get("_packs", specialties.PACKS)
            }
        if m == "device":
            extra["device"] = config["modules"][m].get("resource", "DEMO-MONITOR")
        if m == "emergency" and u["role"] == D:
            book = tx.get(directory.KEY)
            extra["wards"] = {
                k: dict(
                    name=v["name"],
                    kinds=v["kinds"],
                    team=directory.team(tx, book, k, now),
                )
                for k, v in book["wards"].items()
                if directory.access(tx, book, u, k, now)
            }
        if m == "claims":
            shifts = listing(
                tx,
                "shifts-" + config["site"],
                integer(d.get("shiftPage", -1), 100000, -1),
            )
            extra["shifts"] = [
                s
                for s in shifts["items"]
                if s["operator"] == u["id"]
                and s["state"] == "Open"
                and s["day"] == str(now.date())
            ]
        return dict(
            entries=entries,
            asOf=now.isoformat(),
            canCreate=config["modules"][m]["active"] and u["role"] in OPENERS[m],
            team=team(tx, config, m),
            **extra,
        )
    c = get_case(tx, m, d, u, now)
    if a == "events":
        require(u["role"] != R)
        return listing(tx, "hospital-events-" + c["id"], page)
    check(a == "detail", "Unknown view.", 422)
    view = row(c) if u["role"] == R else dict(c)
    actions = menu(c, u)
    if m == "exchange" and c.get("link"):
        actions = facility.present(tx, c, view, actions, now)
    elif m == "exchange" and c["status"] != "Prepared":
        view.pop("packet", None)
    if c.get("patient"):
        view["suffix"] = c["patient"][-6:].upper()
    if m == "claims":
        inv = accounts.account(tx, config["site"], c["patient"])["invoices"][
            c["invoice"]
        ]
        view["patientRemaining"] = inv["balance"] - inv.get("reserved", 0)
    return dict(item=view, actions=actions)


def command(tx, config, u, a, d, now):
    m = permit(config, u, a, d)
    settings = config["modules"][m]
    if a == "configure":
        check(
            d.get("version") == settings["revision"] and type(d.get("active")) is bool,
            "Refresh the module settings.",
        )
        settings.update(
            active=d["active"],
            training=field(d, "training"),
            recovery=field(d, "recovery"),
            revision=settings["revision"] + 1,
        )
        tx.put(KEY, config)
        tx.put(
            f"pilot-setting-{m}-{settings['revision']}",
            dict(settings, actor=u["id"], at=now.isoformat()),
        )
        return dict(id=config["site"], version=settings["revision"])
    if a == "create":
        require(u["role"] in OPENERS[m])
        if m in ("specialty", "theatre", "network", "exchange"):
            check_intake(tx.get("live", {}), now.date())
        if m == "specialty":
            require(d.get("specialty") in u.get("_packs", specialties.PACKS))
        check(settings["active"], "New work paused. Existing cases remain available.")
        c = dict(id=uid(), module=m, version=0, created=now.isoformat(), owner=u["id"])
        if m not in ("blood", "emergency"):
            p = patient(tx, d)
            c.update(patient=p["id"], label=p["name"])
    else:
        c = get_case(tx, m, d, u, now)
        check(
            c["version"] == d.get("version"),
            "Case changed. Refresh and review it again.",
        )
        require(a in menu(c, u))
    previous = c.get("status")
    if m in ("emergency", "theatre", "network"):
        {
            "emergency": acute.emergency,
            "theatre": acute.theatre,
            "network": adapters.network,
        }[m](tx, c, a, d, u, now, config)
    elif m == "exchange" and (
        c.get("link") or (a == "create" and ("_packs" in u or "subject" in d))
    ):
        facility.apply(tx, c, a, d, u, now, config["site"])
    elif m in ("device", "exchange"):
        handler = adapters.device if m == "device" else adapters.exchange
        handler(tx, c, a, d, u, now, settings)
    elif m == "claims":
        finance.apply(tx, c, a, d, u, now, config["site"])
    else:
        {
            "specialty": specialties.apply,
            "icu": units.inpatient,
            "maternity": units.inpatient,
            "blood": units.blood,
        }[m](tx, c, a, d, u, now)
    c.update(version=c["version"] + 1, updated=now.isoformat())
    event = dict(
        id=uid(),
        action=a,
        by=u["name"],
        actor=u["id"],
        at=now.isoformat(),
        previous=previous,
        status=c["status"],
        version=c["version"],
        details={
            k: v
            for k, v in d.items()
            if k
            not in (
                "identity",
                "phone",
                "payload",
                "patient",
                "module",
                "id",
                "version",
                "shift",
            )
        },
    )
    check(len(str(event)) <= 11500, "Event too large.", 422)
    publish(tx, "hospital-events-" + c["id"], event, dict(event))
    publish(tx, "hospital-list-" + m, c, dict(row(c), linked=bool(c.get("patient"))))
    tx.put("hospital-" + c["id"], c)
    return dict(id=c["id"], version=c["version"], status=c["status"])
