"""Per-site ward setup and time-limited staff assignments."""

from backend.auth.permissions import CLINICIANS, allow
from backend.clinical.records import as_date, check, integer, ref, string, uid
from backend.facilities.bootstrap import practitioner_id
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.tenants import clinic, default_id
from backend.wards import occupancy

CLINICAL = (*CLINICIANS, "Nurse")
KEY = "ward-directory"


def new_ward(name, kind, count, price, now):
    beds = [occupancy.bed(str(i + 1).zfill(2), kind, now) for i in range(count)]
    return dict(
        id=uid(),
        name=name,
        beds={b["id"]: b for b in beds},
        queue={},
        rates=[dict(version=1, price=price, effective=now.isoformat())],
        updated=now.isoformat(),
        version=1,
    )


def seed(get, put, plan, now):
    if not plan or get(KEY):
        return
    staff = get("org-staff")
    ids = ["9000000000", "9000000088", "9000000077", "9000000078"]
    grants = {
        staff[k]["id"]: dict(start=str(now.date()), through="2099-12-31") for k in ids
    }
    book = dict(facility=plan["primary"], version=1, paused=False, wards={})
    for name, price in (("East ward", 10000), ("West ward", 20000)):
        w = new_ward(name, "Standard", 2, price, now)
        book["wards"][w["id"]] = dict(
            name=name, grants=dict(grants), kinds=["Standard"]
        )
        put("ward-" + w["id"], w)
    put(KEY, book)


def people(tx):
    return {
        m["id"]: dict(name=m["name"], role=m["role"])
        for m in tx.get("org-staff", {}).values()
        if m["enabled"] and m["role"] in CLINICAL
    }


def team(tx, book, wid, now):
    grants = book["wards"][wid]["grants"]
    items = tx.get(DIRECTORY_KEY)["items"]

    def credential(account, member):
        if member["role"] == "Nurse":
            return True
        row = items.get(practitioner_id(clinic.get() or default_id(), account), {})
        if book.get("release") and not any(
            s["id"] == account and s.get("registration")
            for s in tx.get("org-staff", {}).values()
        ):
            return False
        return row.get("active", True) and (
            not row.get("validThrough") or row["validThrough"] >= str(now.date())
        )

    return {
        k: v
        for k, v in people(tx).items()
        if k in grants
        and grants[k]["start"] <= str(now.date()) <= grants[k]["through"]
        and credential(k, v)
    }


def manager(actor, book):
    return allow(actor, "directory.manage", book["facility"])


def access(tx, book, actor, wid, now):
    return wid in book["wards"] and (
        actor["role"] == "Reception" or actor["id"] in team(tx, book, wid, now)
    )


def ward(tx, wid):
    w = tx.get("ward-" + ref(wid))
    check(w, "Unknown ward.", 404)
    return w


def save(tx, w, now):
    w.update(updated=now.isoformat(), version=w["version"] + 1)
    tx.put("ward-" + w["id"], w)


def configure(tx, book, actor, action, d, now):
    check(manager(actor, book), "Ward setup access required.", 403)
    check(
        d.get("setupVersion") == book["version"], "Ward setup changed. Refresh first."
    )
    if action == "create":
        name = string(d.get("name"), 50)
        check(
            len(book["wards"]) < 20
            and all(
                x["name"].casefold() != name.casefold() for x in book["wards"].values()
            ),
            "Choose a unique name. Pilot limit is 20 wards.",
        )
        w = new_ward(
            name,
            string(d.get("kind"), 40),
            integer(d.get("count"), 60),
            integer(d.get("price"), minimum=0),
            now,
        )
        book["wards"][w["id"]] = dict(
            name=name, grants={}, kinds=[next(iter(w["beds"].values()))["kind"]]
        )
        tx.put("ward-" + w["id"], w)
    elif action == "pause":
        check(type(d.get("paused")) is bool, "Choose the rollout state.", 422)
        book["paused"] = d["paused"]
    else:
        wid = ref(d.get("ward"))
        check(wid in book["wards"], "Choose a ward.")
        w = ward(tx, wid)
        if action == "grant":
            member = ref(d.get("member"))
            grants = book["wards"][wid]["grants"]
            if d.get("through"):
                start = as_date(d.get("start"))
                through = as_date(d.get("through"))
                check(
                    member in people(tx) and through >= max(start, now.date()),
                    "Choose an active team member and valid coverage dates.",
                )
                grants[member] = dict(start=str(start), through=str(through))
            else:
                check(member in grants, "This assignment is already inactive.")
                grants.pop(member)
        elif action == "add-bed":
            name = string(d.get("name"), 30)
            check(
                len(w["beds"]) < 60
                and all(
                    b["name"].casefold() != name.casefold() for b in w["beds"].values()
                ),
                "Choose a unique bed label. Pilot limit is 60 beds.",
            )
            bed = occupancy.bed(name, string(d.get("kind"), 40), now)
            w["beds"][bed["id"]] = bed
            book["wards"][wid]["kinds"] = sorted(
                {b["kind"] for b in w["beds"].values()}
            )
            save(tx, w, now)
        elif action == "rate":
            w["rates"].append(
                dict(
                    price=integer(d.get("price"), minimum=0),
                    effective=now.isoformat(),
                    version=len(w["rates"]) + 1,
                )
            )
            save(tx, w, now)
        else:
            check(False, "Unknown setup command.", 422)
    book["version"] += 1
    tx.put(KEY, book)
    return {"version": book["version"]}
