import { useEffect, useState, useRef } from "react";
import { site } from "../shared/paths";
import { Document } from "./Document";
import {
  act,
  api,
  uuid,
  portal,
  dateText,
  clock,
  demographics,
} from "../shared/api";
import { Dashboard } from "../analytics/Dashboard";
import { Progress, ProgressPreview } from "../treatment/Progress";
import { PlanQuote, SittingBooking } from "../treatment/PlanSummary";
import { Button, Empty, Form, Field, Tabs } from "../shared/UI";
import {
  workspaceRoute,
  staffCanOpen,
  destination,
} from "../shared/navigation";
import { ClinicShell, Avatar } from "../shared/ClinicShell";
import { Privacy } from "../portal/Privacy";
import { Booking } from "../scheduling/Booking";
import { Directory } from "./Directory";
import { Visit } from "./Visit";
import { Catalogue } from "./Catalogue";
import { Access, Personal, Reports } from "../portal/Patient";
import { Timeline } from "./Timeline";
import { Ledger } from "../billing/Ledger";
import { Quote } from "../billing/Billing";

export function Workspace() {
  const [home, setHome] = useState(),
    [p, chart] = useState(),
    [error, fail] = useState(""),
    [tab, choose] = useState(portal ? "My records" : "Patients"),
    [catalog, setCatalog] = useState(null);
  const [entry, link] = useState(null),
    [day, date] = useState("");
  const dirty = useRef(false);
  const [issued, setIssued] = useState(null);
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
    const route = workspaceRoute(h.staff.role === "Dentist");
    if (route) choose(route);
    if (route === "Ledger") date(h.today);
    if (kind) history.replaceState(null, "", site("/care"));
    if (kind === "record") await open(id, "Timeline");
    if (kind === "entry") {
      const v = h.active.find((x) => x.id === id);
      if (!v || v.status !== "In consultation" || h.staff.role !== "Dentist")
        throw Error("This consultation is no longer active.");
      if (v.patient) await open(v.patient, "Consultation", v);
      else await resume(v);
    }
  }
  async function resume(v) {
    const board = await api("board");
    const result = await api("command", {
      action: "start",
      id: v.id,
      day: board.today,
      version: board.version,
      request_id: uuid(),
    });
    await refreshHome(board.today);
    await open(result.patient, "Consultation", {
      ...v,
      patient: result.patient,
    });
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
    const staffSection =
      !portal && staffCanOpen(t, home.staff.role === "Dentist");
    if (staffSection) history.replaceState(null, "", destination(t));
    if (tab === "KPIs" && !catalog && home.staff.role === "Dentist")
      safe(refreshCatalog)();
    choose(t);
    fail("");
    window.scrollTo(0, 0);
    if (staffSection) {
      chart(null);
      link(null);
      if (t === "Patients") safe(refreshHome)();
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
  const chair =
    p &&
    doctor &&
    active.find((x) => x.patient === p.id && x.status === "In consultation");
  async function releaseChair(action) {
    if (dirty.current) {
      fail("Save the draft before leaving the visit.");
      return;
    }
    if (
      action !== "return" &&
      !confirm(
        (action === "finish" ? "Finish visit for " : "Mark left for ") +
          p.name +
          "?",
      )
    )
      return;
    const board = await api("board");
    await api("command", {
      action,
      id: chair.id,
      day: board.today,
      version: board.version,
      request_id: uuid(),
    });
    location.assign(site("/#queue"));
  }
  async function write(action, data) {
    const result = await read(action, data);
    if (action === "sign") {
      if (result.registration)
        setHome((old) => ({
          ...old,
          staff: { ...old.staff, registration: result.registration },
        }));
      change("Timeline");
      try {
        await open(p.id, "Timeline", entry);
        setIssued(await read("document", { id: result.documentId }));
      } catch {
        fail(
          "Visit signed. Refresh the timeline to reopen the signed document.",
        );
      }
      return result;
    }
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
    clinicLayout: home.consultationLayout || "steps",
    saveLayout: async (layout) => {
      const result = await act("consultation-layout", {
        layout,
        previous: home.consultationLayout || "steps",
      });
      setHome((old) => ({
        ...old,
        consultationLayout: result.consultationLayout,
      }));
    },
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
    <ClinicShell
      onChart={safe(async (id) => {
        if (
          dirty.current &&
          !confirm("Leave the consultation and lose unsaved changes?")
        )
          return;
        await open(id, "Timeline");
        dirty.current = false;
        history.replaceState(null, "", site("/care"));
        if (!catalog && doctor) await refreshCatalog();
      })}
      {...{ staff, clinic: home.clinic, demo, choices, change }}
      readingChart={!portal && !!p}
      active={portal ? tab : p ? "Patients" : tab}
      due={home.inbox?.length || 0}
    >
      <main className={"records stack" + (portal ? " portalRecords" : "")}>
        <section className="recordHead pageHeading">
          <div className="row">
            {p && <Avatar name={p.name} />}
            <div>
              <h1>
                {p
                  ? p.name
                  : {
                      KPIs: "Clinic performance",
                      Patients: "Patient records",
                      Catalogue: "Clinic catalogue",
                      Ledger: "Daily ledger",
                      Inbox: "Clinic inbox",
                      Availability: "Booking availability",
                    }[tab] || tab}
              </h1>
              {p ? (
                <small>
                  {demographics(p)} · +91 {p.phone}
                </small>
              ) : (
                <small>
                  {
                    {
                      KPIs: "On-demand reports and saved results",
                      Patients: "Find a chart or register a new patient",
                      Catalogue:
                        "Manage medicines, procedures and treatment plans",
                      Ledger: "Payments, adjustments and cash reconciliation",
                      Inbox: "Reminders, patient requests and reports",
                      Availability: "Choose when patients can book online",
                    }[tab]
                  }
                </small>
              )}
            </div>
          </div>
          <div className="row">
            {portal && owner && tab === "My records" && (
              <Button
                primary
                icon="calendar"
                onClick={() => change("Appointments")}
              >
                Book a visit
              </Button>
            )}
            {p && !portal && (
              <Button icon="back" onClick={() => change("Patients")}>
                All patients
              </Button>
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
        {issued && <Document doc={issued} close={() => setIssued(null)} />}
        {chair && (
          <div className="row visitActions">
            <strong>{chair.token} · In consultation</strong>
            <Button onClick={safe(() => releaseChair("return"))}>
              Return to queue
            </Button>
            <Button onClick={safe(() => releaseChair("leave"))}>
              Mark left
            </Button>
            <Button primary onClick={safe(() => releaseChair("finish"))}>
              Finish visit
            </Button>
          </div>
        )}
        {p && !portal && <Tabs choices={choices} value={tab} change={change} />}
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
        {tab === "Patients" && (
          <Directory {...ctx} active={active} resume={resume} />
        )}
        {tab === "Inbox" && (
          <section className="card">
            <h2>Reminders & requests</h2>
            {home.deliveryIssues?.map((x) => (
              <article className="line" key={x.id}>
                <div className="grow">
                  <strong>{x.reason}</strong>
                  <small>
                    {x.target === "doctor" ? "Clinic" : "Patient"} notification
                    - {dateText(x.at)} {clock(x.at)}
                  </small>
                  <p>
                    Check the record and follow up using a verified channel.
                  </p>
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
            {tab === "Reports" && (
              <Reports {...ctx} refresh={() => open(p.id)} />
            )}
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
              <div className="grid cardPair">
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
                      portal ? change("Requests") : location.assign(site("/"))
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
    </ClinicShell>
  );
}
