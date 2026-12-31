import { useState } from "react";
import { Button, Field, Form } from "../../shared/UI";
import { api, clock, dateText, money } from "../../shared/api";
import { Compare } from "./Compare";
import { Lab } from "./Lab";
import "./pilot.css";

const day = (d, n) =>
  new Date(Date.parse(d) + 86400000 * n).toISOString().slice(0, 10);
const amount = ["price", "cloud", "ai", "other", "support", "projectCost"];
const groups = [
  [
    "Facility offer",
    ["price", "Proposed fee"],
    ["staff", "Staff seats used"],
    ["staffIncluded", "Seats included"],
    ["aiUsed", "AI notes used"],
    ["aiIncluded", "AI notes included"],
    ["messagesUsed", "Messages used"],
    ["messagesIncluded", "Messages included"],
  ],
  [
    "Operating cost",
    ["cloud", "Allocated cloud"],
    ["ai", "AI usage"],
    ["other", "Integrations & other"],
    ["support", "Support cost"],
    ["supportMinutes", "Support minutes"],
    ["tickets", "Support requests"],
  ],
  [
    "Shared project",
    ["reads", "Facility reads"],
    ["writes", "Facility writes"],
    ["projectReads", "Project reads"],
    ["projectWrites", "Project writes"],
    ["projectCost", "Project cloud cost"],
  ],
  [
    "Safety review",
    ["nearMisses", "Near misses reported"],
    ["openIncidents", "Unresolved incidents"],
  ],
];
export function Metrics({ items }) {
  return (
    <div className="pilotMetrics">
      {items.map(([name, value]) => (
        <div key={name}>
          <small>{name}</small>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
  );
}
export function Terms({ row }) {
  const r = row.input,
    n = row.stats.completed;
  return (
    <div className="stack">
      <div className="pilotRow">
        <h3>
          {r.basis} costs · {r.outcome}
        </h3>
        <small>Review {r.reference}</small>
      </div>
      <Metrics
        items={[
          ["Price", money(r.price)],
          ["Total costs", money(row.cost)],
          ["Cost / visit", row.perVisit == null ? "—" : money(row.perVisit)],
          ["Margin", money(row.margin)],
        ]}
      />
      <small>
        Staff {r.staff}/{r.staffIncluded} · AI notes {r.aiUsed}/{r.aiIncluded} ·
        Messages {r.messagesUsed}/{r.messagesIncluded}
      </small>
      {Object.values(row.overages).some(Boolean) && (
        <p className="notice">
          Above allowance by {row.overages.staff} seats, {row.overages.aiUsed}{" "}
          notes and {row.overages.messagesUsed} messages. Review terms with the
          partner.
        </p>
      )}
      <small>
        Reads / visit {n ? (r.reads / n).toFixed(1) : "—"} · Writes / visit{" "}
        {n ? (r.writes / n).toFixed(1) : "—"} · {r.nearMisses} near misses ·{" "}
        {r.openIncidents} open incidents · {r.tickets} support requests in{" "}
        {r.supportMinutes} min
      </small>
    </div>
  );
}
function Offer({ request, params, report }) {
  const [saved, set] = useState(null);
  async function submit(d) {
    const values = { ...d };
    for (const [, ...fields] of groups)
      for (const [name] of fields)
        values[name] = amount.includes(name)
          ? Math.round(+d[name] * 100)
          : +d[name];
    set(await request("save", { ...params, ...values, stamp: report.stamp }));
  }
  return (
    <section className="card stack">
      <h2>Partner review</h2>
      {saved ? (
        <>
          <p role="status" className="notice">
            Saved for comparison · {clock(saved.asOf)} IST
          </p>
          <Terms row={saved} />
          <Button onClick={() => set(null)}>Start a revised offer</Button>
        </>
      ) : (
        <Form submit={submit} label="Save pilot review">
          <small>
            Use amounts and allowances for the selected period. Enter zero where
            unused. Use billing exports and support logs for measured figures.
            These terms do not change access or issue a bill.
          </small>
          {groups.map(([title, ...fields]) => (
            <div key={title} className="stack">
              <h3>{title}</h3>
              <div className="pilotGrid">
                {fields.map(([name, label]) => (
                  <Field
                    key={name}
                    label={label + (amount.includes(name) ? " (₹)" : "")}
                    name={name}
                    type="number"
                    inputMode={amount.includes(name) ? "decimal" : "numeric"}
                    min={
                      name === "price" ? 0.01 : name === "staffIncluded" ? 1 : 0
                    }
                    max={amount.includes(name) ? 1e9 : 1e11}
                    step={amount.includes(name) ? "0.01" : "1"}
                  />
                ))}
              </div>
            </div>
          ))}
          <div className="pilotGrid">
            <Field
              name="basis"
              label="Cost basis"
              options={["Estimated", "Measured"]}
            />
            <Field
              name="outcome"
              label="Paid continuation"
              options={[
                "Undecided",
                "Declined",
                "Interested",
                "Agreed",
                "Renewed",
              ]}
            />
            <Field
              label="Evidence reference"
              name="reference"
              placeholder="REVIEW-01"
              minLength={2}
              maxLength={48}
              pattern="[a-zA-Z0-9][a-zA-Z0-9._\-]+"
            />
          </div>
          <small>
            Use an internal reference for partner feedback and cost evidence.
            Exclude patient details.
          </small>
        </Form>
      )}
    </section>
  );
}

function Activity({ report }) {
  const s = report.stats,
    f = s.finance,
    m = s.delivery;
  return (
    <section className="card stack">
      <div className="pilotRow">
        <h2>Facility activity</h2>
        <small className="pilotBadge">
          Last updated {dateText(report.asOf)} · {clock(report.asOf)} IST
        </small>
      </div>
      <Metrics
        items={[
          ["Active days", s.active + " / " + s.scheduled],
          ["Visits completed", s.completed],
          ["Left early", s.left],
          ["First completion", s.first ? dateText(s.first) : "—"],
        ]}
      />
      <small>
        Active days have a completed outpatient visit on a scheduled day. Visit
        totals include unscheduled days.
      </small>
      <div className="pilotStrip">
        {s.series.map((r) => (
          <div
            key={r.day}
            title={r.day}
            data-state={!r.scheduled ? "off" : r.completed ? "used" : "empty"}
          >
            <small>{r.day.slice(5)}</small>
            <b>{r.completed}</b>
          </div>
        ))}
      </div>
      <small>
        Visits by date · Green for active, amber for inactive and grey for
        unscheduled days.
      </small>
      <div className="pilotGrid">
        <div>
          <h3>Wait time</h3>
          <p>
            {s.wait.n
              ? s.wait.median + " min median · " + s.wait.p90 + " min P90"
              : "No timed visits"}
          </p>
          <small>
            {s.wait.n} of {s.completed} visits timed
          </small>
        </div>
        <div>
          <h3>Source reviews</h3>
          <p>
            {f.flagged || 0} flags · {f.unreviewed || 0} pages open
          </p>
          <small>Tracked services only</small>
        </div>
      </div>
      <details>
        <summary>Weekly participation</summary>
        <small>
          Unique staff recorded on closed visits by role, grouped by week
          starting Monday. Includes only days in this report.
        </small>
        {s.weekly.map((w) => (
          <div className="pilotRow" key={w.start}>
            <strong>{dateText(w.start)}</strong>
            <span>
              {Object.entries(w.roles)
                .map(([k, v]) => v + " " + k)
                .join(" · ") || "No recorded roles"}
            </span>
          </div>
        ))}
      </details>
      <h3>Clinic-wide signals</h3>
      <Metrics
        items={[
          ["Open tills", f.openShifts || 0],
          ["Open variances", f.variances || 0],
          ["Push accepted", m.sent ?? "—"],
          ["Failed deliveries", m.failed ?? "—"],
        ]}
      />
      <small>
        {Object.keys(m).length
          ? (m.retry || 0) +
            " retry responses · " +
            (m.invalid || 0) +
            " expired endpoints. Accepted messages may not have reached a device."
          : "No push activity recorded for this period."}{" "}
        Delivery and variance counts start with Phase 13.
      </small>
    </section>
  );
}

function Report({ today, request }) {
  const [end, setEnd] = useState(today),
    [start, setStart] = useState(day(today, -6)),
    [off, exclude] = useState([]),
    [cache, store] = useState({}),
    [busy, lock] = useState(false),
    [error, fail] = useState("");
  const length = (Date.parse(end) - Date.parse(start)) / 86400000 + 1;
  const dates =
    length > 0 && length <= 31
      ? Array.from({ length }, (_, i) => day(start, i))
      : [];
  const scheduled = dates.filter((d) => !off.includes(d)),
    params = { start, end, scheduled },
    key = JSON.stringify(params);
  const report = cache[key];
  async function fetchReview() {
    lock(true);
    fail("");
    try {
      const r = await request("fetch", params);
      store((old) => ({
        ...Object.fromEntries(Object.entries(old).slice(-4)),
        [key]: r,
      }));
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  return (
    <>
      <section className="card stack">
        <div className="pilotRow">
          <h2>Review period</h2>
          <small>Up to 31 days · IST</small>
        </div>
        <div className="pilotGrid">
          <Field
            label="From"
            type="date"
            value={start}
            max={today}
            onChange={(e) => {
              setStart(e.target.value);
              exclude([]);
            }}
          />
          <Field
            label="Through"
            type="date"
            max={today}
            value={end}
            onChange={(e) => {
              setEnd(e.target.value);
              exclude([]);
            }}
          />
        </div>
        {!dates.length ? (
          <p role="alert">Choose a valid period of 1 to 31 days.</p>
        ) : (
          <>
            <div className="pilotRow">
              <strong>{scheduled.length} scheduled days</strong>
              <Button
                onClick={() =>
                  exclude(
                    off.length
                      ? []
                      : dates.filter((d) =>
                          [0, 6].includes(new Date(d).getUTCDay()),
                        ),
                  )
                }
              >
                {off.length ? "Select all" : "Weekdays only"}
              </Button>
            </div>
            <small>
              Confirm the clinic calendar by switching off closed days.
            </small>
            <div className="pilotDays">
              {dates.map((d) => (
                <button
                  type="button"
                  key={d}
                  aria-label={d}
                  aria-pressed={!off.includes(d)}
                  onClick={() =>
                    exclude(
                      off.includes(d)
                        ? off.filter((x) => x !== d)
                        : [...off, d],
                    )
                  }
                >
                  <small>
                    {new Date(d).toLocaleDateString("en-IN", {
                      weekday: "short",
                      timeZone: "UTC",
                    })}
                  </small>
                  <b>{d.slice(8)}</b>
                </button>
              ))}
            </div>
          </>
        )}
        <Button
          primary
          disabled={busy || !scheduled.length}
          onClick={fetchReview}
        >
          {busy ? "Fetching…" : "Fetch activity"}
        </Button>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </section>
      {report && (
        <>
          <Activity report={report} />
          <Offer key={key} {...{ request, params, report }} />
        </>
      )}
    </>
  );
}

export function Pilot({ data }) {
  const [tab, select] = useState("Activity"),
    [clinic, choose] = useState(data.selected),
    [sites, setSites] = useState(
      data.facilities.length
        ? data.facilities
        : [{ id: "clinic", name: "Clinic" }],
    ),
    [site, setSite] = useState(sites[0].id),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  const request = (action, fields = {}) =>
    api("admin", {
      action: "pilot-" + action,
      clinic,
      facility: site,
      ...fields,
    });
  async function change(code) {
    lock(true);
    fail("");
    try {
      const res = await request("sites", { clinic: code });
      choose(code);
      setSites(res.sites);
      setSite(res.sites[0].id);
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  return (
    <div className="pilot stack">
      <header>
        <small>Organisation · Partner programme</small>
        <h1>Pilot review</h1>
      </header>
      <nav className="pilotTabs" aria-label="Pilot views">
        {["Activity", "Compare", "Lab rehearsal"].map((t) => (
          <Button
            key={t}
            primary={t === tab}
            aria-pressed={t === tab}
            onClick={() => select(t)}
          >
            {t}
          </Button>
        ))}
      </nav>
      {tab !== "Compare" && (
        <div className="pilotGrid">
          <Field
            label="Partner clinic"
            disabled={busy}
            value={clinic}
            options={data.clinics.map((x) => ({ value: x.id, label: x.name }))}
            onChange={(e) => change(e.target.value)}
          />
          <Field
            label="Facility"
            disabled={busy}
            value={site}
            options={sites.map((x) => ({ value: x.id, label: x.name }))}
            onChange={(e) => setSite(e.target.value)}
          />
        </div>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div key={clinic + site} className="stack" hidden={tab !== "Activity"}>
        <Report request={request} today={data.today} />
      </div>
      {tab === "Compare" && (
        <Compare
          request={request}
          clinics={data.clinics}
          origin={data.origin || location.origin}
        />
      )}
      {tab === "Lab rehearsal" && <Lab key={clinic + site} request={request} />}
    </div>
  );
}
