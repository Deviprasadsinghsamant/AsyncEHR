import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { dateText } from "../shared/api";
import { ask } from "./client";
import { addDays, hours, shortDay } from "./model";
import { Ask, Note } from "./Parts";

const wrong = ["Absent", "Late", "Left early", "No sign-out", "Not recorded"];

/** What was planned so far. A shift that is still running has no end yet. */
const soFar = (plan) => {
  const began = plan
    .filter((p) => p.began)
    .map((p) => ({ start: p.starts, end: p.over ? p.ends : "" }));
  return began.length ? began : [{ start: "", end: "" }];
};

function Correct({ row, day, close, save }) {
  const had = row.times.length > 0 || row.state === "Absent";
  const first = row.times.length ? row.times : soFar(row.plan);
  const [absent, away] = useState(row.state === "Absent"),
    [times, set] = useState(first);
  const change = (i, more) =>
    set(times.map((t, n) => (n === i ? { ...t, ...more } : t)));
  return (
    <Modal title={`${row.name} · ${shortDay(day)}`} close={close}>
      <Form
        submit={async (d) => {
          await save("mark", {
            person: row.id,
            date: day,
            absent,
            times: absent ? [] : times,
            note: d.note,
          });
          close();
        }}
      >
        {row.plan.length > 0 && (
          <p>
            Planned:{" "}
            {row.plan.map((p) => `${p.name} ${p.starts}–${p.ends}`).join(", ")}
          </p>
        )}
        <Check
          name="absent"
          required={false}
          checked={absent}
          onChange={(e) => away(e.target.checked)}
        >
          Did not come, and has no leave
        </Check>
        {!absent &&
          times.map((t, i) => (
            <div className="grid" key={i}>
              <Field
                name={"start" + i}
                type="time"
                label={i ? "Came back" : "Came"}
                value={t.start}
                onChange={(e) => change(i, { start: e.target.value })}
              />
              <Field
                name={"end" + i}
                type="time"
                label="Left"
                optional
                value={t.end}
                onChange={(e) => change(i, { end: e.target.value })}
              />
            </div>
          ))}
        {!absent && (
          <div className="chips">
            {times.length < 4 && times.at(-1).end && (
              <Button onClick={() => set([...times, { start: "", end: "" }])}>
                Came back later
              </Button>
            )}
            {times.length > 1 && (
              <Button onClick={() => set(times.slice(0, -1))}>
                Remove the last one
              </Button>
            )}
          </div>
        )}
        <small>
          If the time they left is earlier than the time they came, it counts as
          the next morning.
        </small>
        <Note
          label={had ? "Why you change it" : "Note · optional"}
          optional={!had}
        />
      </Form>
      {row.log.length > 0 && (
        <details>
          <summary>Earlier entries</summary>
          <ul className="plainList">
            {row.log.map((x, i) => (
              <li key={i}>
                <b>{x.was}</b> {x.note} · {x.by}, {dateText(x.at)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </Modal>
  );
}

const facts = (r) =>
  [
    r.times.map((t) => `${t.start}–${t.end || "now"}`).join(", "),
    r.worked > 0 && hours(r.worked),
    r.late > 0 && `${r.late} min late`,
    r.early > 0 && `left ${r.early} min early`,
    r.over > 0 && `${hours(r.over)} over the daily limit`,
    r.by && `recorded by ${r.by}`,
  ]
    .filter(Boolean)
    .join(" · ");

export function Attendance({ desk, post, again }) {
  const { facility, today } = desk;
  const [day, choose] = useState(today),
    [data, set] = useState(),
    [open, show] = useState(),
    [all, every] = useState(false),
    [error, fail] = useState("");
  const load = () => {
    fail("");
    return ask("day", { facility, date: day })
      .then(set)
      .catch((e) => fail(e.message));
  };
  useEffect(() => {
    if (day) load();
  }, [day, again]);
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  const save = async (...d) => {
    await post(...d);
    await load();
  };
  const shown = data.rows.filter(
    (r) => all || !["No duty", "Day off"].includes(r.state),
  );
  const teams = new Map();
  for (const r of shown) teams.set(r.team, [...(teams.get(r.team) || []), r]);
  const count = (...states) =>
    data.rows.filter((r) => states.includes(r.state)).length;
  return (
    <>
      <div className="dayBar">
        <Field
          name="date"
          type="date"
          label="Day"
          min={addDays(today, -62)}
          max={today}
          value={day}
          onChange={(e) => choose(e.target.value)}
        />
        <Check
          name="all"
          required={false}
          checked={all}
          onChange={(e) => every(e.target.checked)}
        >
          Show people without duty
        </Check>
      </div>
      {errorBox(error)}
      <section className="card stack">
        <div className="totals">
          <div>
            <small>Came</small>
            <b>
              {count(
                "On duty",
                "Present",
                "Late",
                "Left early",
                "Extra duty",
                "No sign-out",
              )}
            </b>
          </div>
          <div>
            <small>Late</small>
            <b>{data.rows.filter((r) => r.late).length}</b>
          </div>
          <div>
            <small>Absent</small>
            <b>{count("Absent")}</b>
          </div>
          <div>
            <small>Not recorded</small>
            <b>{count("Not recorded")}</b>
          </div>
          <div>
            <small>On leave</small>
            <b>{count("On leave")}</b>
          </div>
        </div>
        {!shown.length && <Empty>Nobody has duty on this day.</Empty>}
        {[...teams].map(([id, rows]) => (
          <div key={id}>
            <header>
              <h3>{rows[0].teamName}</h3>
              {rows.some(
                (r) => r.can && r.ended && r.state === "Not recorded",
              ) && (
                <Button
                  aria-label={`Everyone else came as planned: ${rows[0].teamName}`}
                  onClick={() => show({ team: id, name: rows[0].teamName })}
                >
                  Everyone else came as planned
                </Button>
              )}
            </header>
            {rows.map((r) => (
              <div className="task" key={r.id}>
                <span>
                  <b>{r.name}</b>{" "}
                  <span
                    className="status"
                    data-wrong={wrong.includes(r.state) || undefined}
                  >
                    {r.leave || r.state}
                  </span>
                  <small>
                    {r.plan
                      .map((p) => `${p.name} ${p.starts}–${p.ends}`)
                      .join(", ") || "No shift planned"}
                  </small>
                  {facts(r) && <small>{facts(r)}</small>}
                </span>
                {r.can && (
                  <Button
                    aria-label={`${r.times.length || r.state === "Absent" ? "Correct" : "Record"}: ${r.name}`}
                    onClick={() => show({ row: r })}
                  >
                    {r.times.length || r.state === "Absent"
                      ? "Correct"
                      : "Record"}
                  </Button>
                )}
              </div>
            ))}
          </div>
        ))}
        <small>
          Nobody is marked absent automatically. The app does not check where
          someone was when they signed in.
        </small>
      </section>
      {open?.row && (
        <Correct row={open.row} day={day} close={() => show()} save={save} />
      )}
      {open?.team && (
        <Ask
          title={open.name}
          text="Everyone with a finished shift and no entry is recorded with the planned times. Record people who were absent or late first."
          label="Record them"
          close={() => show()}
          go={() => save("mark-all", { date: day, team: open.team })}
        />
      )}
    </>
  );
}
