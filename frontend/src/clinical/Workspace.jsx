import { useEffect, useState, useRef } from "react";
import { act, portal, dateText, clock } from "../shared/api";
import { Dashboard } from "../analytics/Dashboard";
import { Progress, ProgressPreview } from "../treatment/Progress";
import { PlanQuote, SittingBooking } from "../treatment/PlanSummary";
import { Brand, Button, Empty, Form, Field, Tabs } from "../shared/UI";
import { Push, logout } from "../shared/Push";
import { Privacy } from "../portal/Privacy";
import { Booking } from "../scheduling/Booking";
import { Directory } from "./Directory";
import { Visit } from "./Visit";
import { Catalogue } from "./Catalogue";
import { Access, Personal, Reports } from "../portal/Patient";
import { Timeline } from "./Timeline";
import { Quote, Ledger } from "../billing/Billing";

export function Workspace() {
  const [home, setHome] = useState(),
    [p, chart] = useState(),
    [error, fail] = useState(""),
    [tab, choose] = useState(portal ? "My records" : "Patients"),
    [catalog, setCatalog] = useState(null);
  const [entry, link] = useState(null),
    [day, date] = useState("");
  const dirty = useRef(false);
  async function refreshHome(selected = day) {
    const h = await act("home", {
      day: selected || undefined,
      skipLedger: location.hash === "#kpis",
    });
    setHome(h);
    date(selected || h.today);
    return h;
  }
  async function refreshCatalog() {
    const c = await act("catalogue", {}, "", catalog?.version ?? -1);
    if (!c.unchanged) setCatalog(c);
  }
  async function open(id = "", view, selected) {
    const r = await act("view", {}, id);
    chart(r.chart);
    if (portal) setHome(r);
    if (view) choose(view);
    link(selected || null);
    return r.chart;
  }
  function safe(fn) {
    return (...args) => {
      fail("");
      return Promise.resolve()
        .then(() => fn(...args))
        .catch((e) => fail(e.message));
    };
  }
  async function start() {
    if (portal) return open();
    const h = await refreshHome();
    if (h.staff.role === "Dentist" && location.hash !== "#kpis")
      safe(refreshCatalog)();
    const [, kind, id] =
      location.hash.match(/^#(entry|record)-([a-f0-9]{32})$/) || [];
    if (location.hash === "#kpis") choose("KPIs");
    if (kind) history.replaceState(null, "", "/care");
    if (kind === "record") await open(id, "Timeline");
    if (kind === "entry") {
      const v = h.active.find((x) => x.id === id);
      if (v?.patient) await open(v.patient, "Consultation", v);
      else link(v);
    }
  }
  useEffect(() => {
    safe(start)();
  }, []);
  function change(t) {
    if (t === tab) return;
    if (
      dirty.current &&
      !confirm("Leave the consultation and lose unsaved changes?")
    )
      return;
    dirty.current = false;
    if (!portal && !p)
      history.replaceState(null, "", t === "KPIs" ? "/care#kpis" : "/care");
    if (tab === "KPIs" && !catalog && home.staff.role === "Dentist")
      safe(refreshCatalog)();
    choose(t);
    fail("");
    if (t === "Patients") {
      chart(null);
      link(null);
      safe(refreshHome)();
    }
    if (t === "Ledger" || t === "Inbox") safe(refreshHome)();
  }
  if (!home)
    return (
      <Empty>
        {error || "Opening workspace…"}
        {error && <Button onClick={safe(start)}>Retry</Button>}
      </Empty>
    );
  const { staff, today, demo, active } = home;
  const doctor = staff.role === "Dentist",
    owner = staff.scope === "Patient";
  const view = "Timeline";
  const read = (action, data) => act(action, data, p?.id, p?.version);
  async function write(action, data) {
    const result = await read(action, data);
    if (action === "save") {
      chart((old) => ({
        ...old,
        version: result.version,
        draft: {
          ...data,
          ...(data.treatment
            ? { treatment: { ...data.treatment, course: result.course } }
            : {}),
          id: result.draft,
          at: result.saved,
        },
      }));
      return result;
    }
    if (["review-delivery", "resolve", "close-day"].includes(action))
      await refreshHome();
    else if (action === "catalogue-change") await refreshCatalog();
    else
      await open(
        result.patient,
        action === "register" || action === "link" ? "Consultation" : undefined,
        entry,
      );
    return result;
  }
  const ctx = {
    p,
    doctor,
    staff,
    demo,
    today,
    write,
    read,
    safe,
    open,
    change,
    entry,
    catalog,
    voice: home.voice,
    dirty,
    refreshCatalog,
  };
  const choices = portal
    ? [
        "My records",
        owner && "Progress",
        owner && "Reports",
        owner && "Privacy",
        staff.scope !== "Billing" && "Appointments",
        "Requests",
        ["Family", "Patient"].includes(staff.scope) && "Private notes",
      ]
    : p
      ? [
          "Timeline",
          doctor && "Consultation",
          doctor && "Progress",
          doctor && "Reports",
          "Appointments",
          doctor && "Estimate",
          doctor && "Access",
        ]
      : [
          "Patients",
          "KPIs",
          "Availability",
          doctor && "Inbox",
          doctor && "Catalogue",
          "Ledger",
        ];
  return (
    <main className="records stack">
      <header>
        <Brand />
        <div className="row">
          {!portal && <Button href="/">Clinic desk</Button>}
          <Push staff={staff} />
          <Button onClick={logout} icon="logout">
            Sign out
          </Button>
        </div>
      </header>
      {demo && (
        <small className="demo">Demo workspace · Fictional patients only</small>
      )}
      <section className="recordHead">
        <div>
          <small>
            {portal
              ? "My care · " + staff.scope
              : home.clinic + " · " + staff.name}
          </small>
          <h1>
            {p
              ? p.name
              : tab === "KPIs"
                ? "Clinic performance"
                : "Patient records"}
          </h1>
          {p && (
            <small>
              Born {dateText(p.dob)} · +91 {p.phone}
            </small>
          )}
        </div>
        <div className="row">
          {p && !portal && (
            <Button onClick={() => change("Patients")}>All patients</Button>
          )}
          {tab !== "KPIs" && (
            <Button
              icon="refresh"
              onClick={safe(async () => {
                if (dirty.current && !confirm("Discard unsaved changes?"))
                  return;
                dirty.current = false;
                if (p) {
                  await open(p.id, undefined, entry);
                  if (tab === "Consultation") choose("Timeline");
                } else await refreshHome();
              })}
            >
              Refresh
            </Button>
          )}
        </div>
      </section>
      <Tabs choices={choices} value={tab} change={change} />
      {error && (
        <div role="alert" className="error">
          {error}
        </div>
      )}
      {tab === "KPIs" && (
        <Dashboard
          key={home.reportSession}
          today={today}
          session={home.reportSession}
        />
      )}
      {tab === "Patients" && <Directory {...ctx} active={active} link={link} />}
      {tab === "Inbox" && (
        <section className="card">
          <h2>Reminders & requests</h2>
          {home.deliveryIssues?.map((x) => (
            <article className="line" key={x.id}>
              <div className="grow">
                <strong>{x.reason}</strong>
                <small>
                  {x.target === "doctor" ? "Clinic" : "Patient"} notification -{" "}
                  {dateText(x.at)} {clock(x.at)}
                </small>
                <p>Check the record and follow up using a verified channel.</p>
              </div>
              {x.target !== "doctor" && (
                <Button onClick={safe(() => open(x.target, "Timeline"))}>
                  Open chart
                </Button>
              )}
              <Button
                onClick={safe(() => write("review-delivery", { id: x.id }))}
              >
                Mark reviewed
              </Button>
            </article>
          ))}
          {!home.deliveryIssues?.length && !home.inbox.length && (
            <Empty>All caught up.</Empty>
          )}
          {home.inbox.map((x) => (
            <article className="stack line" key={x.id}>
              <div className="grow">
                <strong>
                  {x.name} · {x.kind}
                </strong>
                <small>
                  {x.state} · {dateText(x.due)}
                </small>
                <p>{x.text}</p>
                <Button
                  onClick={safe(() =>
                    open(
                      x.patient,
                      x.kind === "Report received" ? "Reports" : "Timeline",
                    ),
                  )}
                >
                  Open chart
                </Button>
              </div>
              {x.kind !== "Report received" && (
                <Form
                  label="Respond"
                  submit={(d) => write("resolve", { ...d, id: x.id })}
                >
                  <Field name="reply" maxLength={200} />
                  <Field name="state" options={["Acknowledged", "Closed"]} />
                </Form>
              )}
            </article>
          ))}
        </section>
      )}
      {tab === "Availability" && <Booking today={today} staff={staff} />}
      {tab === "Catalogue" && <Catalogue {...ctx} />}
      {tab === "Ledger" && !home.report && <Empty>Loading ledger…</Empty>}
      {tab === "Ledger" && home.report && (
        <Ledger
          {...ctx}
          report={home.report}
          day={day}
          select={safe(refreshHome)}
        />
      )}
      {p && (
        <>
          {[view, "My records"].includes(tab) && (
            <>
              <ProgressPreview {...ctx} />
              <Timeline {...ctx} />
            </>
          )}
          {tab === "Progress" && <Progress {...ctx} />}
          {tab === "Consultation" && (
            <Visit
              {...ctx}
              key={p.id}
              entry={
                active?.find(
                  (v) => v.patient === p.id && v.status === "In consultation",
                ) || entry
              }
            />
          )}
          {tab === "Reports" && <Reports {...ctx} refresh={() => open(p.id)} />}
          {tab === "Privacy" && owner && (
            <Privacy p={p} refresh={() => open(p.id)} />
          )}
          {tab === "Access" && <Access {...ctx} />}
          {["Private notes", "Requests"].includes(tab) && (
            <Personal {...ctx} tab={tab} />
          )}
          {tab === "Estimate" &&
          (p.draft ? p.draft.treatment : p.lastTreatment) ? (
            <>
              <PlanQuote {...ctx} />
              <details className="card">
                <summary>Create a separate quotation</summary>
                <Quote {...ctx} />
              </details>
            </>
          ) : (
            tab === "Estimate" && <Quote {...ctx} />
          )}
          {tab === "Appointments" && (
            <div className="grid">
              <section className="card">
                <h2>Visits</h2>
                {!p.appointments?.length && (
                  <Empty>No linked appointments yet.</Empty>
                )}
                {p.appointments
                  ?.slice()
                  .sort((a, b) =>
                    (a.day + a.time).localeCompare(b.day + b.time),
                  )
                  .map((x) => (
                    <article className="line" key={x.id}>
                      <div className="grow">
                        <strong>
                          {dateText(x.day)} · {clock(x.time)} IST
                        </strong>
                        <small>
                          {x.visit} · {x.duration} min
                        </small>
                      </div>
                      {x.status}
                    </article>
                  ))}
                <Button
                  onClick={() =>
                    portal ? change("Requests") : location.assign("/")
                  }
                >
                  {portal ? "Request a change" : "Manage at desk"}
                </Button>
              </section>
              {owner && <Booking {...ctx} />}
              {!portal && <SittingBooking {...ctx} />}
            </div>
          )}
        </>
      )}
    </main>
  );
}
