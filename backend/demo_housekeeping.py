"""A small cleaning plan with linen and waste, for the local demo only."""

from datetime import timedelta

from backend.clinical.records import Batch
from backend.demo_outpatient import CODE
from backend.facilities.directory import DIRECTORY_KEY
from backend.housekeeping import linen, places, rounds, waste
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import scope
from backend.scheduling.queue import today

FLOOR = ["Sweep and damp mop the floor", "Wipe surfaces that are touched often"]
TOILET = ["Clean the toilet and basin", "Refill soap", "Mop the floor"]
AREAS = (
    # Names, risk, times, checklist
    (["Minor procedure room"], "High", ["07:30", "13:30", "19:30"], FLOOR),
    (["Consulting rooms", "Laboratory"], "Moderate", ["07:30", "14:00"], FLOOR),
    (["Ground floor toilets"], "High", ["07:00", "11:00", "15:00", "19:00"], TOILET),
    (["Record room"], "Low", ["08:00"], FLOOR[:1]),
)
PEOPLE = ("Asha Example", "Imran Example", "Lata Example")
LINEN = (("Bed sheet", 24), ("Pillow cover", 24), ("Blanket", 10), ("Gown", 16))


def seed_housekeeping(root):
    if not isinstance(root, LocalStore):
        raise ValueError("Local demo only.")

    def create(get, put):
        tx = Batch(get)
        plan = tx.get(DIRECTORY_KEY)
        site = plan["primary"] if plan else ""
        person = tx.get("org-staff", {}).get("9000000067")
        if not (site and person) or tx.get("house-" + site):
            return
        now = today()
        actor = dict(id=person["id"], name=person["name"], role=person["role"])

        def setup(action, **d):
            version = tx.get("house-" + site, {"version": 0})["version"]
            places.change(tx, actor, site, now, action, dict(d, version=version))

        setup(
            "settings",
            urgent=15,
            other=60,
            operator="Example Waste Services",
            phone="",
        )
        setup("person", member=person["id"], through="2099-12-31", lead=True)
        for added, risk, slots, lines in AREAS:
            setup("area", names=added, risk=risk, times=slots, steps=lines)
        recent = str(now.date() - timedelta(days=60))
        for name in PEOPLE:
            setup(
                "worker",
                name=name,
                agency="Example Facility Services",
                trained=recent,
                health=recent,
                hepB=recent,
                tetanus="" if name == PEOPLE[-1] else recent,
            )
        setup("laundry", name="Own laundry", outside=False)
        setup("laundry", name="Example Laundry Service", outside=True)
        house = tx.get("house-" + site)

        def work(module, action, **d):
            return module.ACTIONS[action](tx, actor, site, house, now, d)

        for name, every in (("Pest control", 30), ("Wash curtains", 90)):
            work(
                rounds,
                "task",
                name=name,
                every=every,
                next=str(now.date() + timedelta(days=every // 6)),
            )
        work(rounds, "ask", kind="Spill", place="Waiting area", note="Near the lift")
        for name, _ in LINEN:
            work(linen, "linen-item", name=name)
        known = {x["name"]: k for k, x in linen.load(tx, site)["items"].items()}
        pieces = {known[name]: n for name, n in LINEN}
        work(linen, "linen-buy", pieces=pieces, note="Opening stock")
        par = {known["Bed sheet"]: 4, known["Pillow cover"]: 4, known["Blanket"]: 2}
        work(linen, "linen-place", name="East ward", par=par)
        ward = next(iter(linen.load(tx, site)["places"]))
        work(linen, "linen-round", place=ward, clean=par)
        for colour, bags, grams in (("Yellow", 2, 3400), ("Red", 1, 1200)):
            work(waste, "waste-add", colour=colour, bags=bags, grams=grams)
        tx.flush(put)

    scope(root, CODE).run(create)
