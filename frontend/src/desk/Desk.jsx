import { useEffect, useState, useRef } from "react";
import { api, uuid, dateText, money, clock } from "../shared/api";
import {
  Brand,
  Button,
  Check,
  Empty,
  Field,
  Form,
  Modal,
  Slot,
} from "../shared/UI";
import { Icon } from "../shared/Icon";
import { Push, logout } from "../shared/Push";
import { Queue } from "./Queue";

export function Desk() {
  const [data, set] = useState(null),
    [day, select] = useState(""),
    [tab, show] = useState("Overview"),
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
      await api("command", {
        request_id: uuid(),
        version: data.version,
        day: data.day,
        action,
        ...values,
      });
      edit(null);
      const next =
        action === "walkin" ? "" : values.target || values.day || day;
      if (action === "walkin") show("Queue");
      if (action === "book" || action === "move") show("Appointments");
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
  const nav = [
    ["Overview", "dashboard"],
    ["Queue", "queue"],
    ["Appointments", "calendar"],
    ["History", "history"],
  ];
  const book = (item) => edit({ type: item ? "move" : "book", item });
  const switchTo = (t) => {
    show(t);
    select("");
    fail("");
  };
  const walk = form?.type === "walkin",
    move = form?.type === "move";
  return (
    <div className="shell">
      <aside>
        <Brand />
        <div className="clinic">
          <Icon name="clinic" />
          {clinic}
        </div>
        <nav>
          {nav.map(([name, icon]) => (
            <button
              key={name}
              aria-current={name === tab ? "page" : undefined}
              onClick={() => switchTo(name)}
            >
              <Icon name={icon} />
              {name}
            </button>
          ))}
          <a href="/care#kpis">
            <Icon name="pulse" /> KPIs
          </a>
          <a href="/care">
            <Icon name="tooth" />
            Records {due > 0 && <b>{due}</b>}
          </a>
        </nav>
        <div className="profile">
          <strong>{staff.name}</strong>
          <small>
            {staff.role} · {data.plan}
          </small>
          <Push staff={staff} />
          <Button icon="logout" onClick={logout}>
            Sign out
          </Button>
        </div>
      </aside>
      <main className="desk stack">
        {data.demo && (
          <small className="demo">
            Demo workspace · Fictional patients only
          </small>
        )}
        <header>
          <div>
            <small>
              {dateText(data.day)} · Last sync {clock(data.now)} IST
            </small>
            <h1>{tab === "Overview" ? "Clinic overview" : tab}</h1>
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
          <section className="metrics">
            {[
              [
                "queue",
                "Waiting",
                waiting.filter((x) => x.status === "Waiting").length,
              ],
              ["calendar", "Scheduled", count],
              [
                "done",
                "Completed",
                closed.filter((x) => x.status === "Completed").length,
              ],
              ["pulse", "Net collected", money(data.net)],
            ].map(([icon, label, n]) => (
              <article className="card" key={label}>
                <span>
                  <Icon name={icon} />
                </span>
                <div>
                  <small>{label}</small>
                  <strong>{n}</strong>
                </div>
              </article>
            ))}
          </section>
        )}
        {due > 0 && tab === "Overview" && (
          <a className="notice" href="/care">
            {due} reminders or requests due · Open inbox →
          </a>
        )}
        <div className={tab === "Overview" ? "columns" : "stack"}>
          {["Overview", "Queue"].includes(tab) && current && (
            <Queue {...{ waiting, visit, doctor, command, busy, data }} />
          )}
          {["Overview", "Appointments"].includes(tab) && (
            <section className="card">
              <header>
                <h2>Appointments</h2>
                {tab === "Overview" ? (
                  <Button onClick={() => switchTo("Appointments")}>
                    View all
                  </Button>
                ) : (
                  <small>{count} scheduled</small>
                )}
              </header>
              {!appointments.length && (
                <Empty>No appointments for this date.</Empty>
              )}
              {[...appointments]
                .sort((a, b) => a.time.localeCompare(b.time))
                .map((a) => (
                  <article className="line" key={a.id}>
                    <div className="grow">
                      <strong>{a.name}</strong>
                      <small>
                        {a.visit} · {a.duration} min
                      </small>
                      <small>{a.phone}</small>
                    </div>
                    <b>{clock(a.time)}</b>
                    {a.status === "Scheduled" ? (
                      <div className="row">
                        {current && (
                          <Button
                            disabled={busy}
                            onClick={() => command("arrive", { id: a.id })}
                          >
                            Check in
                          </Button>
                        )}
                        <Button onClick={() => book(a)}>Move</Button>
                        <Button
                          onClick={() =>
                            confirm("Cancel this appointment?") &&
                            command("cancel", { id: a.id })
                          }
                        >
                          Cancel
                        </Button>
                      </div>
                    ) : (
                      <small>{a.status}</small>
                    )}
                  </article>
                ))}
            </section>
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
                    : { ...d, duration: +d.duration },
                true,
              )
            }
          >
            {move ? (
              <strong>{form.item.name}</strong>
            ) : (
              <>
                <Field name="name" label="Patient name" maxLength={80} />
                <Field
                  name="phone"
                  type="tel"
                  label="Mobile number"
                  placeholder="+91"
                  maxLength={24}
                />
              </>
            )}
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
    </div>
  );
}
