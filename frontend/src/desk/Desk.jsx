import { useEffect, useState, useRef } from "react";
import { site } from "../shared/paths";
import { Intake } from "./Intake";
import { api, uuid, clock } from "../shared/api";
import { Button, Check, Empty, Field, Form, Modal, Slot } from "../shared/UI";
import { deskRoute, destination } from "../shared/navigation";
import { ClinicShell } from "../shared/ClinicShell";
import { StatStrip } from "./StatStrip";
import { Schedule } from "./Schedule";
import { Queue } from "./Queue";

export function Desk() {
  const [data, set] = useState(null),
    [day, select] = useState(""),
    [tab, show] = useState(deskRoute),
    [form, edit] = useState(null),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  const seq = useRef(0);
  async function load(date = "", version = -1) {
    const id = ++seq.current;
    try {
      const result = await api(
        "board?version=" + version + (date ? "&day=" + date : ""),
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
  }, [day]);
  useEffect(() => {
    const poll = () => {
      if (!document.hidden && !busy && !form) load(day, data?.version);
    };
    const timer = setInterval(poll, 30000);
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
  }, [day, data, busy, form]);
  async function command(action, values = {}, fromForm = false) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      const receipt = await api("command", {
        request_id: uuid(),
        version: data.version,
        day: data.day,
        action,
        ...values,
      });
      if (action === "start") {
        location.assign(site("/care#entry-" + receipt.record));
        return;
      }
      edit(null);
      const next =
        action === "walkin" ? "" : values.target || values.day || day;
      if (action === "walkin") navigate("Queue");
      if (action === "book" || action === "move") navigate("Appointments");
      if (next !== day) select(next);
      else await load(day);
    } catch (e) {
      if (e.status === 409) await load(day);
      if (fromForm) throw e;
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  if (!data)
    return (
      <Empty>
        {error || "Opening clinic…"}
        {error && <Button onClick={() => load(day)}>Retry</Button>}
      </Empty>
    );
  const { active, closed, appointments, staff, today, clinic, reminders } =
    data;
  const doctor = staff.role === "Dentist",
    current = data.day === today;
  const visit = active.find((x) =>
    ["Called", "In consultation"].includes(x.status),
  );
  const waiting = active
    .filter((x) => x !== visit)
    .sort(
      (a, b) =>
        Number(!!b.urgent) - Number(!!a.urgent) ||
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
  return (
    <ClinicShell
      staff={staff}
      clinic={clinic}
      demo={data.demo}
      desk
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
              </span>
            </small>
          </div>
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
        </header>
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
        {["Appointments", "History"].includes(tab) && (
          <div className="row">
            <Field
              aria-label="Select date"
              name="day"
              label="Select date"
              type="date"
              value={day || today}
              onChange={(e) => select(e.target.value)}
            />
            <Button onClick={() => select("")}>Today</Button>
          </div>
        )}
        {tab === "Overview" && current && (
          <StatStrip {...{ waiting, closed, count, net: data.net }} />
        )}
        {due > 0 && tab === "Overview" && (
          <a className="notice" href={site("/care#inbox")}>
            {due} reminders or requests due · Open inbox →
          </a>
        )}
        <div className={tab === "Overview" ? "deskColumns" : "stack"}>
          {["Overview", "Queue"].includes(tab) && current && (
            <Queue {...{ waiting, visit, doctor, command, busy, data }} />
          )}
          {["Overview", "Appointments"].includes(tab) && (
            <Schedule
              {...{ appointments, day: data.day, today, book, busy, command }}
              compact={tab === "Overview"}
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
                  {x.patient && (
                    <Button href={"/care#record-" + x.patient}>Chart</Button>
                  )}
                </article>
              ))}
            </section>
          )}
        </div>
        <footer>
          Single chair · India Standard Time{" "}
          <Button onClick={() => load(day)} icon="refresh">
            Refresh
          </Button>
        </footer>
      </main>
      {form && (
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
                      ...d,
                      age: d.age ? Number(d.age) : undefined,
                      day: today,
                      priority: !!d.priority,
                      urgent: !!d.urgent,
                    }
                  : move
                    ? {
                        id: form.item.id,
                        target: d.day,
                        time: d.time,
                        duration: +d.duration,
                      }
                    : {
                        ...d,
                        age: d.age ? Number(d.age) : undefined,
                        duration: +d.duration,
                      },
                true,
              )
            }
          >
            {move ? <strong>{form.item.name}</strong> : <Intake />}
            {walk ? (
              <>
                <Check name="urgent" required={false}>
                  Urgent case - alert dentist directly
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
              />
            )}
          </Form>
        </Modal>
      )}
    </ClinicShell>
  );
}
