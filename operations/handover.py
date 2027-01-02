"""Turn one clinic's encrypted backup into files its team can read and keep.

Works offline from an .acbak file. It never contacts the database, and it leaves out
passwords, sessions and devices. The output is not encrypted.
"""

import argparse
import csv
import hashlib
import html
import json
import re
from collections import Counter
from contextlib import closing
from datetime import date, timedelta
from getpass import getpass
from pathlib import Path

from cryptography.fernet import InvalidToken

from backend.clinical.forms import PRIVATE
from backend.clinical.records import Batch
from backend.documents.reports import pages
from backend.infrastructure.tenants import CODE
from operations.recovery import LIVE, Rows, drill, opened

# Clinical, financial and setup records. Anything else is counted and left out.
KEEP = (
    "patient-",
    "document-",
    "report-",
    "encounter-",
    "intake-",
    "order-",
    "referral-",
    "task-",
    "requests-",
    "day-",
    "money-",
    "account-",
    "posting-",
    "source-",
    "charge-day-",
    "charge-review-",
    "shift-",
    "tariff-",
    "admission-",
    "stay-",
    "ward-",
    "bed-event-",
    "adt-event-",
    "stock-",
    "hospital-",
    "registration-source-",
    "registration-config-",
    "facility-directory-v1",
    "form-version-",
    "quality-",
    "safety-",
    "implant-",
    "package-",
    "transfer-",
    "shop-",
    "house-",
    "rota-",
    "catalogue",
    "audit-",
)
SECRET = {
    "password",
    "invite",
    "totp",
    "last_totp",
    "seed",
    "session",
    "sessions",
    "mfa_sessions",
    "failures",
    "grants",
}
# Internal links that mean nothing on paper.
HIDDEN = {
    "accountSite",
    "actor",
    "alias",
    "digest",
    "entry",
    "find",
    "fromTemplate",
    "id",
    "image",
    "insertedTests",
    "intakeRevision",
    "mime",
    "owner",
    "page",
    "patientFields",
    "pieces",
    "previousDraft",
    "procedure",
    "profileBase",
    "profileResolution",
    "receiver",
    "revision",
    "signedForm",
    "source",
    "task",
    "templateRevision",
}
MONEY = {
    "allocated",
    "amount",
    "balance",
    "deposit",
    "depositBalance",
    "discount",
    "due",
    "gross",
    "invoiced",
    "mrp",
    "net",
    "price",
    "refunded",
    "returnedToDeposit",
    "rounding",
    "tariff",
    "tax",
    "taxable",
    "total",
    "unbilled",
}
REFERENCE = re.compile(r"[0-9a-f]{32}")
STYLE = """body{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;
padding:0 1rem;color:#17332f}article{border-top:1px solid #b9cbc7;padding:1rem 0}
dl{margin:0 0 0 1rem}dt{font-weight:600}dd{margin:0 0 .5rem}img{max-width:100%}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #b9cbc7;
padding:.4rem;text-align:left}@media print{article{break-inside:avoid}}"""
README = """AsyncEHR clinic records

Open index.html to find a patient. Each patient page holds the profile and every
signed document, including report pages. It opens in any browser without internet.
pharmacy-bills, pharmacy-stock, pharmacy-purchases and schedule-h1-register list what
the clinic's own pharmacy sold, holds and bought. cleaning-rounds, cleaning-requests,
linen-register and medical-waste hold the housekeeping records. duty-roster,
staff-leave and attendance hold the published rosters, leave and times of your staff.
registers.html holds police cases, incidents, feedback, disease reports, implants,
referrals and transfers.

The CSV files open in a spreadsheet. Amounts are in rupees. Times are India time.
records.jsonl holds the same clinical and financial records for another system to
import, one record per line. contents.json lists every file with its SHA-256
fingerprint and the totals checked before this folder was written.

These files are not encrypted. Keep them on an encrypted drive, share them only with
people authorised by the clinic, and delete spare copies.

Passwords, sign-in sessions, portal logins and device registrations are left out. So
are the private notes patients keep in their portal, which they can download there.
Notes restricted to their author are listed without their content. Private answers in
a visit that was never signed are left out too.
"""


def words(key):
    return re.sub(r"([A-Z])", r" \1", str(key)).strip().capitalize()


def rupees(value):
    return f"{value / 100:.2f}" if type(value) in (int, float) else ""


def details(value, labels=None):
    """Show any signed content without knowing its form."""
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            if key in HIDDEN or item in (None, "", [], {}):
                continue
            if isinstance(item, str) and REFERENCE.fullmatch(item):
                continue
            label = "Medicines" if key == "rx" else (labels or {}).get(key, words(key))
            if key in MONEY and type(item) in (int, float):
                body = "₹" + rupees(item)
            else:
                body = details(item, labels if key == "specialtyFields" else None)
            parts.append(f"<dt>{html.escape(label)}</dt><dd>{body}</dd>")
        return "<dl>" + "".join(parts) + "</dl>"
    if isinstance(value, list):
        return "".join(f"<div>{details(item)}</div>" for item in value)
    if value is True:
        return "Yes"
    return html.escape(str(value)).replace("\n", "<br>")


def page(title, body):
    return (
        '<!doctype html><html lang="en"><head><meta charset="UTF-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>{STYLE}</style></head>"
        f"<body>{body}</body></html>"
    )


def paper(rows, doc, status, withheld):
    head = (
        f"<h2>{html.escape(doc['kind'])}</h2><p>{html.escape(str(doc['author']))} · "
        f"{html.escape(doc['at'][:16].replace('T', ' '))} · {html.escape(status)}</p>"
    )
    if withheld:
        return (
            f"<article>{head}<p>Restricted to its author. Not included.</p></article>"
        )
    content = doc["content"]
    order = (content.get("signedForm") or {}).get("order")
    if order and content.get("specialtyFields"):
        fields = content["specialtyFields"]
        content = {**content, "specialtyFields": {k: fields.get(k) for k in order}}
    body = details(content, (content.get("signedForm") or {}).get("fields"))
    images = []
    if content.get("image"):
        images.append((content.get("mime", "image/jpeg"), content["image"]))
    if doc["kind"] == "Report":
        images += [("image/jpeg", raw) for raw in pages(Batch(rows.get), doc)]
    for mime, raw in images:
        body += (
            f'<img alt="{html.escape(doc["kind"])} page" '
            f'src="data:{html.escape(mime)};base64,{html.escape(raw)}">'
        )
    return f"<article>{head}{body}</article>"


def clean(value, hide=()):
    """Drop credentials, and private answers still sitting in an unsigned visit."""
    if isinstance(value, dict):
        kept = {}
        for k, v in value.items():
            if k in SECRET:
                continue
            if k == "specialtyFields" and isinstance(v, dict):
                v = {a: b for a, b in v.items() if a not in hide}
            kept[k] = clean(v, hide)
        return kept
    return [clean(v, hide) for v in value] if isinstance(value, list) else value


def cell(value):
    # Spreadsheets run cells that start like a formula.
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


class Folder:
    def __init__(self, root):
        root.mkdir(mode=0o700, exist_ok=False)
        (root / "patients").mkdir(mode=0o700)
        self.root = root
        self.counts = {}

    def text(self, name, body):
        (self.root / name).write_text(body, encoding="utf8")

    def table(self, name, columns, lines):
        count = 0
        # The marker makes spreadsheets read Indian names correctly.
        path = self.root / (name + ".csv")
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            sheet = csv.writer(handle)
            sheet.writerow(columns)
            for line in lines:
                sheet.writerow([cell(value) for value in line])
                count += 1
        self.counts[name] = count


def keys(rows, prefix, pattern=".*"):
    return [
        k
        for k in rows
        if k.startswith(prefix) and re.fullmatch(pattern, k[len(prefix) :])
    ]


def pharmacy(rows, folder):
    """The clinic's own pharmacy. Empty files when it has none."""

    def bills():
        for key in keys(rows, "shop-sale-", "[0-9a-f]{32}"):
            c = rows[key]
            for note in (c, *c["credits"]):
                for x in note["lines"]:
                    yield (
                        note["number"],
                        note["at"],
                        "Bill" if note is c else "Return",
                        c["name"],
                        c["address"],
                        (c["prescriber"] or {}).get("name", ""),
                        *(x[k] for k in ("name", "maker", "lot", "expiry", "units")),
                        x["unit"],
                        rupees(x["net"]),
                        rupees(note["amount"]),
                        note["method"],
                        note["reference"],
                        c["patient"],
                    )

    folder.table(
        "pharmacy-bills",
        "Number,Date,Type,Patient,Address,Doctor,Medicine,Maker,Batch,Expiry,Quantity,"
        "Unit,Amount,Bill total,Method,Reference,Patient ID".split(","),
        bills(),
    )
    folder.table(
        "pharmacy-stock",
        "Medicine,Maker,Batch,Expiry,For sale,Set aside,Unit,Cost of stock".split(","),
        (
            (
                *(x[k] for k in ("name", "maker")),
                *(b[k] for k in ("lot", "expiry", "units", "aside")),
                x["unit"],
                rupees(b["value"]),
            )
            for key in keys(rows, "shop-shelf-")
            for x in sorted(rows[key].values(), key=lambda x: x["id"])
            for b in sorted(x["batches"].values(), key=lambda b: b["expiry"])
        ),
    )
    folder.table(
        "pharmacy-purchases",
        "Supplier,Licence,Address,Bill,Date,Medicine,Maker,Batch,Expiry,Packs,"
        "Free packs,Units in a pack,Cost with GST,Bill total".split(","),
        (
            (
                *(r[k] for k in ("supplierName", "licence", "address", "number")),
                r["date"],
                *(x[k] for k in ("name", "maker", "lot", "expiry", "packs", "free")),
                x["size"],
                rupees(x["net"] + x["tax"]),
                rupees(r["total"]),
            )
            for key in keys(rows, "shop-receipt-", "[0-9a-f]{32}")
            for r in [rows[key]]
            for x in r["lines"]
        ),
    )
    fields = (
        "at number name address doctor doctorAddress medicine maker lot expiry units "
        "unit"
    ).split()
    sold = [
        x
        for key in keys(rows, "shop-h1-", r".*-20\d\d-\d\d-\d+")
        for x in rows[key].values()
    ]
    folder.table(
        "schedule-h1-register",
        "Date,Bill,Patient,Address,Doctor,Doctor's address,Medicine,Maker,Batch,Expiry,"
        "Quantity,Unit".split(","),
        (
            [x[k] for k in fields]
            for x in sorted(sold, key=lambda x: (x["at"], x["medicine"]))
        ),
    )


def duties(rows, folder):
    """Published rosters, leave and attendance. Drafts are left out."""
    site, day = "[0-9a-f]{32}", r"\d{4}-\d\d-\d\d"
    books = [rows[k] for k in keys(rows, "rota-", site)]
    people = {k: x for book in books for k, x in book["people"].items()}
    names = {k: x["name"] for k, x in people.items()}
    names |= {x["id"]: x["name"] for x in rows.get("org-staff", {}).values()}
    teams = {k: x["name"] for book in books for k, x in book["teams"].items()}
    kinds = {k: x["name"] for book in books for k, x in book["kinds"].items()}

    def roster():
        for key in sorted(
            keys(rows, "rota-week-", f"{site}-{day}"), key=lambda k: k[-10:]
        ):
            first = date.fromisoformat(key[-10:])
            # The team names of this facility only.
            book = rows.get("rota-" + key[10:42], {})
            for team, x in sorted(rows[key]["live"].items()):
                name = book.get("teams", {}).get(team, {}).get("name", "")
                for pid, cells in x["cells"].items():
                    who = x["people"][pid]
                    for i, cell in enumerate(cells):
                        when = str(first + timedelta(days=i))
                        if cell == "off":
                            yield when, name, who["name"], who["post"], "Day off"
                        for k in cell.split("+") if cell not in ("", "off") else ():
                            s = x["shifts"][k]
                            yield (
                                *(when, name, who["name"], who["post"], s["name"]),
                                *(s["starts"], s["ends"], "Yes" if s["call"] else ""),
                            )

    folder.table(
        "duty-roster",
        "Day,Team,Name,Work,Shift,Starts,Ends,On call".split(","),
        ((*row, "", "", "")[:8] for row in roster()),
    )
    leaves = sorted(
        (
            (x["from"], names.get(key[43:75], ""), x)
            for key in keys(rows, "rota-own-", rf"{site}-{site}-\d{{4}}")
            for x in rows[key]["rows"].values()
        ),
        key=lambda x: x[:2],
    )
    folder.table(
        "staff-leave",
        "Name,Leave,From,Until,Half,Days,Status,Reason,Asked,Answered,Answered by,"
        "Answer".split(","),
        (
            (
                *(name, kinds.get(x["leave"], ""), x["from"], x["through"], x["half"]),
                *(x["days"], x["state"], x["note"], x["at"]),
                *((x.get("decided") or {}).get(k, "") for k in ("at", "by", "note")),
            )
            for _, name, x in leaves
        ),
    )

    def clock(n):
        if n is None:
            return ""
        late = " next day" if n >= 1440 else ""
        return f"{n // 60 % 24:02}:{n % 60:02}{late}"

    def times():
        for key in sorted(
            keys(rows, "rota-day-", f"{site}-{day}"), key=lambda k: k[-10:]
        ):
            for pid, x in sorted(
                rows[key].items(), key=lambda x: names.get(x[0], "").casefold()
            ):
                person = people.get(pid, {})
                row = (
                    key[-10:],
                    names.get(pid, ""),
                    person.get("code", ""),
                    teams.get(person.get("team"), ""),
                )
                log = "; ".join(
                    f"{y['was']} until {y['at']}, {y['by']}: {y['note']}"
                    for y in x["log"]
                )
                for turn in x["times"] or [dict(a=None, b=None)]:
                    yield (
                        *(*row, clock(turn["a"]), clock(turn["b"])),
                        *("Yes" if x.get("absent") else "", x["by"], log),
                    )

    folder.table(
        "attendance",
        "Day,Name,Staff number,Team,Came,Left,Absent,Recorded by,Corrections".split(
            ","
        ),
        times(),
    )


def housekeeping(rows, folder):
    """Cleaning, linen and medical waste. Empty files when nothing was recorded."""
    areas = {
        k: x["name"]
        for key in keys(rows, "house-", "[0-9a-f]{32}")
        for k, x in rows[key]["areas"].items()
    }

    def rounds():
        for key in sorted(
            keys(rows, "house-day-", r"[0-9a-f]{32}-\d{4}-\d\d-\d\d"),
            key=lambda k: k[-10:],
        ):
            for area, done in sorted(
                rows[key].get("rounds", {}).items(), key=lambda x: areas.get(x[0], "")
            ):
                for slot, x in sorted(done.items()):
                    seen = x.get("check") or {}
                    yield (
                        key[-10:],
                        slot,
                        areas.get(area, ""),
                        x["at"],
                        x["worker"],
                        x["by"],
                        "Yes" if x["late"] else "",
                        "; ".join(x["missed"]),
                        x["note"],
                        seen.get("by", ""),
                        {True: "Clean", False: "Sent back"}.get(seen.get("ok"), ""),
                        seen.get("note", ""),
                    )
            for x in rows[key].get("removed", []):
                e = x["entry"]
                yield (
                    *(key[-10:], x["slot"], areas.get(x["area"], ""), e["at"]),
                    *(e["worker"], e["by"], "", "; ".join(e["missed"]), e["note"]),
                    *(x["by"], "Taken back", x["reason"]),
                )
            for x in sorted(
                rows[key].get("tasks", {}).values(), key=lambda x: (x["at"], x["name"])
            ):
                yield (
                    *(key[-10:], "", x["name"], x["at"], x["worker"], x["by"]),
                    *("", "", x["note"], "", "", ""),
                )

    folder.table(
        "cleaning-rounds",
        "Day,Round,Place or job,Recorded,Cleaned by,Recorded by,Late,Steps left out,"
        "Note,Checked by,Check,Check note".split(","),
        rounds(),
    )
    fields = "number kind place urgent note at by status worker doneAt result".split()
    folder.table(
        "cleaning-requests",
        "Number,Needed,Place,Urgent,Note,Asked,Asked by,Status,Cleaned by,Closed,"
        "Result".split(","),
        (
            ["Yes" if x.get(k) is True else x.get(k) or "" for k in fields]
            for x in sorted(
                (
                    x
                    for key in keys(rows, "house-jobs-", r"[0-9a-f]{32}-\d+")
                    for x in rows[key].values()
                ),
                key=lambda x: (x["at"], x["id"]),
            )
        ),
    )
    folder.table(
        "linen-register",
        "Recorded,By,Event,Place,Movement,Linen,Pieces,Note".split(","),
        (
            (
                *(x[k] for k in ("at", "by", "what", "where")),
                part["title"],
                piece["name"],
                piece["count"],
                x["note"],
            )
            for x in sorted(
                (
                    x
                    for key in keys(rows, "house-linen-log-", r"[0-9a-f]{32}-\d+")
                    for x in rows[key].values()
                ),
                key=lambda x: (x["at"], x["id"]),
            )
            for part in x["parts"]
            for piece in part["pieces"]
        ),
    )

    def bags():
        for key in sorted(
            keys(rows, "house-waste-", r"[0-9a-f]{32}-\d{4}-\d\d"),
            key=lambda k: k[-7:],
        ):
            book = rows[key]
            for x in sorted(book["bags"].values(), key=lambda x: (x["at"], x["id"])):
                gone = book["trips"].get(x.get("sent"), {})
                yield (
                    *(x[k] for k in ("at", "colour", "bags")),
                    f"{x['grams'] / 1000:.3f}",
                    *(x[k] for k in ("place", "codes", "by")),
                    *(gone.get(k, "") for k in ("at", "operator", "vehicle")),
                    gone.get("receipt", ""),
                    "Yes" if x.get("void") else "",
                    "; ".join(
                        f"{c['at'][:10]} {c['by']}: was {c['bags']} bags, "
                        f"{c['grams'] / 1000:.3f} kg. {c['reason']}"
                        for c in x.get("changes", [])
                    ),
                )

    folder.table(
        "medical-waste",
        "Recorded,Colour,Bags,Weight in kg,Place,Bar codes,By,Handed over,Collector,"
        "Vehicle,Receipt,Struck out,Corrections".split(","),
        bags(),
    )


def export(rows, folder, clinic, restricted=False):
    people = keys(rows, "patient-", "[0-9a-f]{32}")
    held = set()
    listing = []
    status = {}

    def patients():
        for key in people:
            p = rows[key]
            sheets = []
            for meta in p["timeline"]:
                doc = rows["document-" + meta["id"]]
                status[meta["id"]] = meta.get("status", "")
                withheld = bool(meta.get("authorOnly")) and not restricted
                if withheld:
                    held.add(meta["id"])
                sheets.append(paper(rows, doc, meta.get("status", ""), withheld))
            title = html.escape(p["name"])
            folder.text(
                f"patients/{p['id']}.html",
                page(
                    p["name"],
                    f'<p><a href="../index.html">All patients</a></p><h1>{title}</h1>'
                    f"<p>{html.escape(p.get('dob') or 'Birth date not recorded')} · "
                    f"{html.escape(p['phone'])}</p>{details(clean(p['profile']))}"
                    + "".join(sheets),
                ),
            )
            listing.append((p["name"], p["phone"], p.get("dob", ""), p["id"]))
            yield (
                p["id"],
                p["name"],
                p["phone"],
                p.get("dob", ""),
                p.get("created", ""),
                len(sheets),
            )

    folder.table(
        "patients",
        ["Patient ID", "Name", "Phone", "Birth date", "Registered", "Documents"],
        patients(),
    )
    folder.text(
        "index.html",
        page(
            clinic,
            f"<h1>{html.escape(clinic)}</h1><p>{len(listing)} patients · "
            '<a href="registers.html">Police cases, incidents, feedback and transfers'
            "</a></p><table><tr>"
            "<th>Name</th><th>Phone</th><th>Birth date</th></tr>"
            + "".join(
                f'<tr><td><a href="patients/{uid}.html">{html.escape(name)}</a></td>'
                f"<td>{html.escape(phone)}</td><td>{html.escape(dob or '')}</td></tr>"
                for name, phone, dob, uid in sorted(listing)
            )
            + "</table>",
        ),
    )

    def visits():
        def line(day, kind, v):
            return (
                day,
                kind,
                *(v.get(k, "") for k in ("token", "name", "phone")),
                v.get("serviceName") or v.get("visit", ""),
                *(v.get(k, "") for k in ("dentist", "facilityName")),
                *(v.get(k, "") for k in ("status", "time", "arrived")),
                *(v.get(k, "") for k in ("started", "ended", "patient")),
            )

        closed = set()
        for key in sorted(keys(rows, "day-")):
            for v in rows[key].get("appointments", []):
                yield line(key[4:], "Appointment", v)
            for v in rows[key].get("closed", []):
                closed.add(v["id"])
                yield line(key[4:], "Visit", v)
        for key in keys(rows, "encounter-", "[0-9a-f]{32}"):
            if key[10:] not in closed:
                yield line(rows[key].get("day", ""), "Open visit", rows[key])

    folder.table(
        "visits",
        "Day,Type,Token,Name,Phone,Service,Clinician,Facility,Status,Time,Arrived,"
        "Started,Ended,Patient ID".split(","),
        visits(),
    )
    documents = keys(rows, "document-")

    def papers():
        for key in documents:
            doc = rows[key]
            yield (
                *(doc[k] for k in ("id", "kind", "at", "author")),
                *(doc["subject"][k] for k in ("id", "name")),
                status.get(doc["id"], ""),
                "Yes" if doc["id"] in held else "",
            )

    folder.table(
        "documents",
        "Document ID,Type,Signed,Author,Patient ID,Name,Status,Withheld".split(","),
        papers(),
    )

    def cash():
        for key in documents:
            doc = rows[key]
            if doc["kind"] not in ("Invoice", "Receipt", "Credit", "Refund"):
                continue
            c = doc["content"]
            amount = c.get("amount", c.get("total"))
            if amount is None:
                amount = sum(line["total"] for line in c.get("lines", []))
            yield (
                doc["at"],
                doc["kind"],
                rupees(amount),
                c.get("method", ""),
                c.get("reference", ""),
                doc["id"],
                c.get("invoice", ""),
                doc["subject"]["id"],
                doc["subject"]["name"],
            )

    folder.table(
        "payments",
        "Date,Type,Amount,Method,Reference,Document ID,Invoice ID,Patient ID,Name".split(
            ","
        ),
        cash(),
    )
    folder.table(
        "daily-totals",
        ["Day", "Billed", "Received", "Credits", "Refunds"],
        (
            (
                key[6:],
                *(
                    rupees(rows[key].get(k, 0))
                    for k in ("billed", "captured", "credits", "refunded")
                ),
            )
            for key in sorted(keys(rows, "money-"))
        ),
    )
    orders = keys(rows, "order-", "[0-9a-f]{32}")
    folder.table(
        "orders",
        "Order ID,Ordered,Test,Category,Status,Review,Requested by,Patient ID".split(
            ","
        ),
        (
            [
                rows[key].get(k, "")
                for k in "id ordered name category status review requestedBy patient".split()
            ]
            for key in orders
        ),
    )
    pharmacy(rows, folder)
    housekeeping(rows, folder)
    duties(rows, folder)
    entries = [rows[k] for k in keys(rows, "safety-", "[0-9a-f]{32}")]
    moves = [rows[k] for k in keys(rows, "transfer-", "[0-9a-f]{32}")]
    carried = [rows[k] for k in keys(rows, "implant-", "[0-9a-f]{32}")]
    # The registers keep the first date as "at", transfers as "created".
    for group in (entries, moves, carried):
        group.sort(key=lambda c: c.get("created") or c.get("at", ""))
    folder.table(
        "safety-register",
        "Number,Register,About,Status,Recorded,Updated,Patient ID,Name".split(","),
        (
            [
                c.get(k, "")
                for k in "number kind category status at updated patient label".split()
            ]
            for c in entries
        ),
    )
    folder.table(
        "implants",
        "Number,Implant,Maker,Model,Lot,Serial,Put in on,Status,Patient ID,Name".split(
            ","
        ),
        (
            [
                c.get(k, "")
                for k in "number product maker model lot serial date status patient "
                "label".split()
            ]
            for c in carried
        ),
    )
    folder.table(
        "transfers",
        "Number,Direction,Type,Urgency,Status,Recorded,Updated,Hospital,Patient ID,"
        "Name".split(","),
        (
            [
                c.get(k, "")
                for k in "number direction kind urgency status created updated hospital "
                "patient label".split()
            ]
            for c in moves
        ),
    )
    folder.text(
        "registers.html",
        page(
            "Registers",
            '<p><a href="index.html">All patients</a></p>'
            + "".join(
                f"<h1>{title}</h1>"
                + "".join(
                    f"<article><h2>{html.escape(c['number'])}</h2>"
                    f"{details(clean(c))}</article>"
                    for c in group
                )
                for title, group in (
                    ("Police cases, incidents, feedback and disease reports", entries),
                    ("Implants", carried),
                    ("Referrals and transfers", moves),
                )
            ),
        ),
    )
    folder.table(
        "staff",
        ["Staff ID", "Name", "Role", "Phone", "Active"],
        (
            (p["id"], p["name"], p["role"], phone, "Yes" if p["enabled"] else "No")
            for phone, p in (rows.get("org-staff") or {}).items()
        ),
    )
    folder.table(
        "audit",
        ["Time", "Staff ID", "Action", "Patient ID", "Target"],
        (
            [
                rows[key].get(k, "")
                for k in ("at", "actor", "action", "patient", "target")
            ]
            for key in keys(rows, "audit-")
        ),
    )
    # A restricted note's text also sits in the case it was written from.
    cases = {
        rows[key]["id"]
        for key in keys(rows, "hospital-", "[0-9a-f]{32}")
        if rows[key].get("document") in held
        or (not restricted and rows[key].get("specialty") == "Mental health")
    }
    left = Counter()
    saved = 0
    with (folder.root / "records.jsonl").open("w", encoding="utf8") as handle:
        for key in rows:
            private = key.removeprefix("document-") in held or (
                key.startswith("hospital-") and any(case in key for case in cases)
            )
            if private or not key.startswith(KEEP):
                kind = re.match(r"[a-z]+", key)[0]
                left["restricted " + kind if private else kind] += 1
                continue
            hide = () if restricted else PRIVATE
            line = {"id": key, "record": clean(rows[key], hide)}
            handle.write(json.dumps(line, ensure_ascii=False) + "\n")
            saved += 1
    folder.counts.update({"records": saved, "restricted documents withheld": len(held)})
    return dict(sorted(left.items()))


def handover(source, scope, password, root, restricted=False):
    """Check the backup, write the folder, then compare it with the checked totals."""
    checked = drill(source, scope, password)
    if not checked["compared"]:
        raise ValueError("This backup has no control totals.")
    source.seek(0)
    _, lines, _ = opened(source, scope, password)
    with closing(Rows()) as rows:
        for key, value in lines:
            rows.add(key, value)
        live = rows.get("live") or {}
        clinic = (live.get("subscription") or {}).get("name") or "Clinic records"
        folder = Folder(root)
        left = export(rows, folder, clinic, restricted)
    controls = checked["controls"]
    if (folder.counts["patients"], folder.counts["documents"]) != (
        controls["charts"],
        controls["documents"],
    ) or folder.counts["orders"] != controls["orders"]:
        raise ValueError("The exported files do not match the backup.")
    folder.text("README.txt", README)
    files = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        files[path.relative_to(root).as_posix()] = digest
    # Written last. A folder without this file is incomplete.
    contents = dict(
        clinic=clinic,
        backup=checked["created"],
        counts=folder.counts,
        totals=controls,
        leftOut=left,
        files=files,
    )
    folder.text("contents.json", json.dumps(contents, indent=2, ensure_ascii=False))
    return folder.counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="The clinic's .acbak file")
    parser.add_argument("folder", type=Path, help="A new folder on an encrypted drive")
    parser.add_argument("--clinic", help="Exact org-… clinic ID")
    parser.add_argument("--live", action="store_true", help="The backup came from live")
    parser.add_argument(
        "--include-restricted",
        action="store_true",
        help="Include notes their author restricted. Get the clinic's written approval.",
    )
    args = parser.parse_args()
    if args.clinic and not CODE.fullmatch(args.clinic):
        raise ValueError("Invalid clinic identifier.")
    scope = LIVE if args.live else "local/demo"
    if args.clinic:
        scope = scope.split("/")[0] + "/" + args.clinic
    root = args.folder.resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Choose a folder outside the workspace.")
    password = getpass("Recovery passphrase: ")
    with args.backup.open("rb") as source:
        print(
            json.dumps(handover(source, scope, password, root, args.include_restricted))
        )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, InvalidToken, OSError):
        raise SystemExit(
            "The handover is incomplete. Check the backup, clinic, passphrase and folder, "
            "then delete the partial folder and start again."
        ) from None
