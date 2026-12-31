import { takeTarget } from "../actions/target";
import { useEffect, useState, useRef } from "react";
import { site } from "../shared/paths";
import { Intake, intakePayload } from "./Intake";
import { api, uuid, clock } from "../shared/api";
import {
  Button,
  Check,
  Empty,
  Field,
  Form,
  Modal,
  Opening,
  Slot,
} from "../shared/UI";
import { deskRoute, destination } from "../shared/navigation";
import { ClinicShell, SidebarItems } from "../shared/ClinicShell";
import { StatStrip } from "./StatStrip";
import { Schedule } from "./Schedule";
import { DutyForDate, LanePicker } from "../scheduling/Duty";
import { Referrals } from "./Referrals";
import { EncounterNote } from "./EncounterNote";
import { TokenSlip } from "./TokenSlip";
import { Queue } from "./Queue";

export function Desk() {
  const [target] = useState(takeTarget);
  const [data, set] = useState(null),
    [issued, slip] = useState(""),
    [recalled, announce] = useState(""),
    [lane, choose] = useState(target.context || ""),
    [note, openNote] = useState(target.kind === "draft" ? target.id : ""),
    [day, select] = useState(""),
    [tab, show] = useState(() =>
      target.kind === "appointment"
        ? "Appointments"
        : target.kind === "queue"
          ? "Queue"
          : deskRoute(),
    ),
    [form, edit] = useState(null),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  const catalogue = useRef(null);
  const unsaved = useRef(false);
  const seq = useRef(0),
    pending = useRef(null);
  function resume(item) {
    if (data.multi && !item.dental) openNote(item.id);
    else location.assign(site("/care#entry-" + item.id));
  }
  async function load(date = "", version = -1) {
    const id = ++seq.current;
    try {
      const result = await api(
        "board?version=" +
          version +
          (date ? "&day=" + date : "") +
          (lane ? "&lane=" + lane : ""),
      );
      if (id !== seq.current) return;
      if (result.unchanged && result.today !== data?.today) return load(date);
      set((old) => (result.unchanged ? { ...old, now: result.now } : result));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load(day);
    return () => {
      seq.current++;
    };
  }, [day, lane]);
  useEffect(() => {
    const poll = () => {
      if (navigator.onLine && !document.hidden && !busy && !form && !note)
        load(day, data?.version);
    };
    const timer = setInterval(
      poll,
      data?.economicalQueue ? 120000 : data?.multi ? 60000 : 30000,
    );
    const disconnected = () =>
      fail(
        "Offline. The queue may be out of date. Check with the clinic team before calling the next patient.",
      );
    window.addEventListener("offline", disconnected);
    window.addEventListener("online", poll);
    document.addEventListener("visibilitychange", poll);
    return () => {
      clearInterval(timer);
      window.removeEventListener("offline", disconnected);
      window.removeEventListener("online", poll);
      document.removeEventListener("visibilitychange", poll);
    };
  }, [day, data, busy, form, note, lane]);
  async function command(action, values = {}, fromForm = false) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      if (
        data.multi &&
        action === "start" &&
        data.active.some((t) => t.id === values.id && t.status === "Intake")
      ) {
        values.reason = prompt(
          "Reason for bypassing routine nursing intake (up to 200 characters)",
        )?.trim();
        if (!values.reason) return;
      }
      if (data.multi && ["return", "defer", "transfer"].includes(action)) {
        const reason = prompt(
          "Reason for " + action + " (up to 200 characters)",
        )?.trim();
        if (!reason) return;
        values.reason = reason;
      }
      const body = {
        ...(data.multi
          ? {
              assignment: data.lane,
              directoryRevision: data.directoryRevision,
              bookingRevision:
                data.appointments.find((a) => a.id === values.id)?.revision ||
                0,
            }
          : {}),
        version: data.version,
        day: data.day,
        action,
        ...values,
      };
      if (body.directoryRevision)
        body.directoryRevision = +body.directoryRevision;
      if (action === "walkin" && data.multi && body.assignment !== data.lane) {
        body.version = (
          await api("v2/duties/" + body.assignment + "/revision")
        ).version;
      }
      const signature = JSON.stringify(body);
      if (pending.current?.signature !== signature)
        pending.current = { signature, id: uuid() };
      const receipt = await api("command", {
        ...body,
        request_id: pending.current.id,
      });
      pending.current = null;
      slip(
        ["walkin", "arrive"].includes(action) && data.multi
          ? receipt.record
          : "",
      );
      announce(action === "recall" ? receipt.token : "");
      if (action === "start") {
        if (data.multi && !receipt.dental) await load(day);
        resume({ id: receipt.record, dental: receipt.dental });
        return;
      }
      edit(null);
      const next =
        action === "walkin" ? "" : values.target || values.day || day;
      if (action === "walkin") navigate("Queue");
      if (action === "book" || action === "move") navigate("Appointments");
      const changed = values.assignment && values.assignment !== lane;
      if (changed) choose(values.assignment);
      if (next !== day) select(next);
      else if (!changed) await load(day);
    } catch (e) {
      if (e.status === 409) await load(day);
      if (fromForm) throw e;
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  if (!data)
    return error ? (
      <Empty>
        {error}
        <Button onClick={() => load(day)}>Retry</Button>
      </Empty>
    ) : (
      <Opening>Opening clinic…</Opening>
    );
  const { active, closed, appointments, staff, today, clinic, reminders } =
    data;
  const duty = data.lanes?.find((l) => l.id === data.lane);
  const doctor = data.multi
      ? Boolean(duty && staff.role !== "Reception")
      : staff.role === "Dentist",
    current = data.day === today;
  const visit = active.find((x) =>
    ["Called", "In consultation"].includes(x.status),
  );
  const waiting = active
    .filter((x) => x !== visit)
    .sort((a, b) =>
      data.multi
        ? 0
        : Number(!!b.urgent) - Number(!!a.urgent) ||
          Number(a.status === "Deferred") - Number(b.status === "Deferred") ||
          Number(b.priority) - Number(a.priority) ||
          a.arrived.localeCompare(b.arrived),
    );
  const count = appointments.filter((x) => x.status === "Scheduled").length;
  const due = reminders.filter((x) => x <= today).length;
  const book = (item) => edit({ type: item ? "move" : "book", item });
  function navigate(t) {
    history.replaceState(
      null,
      "",
      t === "Overview" ? site("/") : destination(t),
    );
    show(t);
    window.scrollTo(0, 0);
  }
  const switchTo = (t) => {
    navigate(t);
    select("");
    fail("");
  };
  const walk = form?.type === "walkin",
    move = form?.type === "move";
  if (note)
    return (
      <ClinicShell
        capabilities={data.capabilities}
        staff={staff}
        clinic={clinic}
        demo={data.demo}
        multi={data.multi}
        wards={data.wards}
        active="Queue"
        workspace="Visit"
        desk
        change={(destination) => {
          if (unsaved.current && !confirm("Discard unsaved changes?")) return;
          unsaved.current = false;
          openNote("");
          switchTo(destination);
          if (!day) load();
        }}
        readingChart
      >
        <EncounterNote
          cache={catalogue}
          uid={note}
          unsaved={unsaved}
          close={() => {
            unsaved.current = false;
            openNote("");
            load(day);
          }}
        />
      </ClinicShell>
    );
  return (
    <ClinicShell
      capabilities={data.capabilities}
      staff={staff}
      clinic={clinic}
      demo={data.demo}
      multi={data.multi}
      wards={data.wards}
      planNotice={data.planNotice}
      desk
      onTask={(row) => {
        if (row.kind === "queue" || row.kind === "appointment") {
          choose(row.lane || "");
          switchTo(row.kind === "queue" ? "Queue" : "Appointments");
          if (!day && lane === (row.lane || "")) load();
          return true;
        }
        if (row.kind === "draft" && !row.dental) {
          openNote(row.id);
          return true;
        }
      }}
      active={tab}
      change={switchTo}
      due={due}
    >
      <main className="desk stack">
        <header className="pageHeading">
          <div>
            <h1>
              {tab === "Overview"
                ? "Clinic overview"
                : tab === "Queue"
                  ? "Patient queue"
                  : tab}
            </h1>
            <small>
              {new Date(data.day).toLocaleDateString("en-IN", {
                weekday: "long",
                day: "numeric",
                month: "long",
                year: "numeric",
                timeZone: "Asia/Kolkata",
              })}{" "}
              <span className="sync">
                <i /> Synced {clock(data.now)}
                {data.economicalQueue && " · 2 min refresh"}
              </span>
            </small>
          </div>
          {!data.paused &&
            !(data.multi && data.capabilities?.["opd.parallel"] === false) &&
            staff.role !== "Doctor" && (
              <div className="row">
                <Button icon="calendar" onClick={() => book()}>
                  Book appointment
                </Button>
                <Button
                  primary
                  icon="plus"
                  onClick={() => edit({ type: "walkin" })}
                >
                  Add walk-in
                </Button>
              </div>
            )}
        </header>
        <div className="deskFilters">
          {data.multi && (
            <LanePicker
              data={data}
              select={(id) => {
                fail("");
                choose(id);
              }}
              busy={busy}
            />
          )}
          {["Appointments", "History"].includes(tab) && (
            <div className="row dayTools">
              <Field
                aria-label="Select date"
                name="day"
                label=""
                type="date"
                value={day || today}
                onChange={(e) => select(e.target.value)}
              />
              <Button onClick={() => select("")}>Today</Button>
            </div>
          )}
        </div>
        {data.multi && doctor && (
          <SidebarItems
            items={[["Referrals", "inbox", () => edit({ type: "referrals" })]]}
          />
        )}
        {active
          .filter(
            (x) => x.id === issued && ["Waiting", "Intake"].includes(x.status),
          )
          .map((x) => (
            <div key={x.id} className="notice row" role="status">
              <strong className="grow">
                Token {x.token} · {x.roomName}
              </strong>
              <TokenSlip ticket={x} />
              <Button onClick={() => slip("")}>Done</Button>
            </div>
          ))}
        {recalled && visit?.token === recalled && (
          <div className="notice" role="status">
            Recall requested for {recalled}. Paired screens update on the next
            refresh.
          </div>
        )}
        {data.unfinished?.length > 0 && tab === "Overview" && (
          <details className="card">
            <summary>
              Unfinished documentation · {data.unfinished.length}
            </summary>
            {data.unfinished.map((x) => (
              <article key={x.id} className="line">
                <div className="grow">
                  <strong>{x.name}</strong>
                  <small>
                    {x.day} · {x.serviceName}
                  </small>
                </div>
                {x.dental ? (
                  <Button href={"/care#draft-" + x.id}>Continue</Button>
                ) : (
                  <Button onClick={() => resume(x)}>Continue</Button>
                )}
              </article>
            ))}
          </details>
        )}
        {error && (
          <div role="alert" className="error">
            {error}{" "}
            <Button
              onClick={() => {
                fail("");
                load(day);
              }}
            >
              Refresh
            </Button>
          </div>
        )}
        {tab === "Overview" && current && (
          <StatStrip
            {...{ waiting, closed, count, net: data.net, multi: data.multi }}
          />
        )}
        {due > 0 && tab === "Overview" && (
          <a className="notice" href={site("/care#inbox")}>
            {due} reminders or requests due · Open inbox →
          </a>
        )}
        <div className={tab === "Overview" ? "deskColumns" : "stack"}>
          {["Overview", "Queue"].includes(tab) && current && (
            <Queue
              key={data.lane}
              {...{ waiting, visit, doctor, command, busy, data, resume, duty }}
            />
          )}
          {["Overview", "Appointments"].includes(tab) && (
            <Schedule
              {...{ appointments, day: data.day, today, book, busy, command }}
              compact={tab === "Overview"}
              multi={data.multi}
              readOnly={staff.role === "Doctor" || data.paused}
              pick={(d) => {
                switchTo("Appointments");
                select(d === today ? "" : d);
              }}
            />
          )}
          {tab === "History" && (
            <section className="card">
              <h2>Closed visits</h2>
              {!closed.length && <Empty>No closed visits.</Empty>}
              {[...closed].reverse().map((x) => (
                <article key={x.id} className="line">
                  <b>{x.token}</b>
                  <del className="grow">{x.name}</del>
                  {x.status} · {clock(x.ended)}
                  {data.wards &&
                    x.encounter &&
                    (staff.role === "Reception" ||
                      x.providerId === staff.id) && (
                      <Button href={"/wards#visit-" + x.encounter}>
                        Request admission
                      </Button>
                    )}
                  {x.encounter && x.providerId === staff.id && !x.dental && (
                    <Button onClick={() => resume(x)}>Visit record</Button>
                  )}
                  {x.patient && staff.role !== "Doctor" && (
                    <Button href={"/care#record-" + x.patient}>Chart</Button>
                  )}
                </article>
              ))}
            </section>
          )}
        </div>
        <footer>
          {data.multi ? "Outpatient care" : "Clinic desk"} · India Standard Time{" "}
          <Button onClick={() => load(day)} icon="refresh">
            Refresh
          </Button>
        </footer>
      </main>

      {form?.type === "referrals" ? (
        <Modal title="Referrals & return reports" close={() => edit(null)}>
          <Referrals staff={staff} refresh={() => load(day)} />
        </Modal>
      ) : (
        form && (
          <Modal
            title={
              walk
                ? "Register walk-in"
                : move
                  ? "Move appointment"
                  : "Book appointment"
            }
            close={() => edit(null)}
          >
            <Form
              label={
                walk ? "Add to queue" : move ? "Reschedule" : "Book appointment"
              }
              submit={(d) =>
                command(
                  form.type,
                  walk
                    ? {
                        ...intakePayload(d),
                        age: d.age ? Number(d.age) : undefined,
                        day: today,
                        priority: !!d.priority,
                        urgent: !!d.urgent,
                      }
                    : move
                      ? {
                          id: form.item.id,
                          ...(data.multi
                            ? {
                                assignment: d.assignment,
                                directoryRevision: +d.directoryRevision,
                                bookingRevision: form.item.revision || 0,
                              }
                            : {}),
                          target: d.day,
                          time: d.time,
                          duration: +d.duration,
                        }
                      : {
                          ...intakePayload(d),
                          age: d.age ? Number(d.age) : undefined,
                          duration: +d.duration,
                        },
                  true,
                )
              }
            >
              {move ? (
                <strong>{form.item.name}</strong>
              ) : (
                <Intake walk={walk} />
              )}
              {walk ? (
                <>
                  {data.multi && (
                    <DutyForDate day={today} preferred={data.lane} walk />
                  )}
                  <Check name="urgent" required={false}>
                    Urgent case · alert clinician directly
                  </Check>
                  <Check name="priority" required={false}>
                    Priority case
                  </Check>
                </>
              ) : (
                <Slot
                  day={data.day < today ? today : data.day}
                  today={today}
                  item={form.item}
                  multi={data.multi}
                  preferred={data.lane}
                />
              )}
            </Form>
          </Modal>
        )
      )}
    </ClinicShell>
  );
}
