import { useState } from "react";
import { Button, Empty, Field, Form, Modal, Slot } from "../shared/UI";
import { dateText, clock, money } from "../shared/api";
import "./progress.css";

function when(a) {
  return dateText(a.day) + " · " + clock(a.time) + " IST";
}
function Overview({ course: c }) {
  const next = c.next && c.sessions[c.next - 1];
  const pending = c.sessions.length - c.completed;
  return (
    <div className="courseOverview">
      <div>
        <small>{pending ? pending + " pending" : "Plan complete"}</small>
        <strong>
          {c.completed} of {c.sessions.length} sittings
        </strong>
        <progress
          aria-label="Completed sittings"
          value={c.completed}
          max={c.sessions.length}
        />
      </div>
      <div>
        <small>Next appointment</small>
        <strong>
          {next ? when(next.booking) : pending ? "Not booked" : "—"}
        </strong>
        {next && <small>{next.label}</small>}
      </div>
      <div>
        <small>Amount paid</small>
        <strong>{money(c.paid)}</strong>
        <small>After refunds</small>
      </div>
      <div>
        <small>Plan balance</small>
        <strong>{money(c.remaining)}</strong>
        <small>{money(c.due)} due on invoices</small>
      </div>
    </div>
  );
}
export function ProgressPreview({ p, change }) {
  const c =
    p.progress?.find((item) => item.completed < item.sessions.length) ||
    p.progress?.[0];
  if (!c) return null;
  return (
    <section className="card stack">
      <header>
        <h2>{c.name}</h2>
        <Button onClick={() => change("Progress")}>View progress</Button>
      </header>
      <Overview course={c} />
    </section>
  );
}

function Schedule({ course, index, p, today, write, close, multi }) {
  const s = course.sessions[index];
  const used = new Set(
    p.progress.flatMap((c) => c.sessions.map((x) => x.booking?.id)),
  );
  const options = p.appointments.filter(
    (x) => !used.has(x.id) && ["Scheduled", "Checked in"].includes(x.status),
  );
  async function send(action, data) {
    await write(action, { ...data, course: course.id, sitting: index + 1 });
    close();
  }
  return (
    <Modal title={s.label} close={close}>
      {!!options.length && (
        <Form label="Link appointment" submit={(d) => send("link-sitting", d)}>
          <Field
            name="appointment"
            label="Use an existing visit"
            options={options.map((x) => ({
              value: x.id,
              label: when(x) + " · " + x.visit,
            }))}
          />
        </Form>
      )}
      <Form
        label="Book this sitting"
        submit={(d) => send("book", { ...d, duration: +d.duration })}
      >
        <h3>New appointment</h3>
        <Slot
          multi={multi}
          today={today}
          day={s.target > today ? s.target : today}
          visit={s.label}
        />
      </Form>
    </Modal>
  );
}
export function Progress(props) {
  const { doctor, p, write, safe, change, today } = props;
  const [id, select] = useState("");
  const [index, schedule] = useState(null);
  const list = p.progress || [];
  const course =
    list.find((c) => c.id === id) ||
    list.find((c) => c.completed < c.sessions.length) ||
    list[0];
  const plan = p.draft?.treatment || p.lastTreatment;
  const untracked = doctor && plan && !list.some((c) => c.id === plan.course);
  return (
    <div className="stack">
      {untracked && (
        <section className="card stack">
          <h2>{plan.name}</h2>
          <small>
            Start tracking the saved plan. Check the sitting schedule first.
            Tracking fixes the sitting order and target dates. Bookings can
            still move.
          </small>
          <Button
            primary
            onClick={safe(async () => {
              const r = await write("track-plan");
              select(r.target);
            })}
          >
            Start tracking
          </Button>
        </section>
      )}
      {!course && !untracked && (
        <Empty>
          {doctor
            ? "Save a treatment plan in Consultation to start tracking."
            : "Your clinic hasn’t shared any treatment progress yet."}
        </Empty>
      )}
      {course && (
        <>
          <section className="card stack">
            {list.length > 1 && (
              <Field
                label="Treatment plan"
                options={list.map((c, i) => ({
                  value: c.id,
                  label:
                    c.name +
                    " · " +
                    dateText(c.start) +
                    " · " +
                    (list.length - i),
                }))}
                value={course.id}
                onChange={(e) => select(e.target.value)}
              />
            )}
            <header>
              <div>
                <small>Started {dateText(course.start)}</small>
                <h2>{course.name}</h2>
              </div>
              {doctor && (
                <Button
                  primary={!course.shared}
                  onClick={safe(() => {
                    if (
                      confirm(
                        course.shared
                          ? "Hide this progress from the patient?"
                          : "Share sitting names, dates, status and payment totals with this patient? This includes totals for unreleased invoices.",
                      )
                    )
                      return write("share-progress", {
                        course: course.id,
                        shared: !course.shared,
                      });
                  })}
                >
                  {course.shared ? "Stop sharing" : "Share with patient"}
                </Button>
              )}
            </header>
            <Overview course={course} />
            <small>
              Estimate {money(course.estimate)} · Credits{" "}
              {money(course.credits)} · Balance includes planned work that has
              yet to be invoiced.
            </small>
          </section>
          <section className="card">
            <header>
              <h2>Sitting schedule</h2>
              <Button onClick={() => change("Appointments")}>
                Appointments
              </Button>
            </header>
            {course.sessions.map((s, i) => {
              const a = s.booking,
                linked = a && ["Scheduled", "Checked in"].includes(a.status);
              const params = { course: course.id, sitting: i + 1 };
              return (
                <article className="courseRow" key={i}>
                  <span className={s.completed ? "finished" : ""}>
                    {s.completed ? "✓" : i + 1}
                  </span>
                  <div className="grow">
                    <strong>
                      {i + 1}. {s.label}
                    </strong>
                    {s.completed ? (
                      <small>Completed {dateText(s.completed)}</small>
                    ) : (
                      <small>
                        {linked ? a.status : "Pending"} · Target{" "}
                        {dateText(s.target)}
                        {!linked && s.target < today ? " · Past target" : ""}
                      </small>
                    )}
                    {a && (
                      <b>
                        {a.status} · {when(a)}
                      </b>
                    )}
                  </div>
                  {doctor && (
                    <div className="row">
                      {linked ? (
                        <Button
                          onClick={safe(() => {
                            if (
                              confirm(
                                "Unlink this appointment? It stays on the clinic schedule.",
                              )
                            )
                              return write("link-sitting", {
                                ...params,
                                appointment: "",
                              });
                          })}
                        >
                          Unlink
                        </Button>
                      ) : (
                        !s.completed && (
                          <Button onClick={() => schedule(i)}>Schedule</Button>
                        )
                      )}
                      <Button
                        primary={!s.completed}
                        onClick={safe(() => {
                          if (
                            confirm(
                              (s.completed ? "Reopen " : "Mark complete — ") +
                                s.label +
                                "?" +
                                (a?.status === "Scheduled"
                                  ? " The appointment stays on the schedule."
                                  : ""),
                            )
                          )
                            return write("sitting-status", {
                              ...params,
                              completed: !s.completed,
                            });
                        })}
                      >
                        {s.completed ? "Reopen" : "Mark complete"}
                      </Button>
                    </div>
                  )}
                </article>
              );
            })}
          </section>
          {index !== null && (
            <Schedule
              multi={props.multi}
              {...props}
              course={course}
              index={index}
              close={() => schedule(null)}
            />
          )}
        </>
      )}
    </div>
  );
}
