"""Diet orders and the meal list a ward gives to the kitchen."""

from datetime import timedelta

from backend.clinical.records import as_date, check, integer, ref, require, string
from backend.wards import directory, occupancy
from backend.wards.medicines import point

NIL = "Nil by mouth"
DIETS = (
    "Normal",
    "Soft",
    "Minced or blended",
    "Liquid",
    "Clear liquid",
    "Tube feed",
    NIL,
)
FOOD = ("Vegetarian", "Vegetarian with egg", "Non-vegetarian", "Jain", "Vegan")
NEEDS = (
    "Diabetic",
    "Low salt",
    "Low fat",
    "Kidney diet",
    "High protein",
    "Small, frequent meals",
)
# The usual time decides whether a planned fast has started by then.
MEALS = {
    "Breakfast": "08:00",
    "Lunch": "13:00",
    "Evening snack": "16:30",
    "Dinner": "20:00",
}
OUTCOMES = ("Served", "Refused", "Not served")


def order(r, actor, d, now):
    kind, needs = d.get("type"), d.get("needs", [])
    require(kind in DIETS and d.get("food") in FOOD, "Choose the diet and food type.")
    require(
        isinstance(needs, list)
        and len(set(needs)) == len(needs) <= len(NEEDS)
        and all(x in NEEDS for x in needs),
        "Choose the needs from the list.",
    )
    fast = ""
    if d.get("nilFrom") and kind != NIL:
        start = point(d["nilFrom"], now)
        check(
            now - timedelta(days=1) <= start <= now + timedelta(days=7),
            "Plan nil by mouth within the next seven days.",
        )
        fast = start.isoformat()
    r["diet"] = dict(
        type=kind,
        food=d["food"],
        needs=needs,
        allergies=string(d.get("allergies"), 200),
        fluid=integer(d["fluid"], 10000, 100) if d.get("fluid") else 0,
        nilFrom=fast,
        note=string(d.get("note", ""), 300, not (fast or kind == NIL)),
        by=actor["name"],
        at=now.isoformat(),
    )
    return dict(r["diet"])


def stop(diet, day, meal):
    """Why a tray must not go out, or nothing."""
    if not diet:
        return "No diet order"
    if diet["type"] == NIL:
        return NIL
    if diet["nilFrom"] and diet["nilFrom"][:16] <= f"{day}T{MEALS[meal]}":
        return NIL + " from " + diet["nilFrom"][11:16]
    return ""


def key(ward, day):
    return f"ward-meals-{ward}-{day}"


def slot(d, now):
    day = as_date(d.get("day"))
    require(
        abs((day - now.date()).days) <= 1 and d.get("meal") in MEALS,
        "Choose a meal for yesterday, today or tomorrow.",
    )
    return str(day), d["meal"]


def sheet(tx, book, actor, d, now):
    """One ward, or every ward this person covers."""
    day, meal = slot(d, now)
    wards = [ref(d["ward"])]
    if d.get("all"):
        wards = [k for k in book["wards"] if directory.access(tx, book, actor, k, now)]
    tx.prefetch(["ward-" + k for k in wards] + [key(k, day) for k in wards])
    result = []
    for wid in wards:
        w = directory.ward(tx, wid)
        done = tx.get(key(wid, day), {}).get(meal, {})
        rows = []
        for x in w["queue"].values():
            if not x.get("bed"):
                continue
            diet = x.get("diet")
            rows.append(
                dict(
                    id=x["id"],
                    bed=w["beds"][x["bed"]]["name"],
                    label=x["label"],
                    suffix=x["suffix"],
                    diet=diet,
                    stop=stop(diet, day, meal),
                    isolation=x.get("isolation"),
                    **{k: v for k, v in done.get(x["id"], {}).items() if k != "actor"},
                )
            )
        rows.sort(key=lambda x: occupancy.label(x["bed"]))
        result.append(dict(ward=wid, name=w["name"], rows=rows))
    return dict(day=day, meal=meal, wards=result)


def serve(tx, w, actor, d, now):
    """Record a whole trolley at once. A later entry corrects an earlier one."""
    day, meal = slot(d, now)
    check(day <= str(now.date()), "This meal has not been served yet.")
    entries = d.get("entries")
    require(
        isinstance(entries, dict) and 0 < len(entries) <= 60, "Choose the patients."
    )
    book = tx.get(key(w["id"], day), {})
    done = book.setdefault(meal, {})
    for admission, x in entries.items():
        row = w["queue"].get(ref(admission))
        check(row and row.get("bed"), "A patient has left this ward. Refresh the list.")
        require(
            isinstance(x, dict) and x.get("status") in OUTCOMES, "Choose the outcome."
        )
        reason = stop(row.get("diet"), day, meal)
        check(
            x["status"] != "Served" or not reason,
            f"{row['label']}: {reason}. Check with the nurse before serving.",
        )
        done[admission] = dict(
            status=x["status"],
            note=string(x.get("note", ""), 200, True),
            by=actor["name"],
            actor=actor["id"],
            at=now.isoformat(),
        )
    tx.put(key(w["id"], day), book)
    return dict(meal=meal, recorded=len(entries))


def eaten(tx, r, now):
    """This patient's meals today."""
    book = tx.get(key(r["ward"], str(now.date())), {})
    return [
        dict(meal=m, **{k: v for k, v in book[m][r["id"]].items() if k != "actor"})
        for m in MEALS
        if r["id"] in book.get(m, {})
    ]
