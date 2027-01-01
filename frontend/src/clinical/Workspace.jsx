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
import { Button, Empty, Form, Field, Opening, Tabs } from "../shared/UI";
import {
  workspaceRoute,
  staffCanOpen,
  destination,
} from "../shared/navigation";
import { VisitSummary } from "../portal/VisitSummary";
import { Card as PatientCard } from "../registration/shared";
import { ClinicShell, Avatar } from "../shared/ClinicShell";
import { QueueStatus } from "../portal/QueueStatus";
import { Privacy } from "../portal/Privacy";
import { Booking } from "../scheduling/Booking";
import { Directory } from "./Directory";
import { Visit } from "./Visit";
import { Catalogue } from "./Catalogue";
import { Access, Personal, Reports } from "../portal/Patient";
import { Feedback } from "../portal/Feedback";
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
  const [hi, setHindi] = useState(false);
  const [issued, setIssued] = useState(null);
  const portalRead = useRef(0);
  const [checking, setChecking] = useState(false);
  const [accessError, setAccessError] = useState(false);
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
    if (!selected && home?.multi)
      selected = home.active.find((x) => x.patient === id && x.dental);
    const sequence = ++portalRead.current;
    const r = await act(
      "view",
      selected?.assignment ? { entry: selected.id } : {},
      id,
    );
    if (portal && sequence !== portalRead.current) return;
    chart(r.chart);
    if (portal) {
      setHome(r);
      setAccessError(false);
      setChecking(false);
    }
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
      location.hash.match(/^#(entry|record|draft)-([a-f0-9]{32})$/) || [];
    const route = workspaceRoute(h.staff.role === "Dentist");
    if (
      route &&
      !(route === "KPIs" && h.capabilities?.["analytics.kpi"] === false) &&
      !(
        route === "Availability" &&
        h.capabilities?.["patient.booking"] === false
      )
    )
      choose(route);
    if (route === "Ledger") date(h.today);
    if (kind) history.replaceState(null, "", site("/care"));
    if (kind === "record") await open(id, "Timeline");
    if (kind === "draft") {
      const pending = h.unfinished?.find((x) => x.id === id && x.dental);
      if (!pending) throw Error("Draft unavailable.");
      await open(pending.patient, "Consultation", pending);
    }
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
  // Revalidate a shared phone's grant before revealing a backgrounded summary.
  async function resumeSummary() {
    setChecking(true);
    setAccessError(false);
    try {
      await open();
    } catch {
      setAccessError(true);
    }
  }
  useEffect(() => {
    if (!portal || tab !== "My records") return;
    let hidden = false;
    const hide = () => {
      hidden = true;
      portalRead.current++;
      setChecking(true);
    };
    const resume = () => {
      if (document.hidden) hide();
      else if (hidden) {
        hidden = false;
        resumeSummary();
      }
    };
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", resume);
    return () => {
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", resume);
    };
  }, [tab]);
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
    if (portal && t === "My records") resumeSummary();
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
  if (portal && checking)
    return (
      <Empty>
        {accessError ? (
          <Button onClick={resumeSummary}>
            {hi ? "फिर से कोशिश करें" : "Retry access check"}
          </Button>
        ) : hi ? (
          "पहुँच की जाँच हो रही है…"
        ) : (
          "Checking access…"
        )}
      </Empty>
    );
  if (!home)
    return error ? (
      <Empty>
        {error}
        <Button onClick={safe(start)}>Retry</Button>
      </Empty>
    ) : (
      <Opening>Opening workspace…</Opening>
    );
  const { staff, today, demo, active } = home;
  const doctor = staff.role === "Dentist",
    owner = staff.scope === "Patient";
  const view = "Timeline";
  const read = (action, data) =>
    act(
      action,
      home.multi &&
        p?.encounter &&
        ["save", "sign", "discard", "plan-quote"].includes(action)
        ? { ...data, entry: p.encounter, previousDraft: p.draft?.id || "" }
        : action === "book" && home.multi
          ? { ...data, directoryRevision: +data.directoryRevision }
          : data,
      p?.id,
      p?.version,
    );
  const chair =
    p &&
    doctor &&
    active.find(
      (x) =>
        x.patient === p.id &&
        (!home.multi || x.id === p.encounter) &&
        x.status === "In consultation",
    );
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
    const reason =
      home.multi && action === "return"
        ? prompt("Reason for returning to queue")?.trim()
        : "";
    if (home.multi && action === "return" && !reason) return;
    const board = await api(
      "board" + (home.multi ? "?lane=" + chair.assignment : ""),
    );
    await api("command", {
      action,
      reason,
      assignment: chair.assignment,
      directoryRevision: board.directoryRevision,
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
        profileChanged: data.profileResolution ? false : old.profileChanged,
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
    reload: () => open(p.id, undefined, entry),
    p,
    multi: home.multi,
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
    capabilities: home.capabilities,
    voice: home.voice && p?.capabilities?.["ai.dictation"] !== false,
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
        owner && p?.queueEnabled && "My queue",
        owner && "Progress",
        owner && "Reports",
        owner && "Privacy",
        staff.scope !== "Billing" && "Appointments",
        "Requests",
        p?.feedbackAreas && "Feedback",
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
          home.capabilities?.["analytics.kpi"] !== false && "KPIs",
          home.capabilities?.["patient.booking"] !== false && "Availability",
          doctor && "Inbox",
          doctor && "Catalogue",
          "Ledger",
        ];
  return (
    <ClinicShell
      capabilities={home.capabilities}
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
      localRead={portal ? () => open() : undefined}
      {...{ staff, clinic: home.clinic, demo, choices, change }}
      multi={home.multi}
      wards={home.wards}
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
                {portal && hi ? "रीफ़्रेश करें" : "Refresh"}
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
        {portal && owner && p?.card && tab === "My records" && (
          <details className="card">
            <summary>My check-in card</summary>
            <PatientCard person={p} />
          </details>
        )}
        {p && !portal && <Tabs choices={choices} value={tab} change={change} />}
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
        {tab === "KPIs" && home.capabilities?.["analytics.kpi"] !== false && (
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
            {home.multi && (
              <small>
                Open Pending actions for patient requests, recalls and delivery
                issues.
              </small>
            )}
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
            mayClose={doctor || staff.directoryScope === "*"}
            day={day}
            select={safe(refreshHome)}
          />
        )}
        {p && (
          <>
            {[view, "My records"].includes(tab) && (
              <>
                {portal ? (
                  <VisitSummary
                    key={p.id + p.overview?.asOf}
                    {...{ p, staff, change, read, hi, setHindi }}
                  />
                ) : (
                  <ProgressPreview {...ctx} />
                )}
                <Timeline {...ctx} />
              </>
            )}
            {portal && owner && tab === "My queue" && <QueueStatus />}
            {tab === "Progress" && <Progress {...ctx} />}
            {tab === "Consultation" &&
            home.multi &&
            (p.signed || (!p.encounter && !p.draft)) ? (
              <section className="card stack">
                <h2>
                  {p.signed ? "Visit signed" : "Start a visit from your queue"}
                </h2>
                <Button href="/#queue">Go to queue</Button>
              </section>
            ) : (
              tab === "Consultation" && (
                <Visit
                  {...ctx}
                  key={p.encounter || p.id}
                  entry={
                    home.multi
                      ? entry
                      : active?.find(
                          (v) =>
                            v.patient === p.id &&
                            v.status === "In consultation",
                        ) || entry
                  }
                />
              )
            )}
            {tab === "Reports" && (
              <Reports {...ctx} refresh={() => open(p.id)} />
            )}
            {tab === "Privacy" && owner && (
              <Privacy p={p} refresh={() => open(p.id)} />
            )}
            {tab === "Access" && <Access {...ctx} />}
            {tab === "Feedback" && <Feedback {...ctx} />}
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
                            {x.dentist && " · " + x.dentist}
                            {x.facilityName &&
                              " · " + x.facilityName + " · " + x.roomName}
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
                {owner && p.capabilities?.["patient.booking"] !== false && (
                  <Booking {...ctx} />
                )}
                {!portal && <SittingBooking {...ctx} />}
              </div>
            )}
          </>
        )}
      </main>
    </ClinicShell>
  );
}
