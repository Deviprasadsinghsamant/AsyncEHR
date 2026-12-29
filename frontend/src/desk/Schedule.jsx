import { useState } from "react";
import { clock } from "../shared/api";
import { Icon } from "../shared/Icon";
import { Button, Modal, Empty } from "../shared/UI";
import { shift } from "../analytics/dates";

const format = (day, options) =>
  new Date(day).toLocaleDateString("en-IN", {
    timeZone: "Asia/Kolkata",
    ...options,
  });
export function Week({ day, today, pick }) {
  const start = shift(day, -((new Date(day).getUTCDay() + 6) % 7));
  return (
    <div className="week">
      <header>
        <strong>{format(day, { month: "long", year: "numeric" })}</strong>
        <div className="row">
          <button
            aria-label="Previous week"
            onClick={() => pick(shift(day, -7))}
          >
            <Icon name="back" />
          </button>
          <button aria-label="Next week" onClick={() => pick(shift(day, 7))}>
            <Icon name="next" />
          </button>
        </div>
      </header>
      <div className="weekDays">
        {Array.from({ length: 7 }, (_, i) => {
          const d = shift(start, i);
          return (
            <button
              key={d}
              aria-label={format(d, { dateStyle: "full" })}
              aria-current={d === today ? "date" : undefined}
              aria-pressed={day === d}
              onClick={() => pick(d)}
            >
              <small>{format(d, { weekday: "short" }).slice(0, 2)}</small>
              {Number(d.slice(-2))}
            </button>
          );
        })}
      </div>
    </div>
  );
}
export function Schedule({
  appointments,
  day,
  today,
  pick,
  book,
  busy,
  command,
  compact,
  multi,
  readOnly,
}) {
  const [id, set] = useState("");
  const selected = appointments.find(
    (a) => a.id === id && a.status === "Scheduled",
  );
  const actions = (a) => (
    <>
      {day === today && (!multi || a.assignment) && (
        <Button
          primary
          disabled={busy}
          onClick={() => {
            set("");
            command("arrive", { id: a.id });
          }}
        >
          Check in
        </Button>
      )}
      <Button
        onClick={() => {
          set("");
          book(a);
        }}
      >
        Reschedule
      </Button>
      <Button
        disabled={busy}
        onClick={() => {
          if (confirm("Cancel the appointment for " + a.name + "?")) {
            set("");
            command("cancel", { id: a.id });
          }
        }}
      >
        Cancel appointment
      </Button>
    </>
  );
  return (
    <section className={"card schedule" + (compact ? " compact" : "")}>
      <header>
        <h2>{compact ? "Today’s schedule" : "Scheduled visits"}</h2>
        {compact ? (
          <button className="textAction" onClick={() => pick(day)}>
            View all <Icon name="next" />
          </button>
        ) : (
          <small>
            {appointments.filter((a) => a.status === "Scheduled").length}{" "}
            scheduled
          </small>
        )}
      </header>
      <Week {...{ day, today, pick }} />
      {!appointments.length && (
        <Empty>
          <Icon name="calendar" />
          <p>No appointments for this day</p>
          {!readOnly && (
            <Button onClick={() => book()}>Book appointment</Button>
          )}
        </Empty>
      )}
      {[...appointments]
        .sort((a, b) => a.time.localeCompare(b.time))
        .map((a) => (
          <article className="slotRow" data-status={a.status} key={a.id}>
            <time>{clock(a.time)}</time>
            <div className="slotInfo">
              <strong>{a.name}</strong>
              <small>
                {a.visit} · {a.duration} min
              </small>
              {multi && (
                <small>
                  {a.assignment
                    ? a.dentist + " · " + a.roomName
                    : "Needs assignment · reschedule to route"}
                </small>
              )}
              {!compact && <small>{a.phone}</small>}
              <span className="statusTag">{a.status}</span>
            </div>
            {!readOnly &&
              a.status === "Scheduled" &&
              (compact ? (
                <button
                  aria-label={"Manage appointment for " + a.name}
                  onClick={() => set(a.id)}
                >
                  <Icon name="more" />
                </button>
              ) : (
                <div className="row">{actions(a)}</div>
              ))}
          </article>
        ))}
      {selected && (
        <Modal title={selected.name} close={() => set("")}>
          <div className="stack">
            <p>
              {clock(selected.time)} · {selected.visit} · {selected.duration}{" "}
              min
            </p>
            <p>{selected.phone}</p>
            {actions(selected)}
          </div>
        </Modal>
      )}
    </section>
  );
}
