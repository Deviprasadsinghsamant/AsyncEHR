"""Read a single published, aggregate-only projection using a revocable share link."""

import re
from datetime import date

from fastapi import HTTPException
from fastapi.responses import HTMLResponse

from backend.infrastructure.tenants import OWNERS, key


def render(root, token):
    if not re.fullmatch("[a-f0-9]{32}", token):
        raise HTTPException(404, "Study unavailable.")
    row = root.run(lambda get, put: get(key(OWNERS, "pilot-public-" + token)))
    if not row:
        raise HTTPException(404, "Study unavailable.")
    start, end = (
        date.fromisoformat(row[x]).strftime("%d %b %Y") for x in ("start", "end")
    )
    cards = "".join(
        f"""<section><h2>Facility {i}</h2>
    <strong>{int(s["active"])} of {int(s["scheduled"])}</strong> scheduled days active
    <p>{int(s["completed"])} completed outpatient visits</p></section>"""
        for i, s in enumerate(row["sites"], 1)
    )
    return HTMLResponse(
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Outpatient pilot | AsyncEHR</title><style>
    body{{margin:auto;padding:clamp(16px,5vw,52px);max-width:760px;background:#f3f8f7;color:#122e41;font:1rem/1.55 system-ui}}
    header,strong{{color:#086557;font-weight:700}} h1{{font-size:clamp(1.7rem,6vw,3rem);line-height:1.1}}
    article{{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));margin:26px 0}}
    section{{padding:20px;border:1px solid #d5e6e2;border-radius:14px;background:white}}
    h2{{font-size:1.1rem;margin:0 0 10px}} strong{{display:block;font-size:1.75rem}}footer{{border-top:1px solid #cfdfdc;margin-top:24px;padding-top:14px}}
    </style></head><body><header>AsyncEHR · Partner programme</header><main>
    <h1>Outpatient pilot review</h1><p>{start} – {end} · India Standard Time</p>
    <article>{cards}</article><h2>Paid continuation</h2>
    <p>{int(row["paid"])} of {int(row["partners"])} partners recorded a paid continuation agreement or renewal.</p>
    <footer>A scheduled day counts as active with at least one completed outpatient visit. Totals include visits on unscheduled days.
    Schedules and continuation decisions were reported by the pilot team. These results describe only the participating facilities.</footer>
    </main></body></html>""",
        headers={"X-Robots-Tag": "noindex, nofollow, noarchive"},
    )
