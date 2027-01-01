"""A small pharmacy with invented medicines, for the local demo only."""

from datetime import timedelta

from backend.clinical.records import Batch, catalogue, change_catalogue
from backend.demo_outpatient import CODE
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import scope
from backend.pharmacy import buying, shop
from backend.scheduling.queue import today

MEDICINES = (
    # Name, unit, pack, rule, GST, MRP, packs, days to expiry
    ("Example Tablet", "tablet", 10, shop.OPEN, 5, 2400, 30, 400),
    ("Example Capsule 250", "capsule", 10, shop.H, 5, 11800, 12, 45),
    ("Example Antibiotic 500", "tablet", 6, shop.H1, 5, 18900, 8, 300),
    ("Example Syrup", "bottle", 1, shop.H, 5, 9500, 6, 200),
    ("Example Balm", "tube", 1, shop.OPEN, 18, 6000, 2, 600),
)


def seed_pharmacy(root):
    if not isinstance(root, LocalStore):
        raise ValueError("Local demo only.")

    def create(get, put):
        tx = Batch(get)
        plan = tx.get(DIRECTORY_KEY)
        site = plan["primary"] if plan else ""
        person = tx.get("org-staff", {}).get("9000000066")
        if not (site and person and plan.get("operations")) or tx.get("shop-" + site):
            return
        now = today()
        actor = dict(id=person["id"], name=person["name"], role=person["role"])
        plan["operations"][site]["grants"][person["id"]] = "2099-12-31"
        tx.put(DIRECTORY_KEY, plan)
        catalog = catalogue(tx)
        known = {m["name"]: m["id"] for m in catalog["medicines"] if m["active"]}
        if "Example Tablet" not in known:
            change_catalogue(
                tx,
                dict(
                    kind="medicines", name="Example Tablet", revision=catalog["version"]
                ),
                actor,
            )
            known["Example Tablet"] = catalog["medicines"][-1]["id"]
        shop.configure(
            tx,
            plan,
            site,
            now,
            dict(
                name="Riverside Pharmacy",
                address="1 Example Road, Example City",
                phone="",
                licence="EX-20-0001, EX-21-0001",
                pharmacist=person["name"],
                registration="EX-PH-1",
                tax="Not registered",
                gstin="",
                prefix="PH",
                approve=500000,
                discount=10,
                returnDays=7,
            ),
        )
        sh = shop.opened(tx, site)
        added = shop.add(
            tx,
            site,
            sh,
            [
                dict(
                    name=name,
                    maker="Example Labs",
                    ingredient="",
                    medicine=known.get(name, ""),
                    unit=unit,
                    size=size,
                    loose=size > 1,
                    schedule=rule,
                    hsn="",
                    rate=rate,
                    barcode=f"89000000000{n:02}",
                    rack=f"A{n + 1}",
                    reorder=size * 4,
                    target=size * 20,
                )
                for n, (name, unit, size, rule, rate, *_) in enumerate(MEDICINES)
            ],
        )
        for name in ("Example Distributors", "Sample Medical Agencies"):
            maker = buying.save_supplier(
                tx,
                actor,
                site,
                sh,
                now,
                dict(
                    name=name,
                    address="2 Example Road, Example City",
                    licence="EX-20B-0002",
                    days=30,
                ),
            )
        buying.receive(
            tx,
            actor,
            site,
            sh,
            now,
            dict(
                supplier=maker["id"],
                number="DEMO-1",
                date=str(now.date()),
                total=sum(
                    packs * (mrp * 3 // 5) + (packs * (mrp * 3 // 5) * rate + 50) // 100
                    for _, _, _, _, rate, mrp, packs, _ in MEDICINES
                ),
                short=True,
                lines=[
                    dict(
                        item=x["id"],
                        lot=f"EX-{n + 1:03}",
                        expiry=str(now.date() + timedelta(days=days))[:7],
                        packs=packs,
                        size=size,
                        cost=mrp * 3 // 5,
                        rate=rate,
                        mrp=mrp,
                    )
                    for n, (x, (_, _, size, _, rate, mrp, packs, days)) in enumerate(
                        zip(added, MEDICINES, strict=True)
                    )
                ],
            ),
        )
        tx.flush(put)

    scope(root, CODE).run(create)
