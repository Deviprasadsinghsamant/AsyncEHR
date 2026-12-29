import { useEffect, useState, useRef } from "react";
import { Duty, SlotFilters } from "./Duty";
import { act, dateText, portal, clock } from "../shared/api";
import { Button, Field, Form, Empty } from "../shared/UI";

export function Booking({ today, staff, write }) {
  const [filters, filter] = useState({}),
    [day, date] = useState(today),
    [schedule, set] = useState(),
    [error, fail] = useState(""),
    [busy, lock] = useState(false),
    [message, note] = useState("");
  const matches = (x) =>
    Object.entries(filters).every(([k, v]) => !v || x[k] === v);
  const seq = useRef(0);
  async function load() {
    const stamp = ++seq.current;
    try {
      const result = await act("availability", { day });
      if (stamp === seq.current) set(result);
    } catch (e) {
      if (stamp === seq.current) fail(e.message);
    }
  }
  useEffect(() => {
    set(null);
    fail("");
    note("");
    if (day) load();
    return () => {
      seq.current++;
    };
  }, [day]);
  async function save(data) {
    if (busy) return;
    lock(true);
    fail("");
    note("");
    try {
      if (portal) {
        await write("reserve", {
          day,
          ...data,
          revision: schedule.revision,
          directoryRevision: schedule.directoryRevision,
        });
        note(
          "Booked with " +
            data.dentist +
            " on " +
            dateText(day) +
            " at " +
            clock(data.time) +
            " IST.",
        );
      } else {
        await act("publish", {
          ...data,
          day,
          directoryRevision: schedule.directoryRevision,
          revision: schedule.revision,
        });
        note(
          data.withdraw
            ? "Time withdrawn. Any existing booking is unchanged."
            : "Published. Occupied times are hidden from patients.",
        );
      }
    } catch (e) {
      fail(e.message);
    } finally {
      await load();
      lock(false);
    }
  }
  return (
    <section className="card stack">
      <header>
        <h2>{portal ? "Book a consultation" : "Online availability"}</h2>
        <Button
          icon="refresh"
          disabled={busy}
          onClick={() => {
            fail("");
            load();
          }}
        >
          Refresh
        </Button>
      </header>
      <Field
        name="day"
        label="Visit date · IST"
        type="date"
        min={today}
        disabled={busy}
        value={day}
        onChange={(e) => {
          filter({});
          date(e.target.value);
        }}
      />
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {schedule?.day === day && (
        <>
          {!portal && (
            <Form
              label="Publish times"
              submit={(d) => save({ ...d, duration: +d.duration })}
            >
              {schedule.multi ? (
                <Duty
                  lanes={schedule.lanes}
                  revision={schedule.directoryRevision}
                />
              ) : (
                <Field
                  name="dentist"
                  label="Dentist name shown to patients"
                  defaultValue={staff.role === "Dentist" ? staff.name : ""}
                  maxLength={80}
                />
              )}
              <div className="grid">
                <Field name="time" label="First slot" type="time" step="900" />
                <Field name="end" label="Block ends" type="time" step="900" />
              </div>
              {!schedule.multi && (
                <Field
                  name="duration"
                  label="Visit length (minutes)"
                  options={[15, 30, 45, 60, 90]}
                  defaultValue={30}
                />
              )}
              <small>
                Publish each working block separately. Only open times can be
                booked online. Moving or cancelling a visit may reopen its
                published slot.
              </small>
            </Form>
          )}
          {portal && schedule.multi && schedule.slots.length > 0 && (
            <SlotFilters
              slots={schedule.slots}
              filters={filters}
              change={filter}
            />
          )}
          {portal &&
            schedule.slots.length > 0 &&
            !schedule.slots.some(matches) && (
              <Button onClick={() => filter({})}>
                No matching appointments · Reset filters
              </Button>
            )}
          {(portal ? schedule.slots.filter(matches) : schedule.published).map(
            (x) => (
              <article className="line" key={x.id || x.time}>
                <div className="grow">
                  <strong>{x.dentist}</strong>
                  {schedule.multi && (
                    <small>
                      {x.serviceName} · {x.facilityName} · {x.roomName}
                      {x.invalid && " · Changed duty, withdraw this slot"}
                    </small>
                  )}
                  <small>
                    {clock(x.time)} · {x.duration} min{" "}
                    {!portal &&
                      !schedule.slots.some((s) =>
                        schedule.multi ? s.id === x.id : s.time === x.time,
                      ) &&
                      " · Occupied or past"}
                  </small>
                </div>
                <Button
                  primary={portal}
                  disabled={busy}
                  onClick={() => {
                    if (portal) {
                      if (
                        confirm(
                          "Book " +
                            x.dentist +
                            " on " +
                            dateText(day) +
                            " at " +
                            clock(x.time) +
                            " IST?",
                        )
                      )
                        save(x);
                    } else save({ withdraw: x.id || x.time });
                  }}
                >
                  {portal ? "Book" : "Withdraw"}
                </Button>
              </article>
            ),
          )}
          {!(portal ? schedule.slots : schedule.published).length && (
            <Empty>
              {portal
                ? "No open times for this date. Try another day or send a visit request."
                : "No times published for this date."}
            </Empty>
          )}
        </>
      )}
    </section>
  );
}
