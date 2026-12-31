import { useEffect, useRef, useState } from "react";
import { Button, Check, Field, Form, Modal } from "../shared/UI";
import { api, clock, dateText, uuid } from "../shared/api";
import { choices, useCommands } from "./client";
import "./bookings.css";

export const readBookings = (action, data = {}) =>
  api("v2/bookings/read", { action, data, request_id: uuid() });
const ist = (value) => value + "+05:30";
export const slotTime = (value) => clock(ist(value));
export const slotDay = (value) =>
  new Date(value.slice(0, 10) + "T12:00:00+05:30").toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "Asia/Kolkata",
  });
const answers = ["No", "Yes", "Not sure"];

export function Safety({ questions, saved = {}, optional }) {
  const rows = Object.entries(questions || {});
  if (!rows.length) return null;
  return (
    <fieldset className="spec stack">
      <legend>Safety questions</legend>
      {rows.map(([key, label]) => (
        <Field
          key={key}
          name={"ask-" + key}
          label={label}
          optional={optional}
          defaultValue={saved[key] || ""}
          options={[{ value: "", label: "Select an answer" }, ...answers]}
        />
      ))}
      <small>
        “Yes” or “Not sure” needs a doctor to clear it before the test.
      </small>
    </fieldset>
  );
}
// All questions answered, or none. A part answer is never sent as complete.
function collect(form, questions) {
  const keys = Object.keys(questions || {});
  const found = keys.filter((k) => form["ask-" + k]);
  if (!found.length) return undefined;
  if (found.length < keys.length)
    throw Error("Answer every safety question, or leave them all for arrival.");
  return Object.fromEntries(keys.map((k) => [k, form["ask-" + k]]));
}

function headline(offer) {
  const [today] = offer.days;
  const first = offer.earliest;
  if (!first) return "No free time in the next 90 days.";
  const when =
    slotDay(first.start) + ", " + slotTime(first.start) + " · " + first.name;
  if (first.start.slice(0, 10) === offer.today) return "Free today · " + when;
  const kept = today.limit - today.booked;
  const reason =
    today.day !== offer.today
      ? ""
      : {
          Full:
            kept > 0
              ? `Today is full. ${kept} kept for urgent tests. `
              : `Today is full, ${today.booked} booked. `,
          Closed: "Closed today. ",
          Finished: "No time left today. ",
        }[today.state] || "";
  return reason + "Earliest time · " + when;
}

function Days({ offer, pick, busy }) {
  return (
    <div className="dayStrip" role="group" aria-label="Choose a day">
      {offer.days.map((d) => (
        <button
          type="button"
          key={d.day}
          disabled={busy || ["Closed", "Finished"].includes(d.state)}
          aria-pressed={offer.day === d.day}
          className={"dayPick " + d.state}
          onClick={() => pick(d.day)}
        >
          <b>{d.day === offer.today ? "Today" : slotDay(d.day)}</b>
          <small>{d.state === "Open" ? d.left + " left" : d.state}</small>
        </button>
      ))}
    </div>
  );
}

export function BookTest({ facility, id, close, done, urgentDesk }) {
  const { post, busy } = useCommands(facility, "v2/bookings");
  const [offer, set] = useState(),
    [error, fail] = useState(""),
    [loading, wait] = useState(true),
    [view, show] = useState(""),
    [slot, choose] = useState(),
    [filter, narrow] = useState({});
  const seq = useRef(0);
  async function load(next = {}) {
    const n = ++seq.current;
    wait(true);
    fail("");
    try {
      const wanted = { ...filter, ...next };
      const data = await readBookings("offer", {
        facility,
        id,
        ...Object.fromEntries(Object.entries(wanted).filter(([, v]) => v)),
      });
      if (n !== seq.current) return;
      narrow(wanted);
      set(data);
      choose(
        data.earliest && data.day === data.earliest.start.slice(0, 10)
          ? data.earliest
          : data.times[0],
      );
      return data;
    } catch (e) {
      if (n === seq.current) fail(e.message);
    } finally {
      if (n === seq.current) wait(false);
    }
  }
  useEffect(() => {
    load();
    return () => {
      seq.current++;
    };
  }, [id]);
  async function save(action, data, stay) {
    try {
      const result = await post(action, {
        id,
        revision: offer.order.revision,
        ...data,
      });
      await done?.(result);
      if (stay) {
        show("");
        await load();
      } else close();
    } catch (e) {
      // Someone else may have taken this time. Show what is free now.
      if (e.status === 409) await load({ day: "" });
      throw e;
    }
  }
  const row = offer?.order,
    booking = row?.booking,
    can = (a) => offer.actions.includes(a);
  const room = offer?.rooms.find((r) => r.id === (slot?.room || booking?.room));
  const picking = offer && can("book") && (!booking || view === "book");
  return (
    <Modal
      title={booking ? "Test booking" : "Offer a time"}
      close={close}
      className="bookTest"
    >
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!offer && !error && <p role="status">Checking free times…</p>}
      {offer && (
        <div className="stack">
          <header>
            <div>
              <h3>{row.name}</h3>
              <strong>{row.label}</strong>
              <small>
                Chart {row.chart} · Phone ending {row.phone}
                {row.ward && " · " + row.ward}
              </small>
              <small>
                {row.requestedBy} · {dateText(row.ordered)}
                {row.missed > 0 && " · Missed " + row.missed}
              </small>
            </div>
            {row.priority === "Urgent" && <b className="urgentTag">Urgent</b>}
          </header>
          {[row.site, row.side !== "Unspecified" && row.side, row.instructions]
            .filter(Boolean)
            .map((x) => (
              <small key={x}>{x}</small>
            ))}
          {booking && (
            <section className="spec stack">
              <strong>
                {slotDay(booking.start)}, {slotTime(booking.start)} ·{" "}
                {booking.resource}
              </strong>
              <small>
                {booking.arrived
                  ? "Arrived " + clock(booking.arrived)
                  : "Patient confirmed · booked by " + booking.by}
                {booking.token && " · Token " + booking.token}
              </small>
              {row.safety && (
                <small>
                  Safety ·{" "}
                  {Object.entries(row.safety.answers)
                    .map(([k, v]) => (room?.questions[k] || k) + " " + v)
                    .join(" · ")}
                  {row.safety.cleared &&
                    " · Cleared by " +
                      row.safety.cleared.doctor +
                      ": " +
                      row.safety.cleared.note}
                </small>
              )}
              {can("clear") && (
                <p className="notice">
                  A doctor must clear the safety answers before this test.
                </p>
              )}
              <div className="chips">
                {[
                  ["arrive", "Mark arrived"],
                  ["book", "Change time"],
                  ["safety", "Safety answers"],
                  ["clear", "Clear for test"],
                  ["missed", "Missed"],
                  ["free", "Cancel booking"],
                  ["refuse", "Refused"],
                ]
                  .filter(([a]) => can(a))
                  .map(([a, label]) => (
                    <Button
                      key={a}
                      primary={a === "arrive" || view === a}
                      aria-expanded={view === a}
                      disabled={busy}
                      onClick={() => show(view === a ? "" : a)}
                    >
                      {label}
                    </Button>
                  ))}
              </div>
            </section>
          )}
          {picking && (
            <>
              <p className="offerLine" role="status">
                {loading ? "Checking free times…" : headline(offer)}
              </p>
              {offer.rooms.length > 1 && (
                <Field
                  name="room"
                  label="Room"
                  value={filter.room || ""}
                  onChange={(e) => load({ room: e.target.value, day: "" })}
                  options={[
                    { value: "", label: "Any room" },
                    ...offer.rooms.map((r) => ({ value: r.id, label: r.name })),
                  ]}
                />
              )}
              <Days
                offer={offer}
                busy={loading}
                pick={(day) => load({ day })}
              />
              <Field
                name="from"
                label="Show days from"
                type="date"
                min={offer.today}
                value={offer.days[0].day}
                onChange={(e) =>
                  e.target.value && load({ from: e.target.value, day: "" })
                }
              />
              {offer.day && !offer.times.length && (
                <p>No free time on {slotDay(offer.day)}. Choose another day.</p>
              )}
              {!!offer.times.length && (
                <div className="timeGrid" role="group" aria-label="Free times">
                  {offer.times.map((t) => (
                    <button
                      type="button"
                      key={t.room + t.start}
                      disabled={loading}
                      aria-pressed={
                        slot?.start === t.start && slot?.room === t.room
                      }
                      onClick={() => choose(t)}
                    >
                      {slotTime(t.start)}
                      {offer.rooms.length > 1 && <small>{t.name}</small>}
                    </button>
                  ))}
                </div>
              )}
              {slot && (
                <Form
                  key={row.revision + (slot.room || "")}
                  label={booking ? "Move booking" : "Book this time"}
                  submit={(d) =>
                    save("book", {
                      room: slot.room,
                      start: slot.start,
                      confirmed: d.confirmed === "on",
                      reason: d.reason || "",
                      answers: collect(d, room?.questions),
                    })
                  }
                >
                  <p className="askLine">
                    Tell the patient: “
                    {slot.start === offer.earliest?.start
                      ? "Your earliest time is "
                      : "You can come on "}
                    {slotDay(slot.start)} at {slotTime(slot.start)}, in{" "}
                    {slot.name}. Would you like to confirm?”
                  </p>
                  {(room?.preparation || row.requirements) && (
                    <p>
                      Preparation ·{" "}
                      {[room?.preparation, row.requirements]
                        .filter(Boolean)
                        .join(" ")}
                    </p>
                  )}
                  <Safety
                    optional
                    questions={room?.questions}
                    saved={row.safety?.answers}
                  />
                  {booking && (
                    <Field
                      name="reason"
                      label="Reason for the change"
                      optional
                      maxLength={500}
                    />
                  )}
                  <Check name="confirmed">
                    The patient confirmed this time
                  </Check>
                </Form>
              )}
            </>
          )}
          {!booking && (
            <div className="chips">
              {can("later") && (
                <Button
                  aria-expanded={view === "later"}
                  onClick={() => show(view === "later" ? "" : "later")}
                >
                  Patient will decide later
                </Button>
              )}
              {can("refuse") && (
                <Button
                  aria-expanded={view === "refuse"}
                  onClick={() => show(view === "refuse" ? "" : "refuse")}
                >
                  Patient refuses the test
                </Button>
              )}
              {can("book") && urgentDesk && row.priority === "Urgent" && (
                <Button
                  aria-expanded={view === "fit"}
                  onClick={() => show(view === "fit" ? "" : "fit")}
                >
                  Fit in now
                </Button>
              )}
            </div>
          )}
          {view === "later" && (
            <Form
              label="Save call back"
              submit={(d) => save("later", { due: d.due, reason: d.reason })}
            >
              <Field
                name="due"
                label="Call the patient on"
                type="date"
                min={offer.today}
              />
              <Field name="reason" label="Note" optional maxLength={500} />
            </Form>
          )}
          {view === "fit" && (
            <Form
              label="Fit in now"
              submit={(d) =>
                save("book", {
                  fit: true,
                  room: d.room,
                  reason: d.reason,
                  confirmed: d.confirmed === "on",
                })
              }
            >
              <p>
                This passes the daily limit and may make booked patients wait.
              </p>
              <Field
                name="room"
                label="Room"
                options={offer.rooms.map((r) => ({
                  value: r.id,
                  label: r.name,
                }))}
              />
              <Field name="reason" label="Reason" maxLength={500} />
              <Check name="confirmed">The patient or family agreed</Check>
            </Form>
          )}
          {["missed", "free", "refuse"].includes(view) && (
            <Form
              key={view}
              label={
                {
                  missed: "Mark missed",
                  free: "Cancel booking",
                  refuse: "Tell the doctor",
                }[view]
              }
              submit={(d) => save(view, { reason: d.reason })}
            >
              <p>
                {
                  {
                    missed:
                      "The time is given up and the test goes back to the waiting list.",
                    free: "The time becomes free. The test stays on the waiting list.",
                    refuse:
                      "The order is not cancelled. The doctor who asked for it decides.",
                  }[view]
                }
              </p>
              <Field name="reason" label="Reason" multi maxLength={500} />
            </Form>
          )}
          {["arrive", "safety"].includes(view) && (
            <Form
              key={view}
              label={view === "arrive" ? "Mark arrived" : "Save answers"}
              submit={(d) =>
                save(view, { answers: collect(d, room?.questions) }, true)
              }
            >
              <Safety
                questions={room?.questions}
                saved={row.safety?.answers}
                optional={view === "arrive" && !!row.safety}
              />
            </Form>
          )}
          {view === "clear" && (
            <Form
              label="Clear for test"
              submit={(d) =>
                save("clear", { reason: d.reason, doctor: d.doctor }, true)
              }
            >
              {Object.keys(offer.team).length > 0 && (
                <Field
                  name="doctor"
                  label="Doctor who cleared it"
                  options={[
                    { value: "", label: "Choose a doctor" },
                    ...choices(offer.team),
                  ]}
                />
              )}
              <Field
                name="reason"
                label="What was checked"
                multi
                maxLength={500}
              />
            </Form>
          )}
        </div>
      )}
    </Modal>
  );
}
