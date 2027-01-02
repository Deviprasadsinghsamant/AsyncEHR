import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { dateText } from "../shared/api";
import { roleName } from "../shared/jobs";
import { ask } from "./client";
import { dayCount, fullDays, hours, toMinutes, weekdays } from "./model";
import { Code, time } from "./Parts";
import { Person, AddPeople, Lead } from "./People";

const about = {
  "Three shifts": "Morning, evening and night, eight hours each.",
  "Two sittings": "A morning and an evening sitting, with a break between.",
  "One day shift": "Everyone works one shift in the day.",
};

function Start({ data, save }) {
  return (
    <section className="card stack">
      <h2>Set up the roster</h2>
      <p>
        Use this when several people share the work. It plans shifts, leave and
        attendance. If you work alone, you can leave this page as it is.
      </p>
      <Form
        label="Set up"
        submit={(d) =>
          save("start", {
            starter: d.starter,
            everyone: d.everyone === "on",
          })
        }
      >
        <fieldset className="pickList">
          <legend>How your clinic works</legend>
          {data.starters.map((s, i) => (
            <label className="check" key={s}>
              <input
                type="radio"
                name="starter"
                value={s}
                required
                defaultChecked={!i}
              />
              <span>
                <b>{s}</b>
                <small>{about[s]}</small>
              </span>
            </label>
          ))}
        </fieldset>
        <Check name="everyone" required={false} defaultChecked={data.alone}>
          Add everyone who has a login, in teams by role
        </Check>
        <small>You can change all of this afterwards.</small>
      </Form>
    </section>
  );
}

function Shift({ row, close, save }) {
  const [call, set] = useState(row?.call || false);
  return (
    <Modal title={row ? row.name : "Add a shift"} close={close}>
      <Form
        submit={async (d) => {
          await save("shift", {
            id: row?.id,
            name: d.name,
            code: d.code,
            starts: d.starts,
            ends: d.ends,
            rest: call ? 0 : Number(d.rest),
            call,
            retire: d.retire === "on",
          });
          close();
        }}
      >
        <div className="grid">
          <Field
            name="name"
            label="Name"
            maxLength={60}
            defaultValue={row?.name}
          />
          <Field
            name="code"
            label="Short name, up to 3 letters"
            maxLength={3}
            autoComplete="off"
            defaultValue={row?.code}
          />
          <Field
            name="starts"
            type="time"
            label="Starts"
            defaultValue={row?.starts}
          />
          <Field
            name="ends"
            type="time"
            label="Ends"
            defaultValue={row?.ends}
          />
        </div>
        <Check
          name="call"
          required={false}
          checked={call}
          onChange={(e) => set(e.target.checked)}
        >
          On call: the person waits at home and is called when needed
        </Check>
        {!call && (
          <Field
            name="rest"
            type="number"
            label="Unpaid break, in minutes"
            min="0"
            max="240"
            defaultValue={row?.rest ?? 30}
          />
        )}
        {row && (
          <Check name="retire" required={false} defaultChecked={!row.active}>
            No longer used
          </Check>
        )}
        <small>
          A shift that ends earlier than it starts ends on the next morning.
          {row &&
            " Published weeks keep the old times until you publish them again."}
        </small>
      </Form>
    </Modal>
  );
}

function Team({ row, shifts, quiet, close, save }) {
  const active = shifts.filter((s) => s.active);
  const read = (form, group) =>
    Object.fromEntries(
      active.map((s) => [s.id, Number(form.get(group + s.id) || 0)]),
    );
  const rows = (group, label) => (
    <fieldset className="countList">
      <legend>{label}</legend>
      {active.map((s) => (
        <Field
          key={s.id}
          name={group + s.id}
          type="number"
          min="0"
          max="99"
          label={s.name}
          defaultValue={row?.[group][s.id] || 0}
        />
      ))}
    </fieldset>
  );
  return (
    <Modal title={row ? row.name : "Add a team"} close={close}>
      <Form
        submit={async (d, form) => {
          await save("team", {
            id: row?.id,
            name: d.name,
            need: read(form, "need"),
            needOff: read(form, "needOff"),
            retire: d.retire === "on",
          });
          close();
        }}
      >
        <Field
          name="name"
          label="Name"
          maxLength={60}
          defaultValue={row?.name}
        />
        {rows("need", "People needed on usual days")}
        {rows(
          "needOff",
          "People needed on holidays" +
            (quiet.length
              ? " and " + quiet.map((i) => fullDays[i]).join(", ")
              : ""),
        )}
        <small>
          Leave 0 when it does not matter. The roster warns you about shifts
          with fewer people.
        </small>
        {row && (
          <Check name="retire" required={false} defaultChecked={!row.active}>
            No longer used
          </Check>
        )}
      </Form>
    </Modal>
  );
}

function Kind({ row, close, save }) {
  return (
    <Modal title={row ? row.name : "Add a type of leave"} close={close}>
      <Form
        submit={async (d) => {
          await save("kind", {
            id: row?.id,
            name: d.name,
            days: d.days === "" ? null : Number(d.days),
            paid: d.paid === "on",
            retire: d.retire === "on",
          });
          close();
        }}
      >
        <Field
          name="name"
          label="Name"
          maxLength={60}
          defaultValue={row?.name}
        />
        <Field
          name="days"
          type="number"
          min="0"
          max="366"
          optional
          label="Days each year · leave empty to only count what is taken"
          defaultValue={row?.days ?? ""}
        />
        <Check name="paid" required={false} defaultChecked={row?.paid ?? true}>
          Paid leave
        </Check>
        {row && (
          <Check name="retire" required={false} defaultChecked={!row.active}>
            No longer used
          </Check>
        )}
      </Form>
    </Modal>
  );
}

function Holiday({ today, close, save }) {
  return (
    <Modal title="Add a holiday" close={close}>
      <Form
        submit={async (d) => {
          await save("holiday", d);
          close();
        }}
      >
        <Field name="date" type="date" label="Date" min={today} />
        <Field name="name" label="Name" maxLength={60} />
      </Form>
    </Modal>
  );
}

function Limits({ rules, close, save }) {
  const [quiet, set] = useState(rules.quiet);
  const check = (name, label, value) => (
    <Check name={name} required={false} defaultChecked={value}>
      {label}
    </Check>
  );
  const number = (name, label, value, more) => (
    <Field
      name={name}
      type="number"
      label={label}
      defaultValue={value}
      {...more}
    />
  );
  const half = { step: "0.5", min: "1" };
  return (
    <Modal title="Limits and rules" close={close}>
      <Form
        submit={async (d) => {
          await save("limits", {
            day: toMinutes(d.day),
            week: toMinutes(d.week),
            gap: toMinutes(d.gap),
            row: Number(d.row),
            nights: Number(d.nights),
            grace: Number(d.grace),
            year: Number(d.year),
            quiet,
            sign: d.sign === "on",
            approve: d.approve === "on",
            inside: d.inside === "on",
          });
          close();
        }}
      >
        <p>
          The roster warns when a plan goes over these. India’s 2020 labour code
          sets 8 hours a day and 6 days in a row. It also asks for consent for
          overtime, and for women who work between 7 pm and 6 am. Your state can
          have its own rules. Ask your accountant or labour adviser.
        </p>
        <div className="grid">
          {number("day", "Hours in a day", rules.day / 60, {
            ...half,
            max: "24",
          })}
          {number("week", "Hours in a week", rules.week / 60, {
            ...half,
            max: "168",
          })}
          {number("row", "Days in a row", rules.row, { min: 1, max: 7 })}
          {number("nights", "Nights in a row", rules.nights, {
            min: 1,
            max: 7,
          })}
          {number("gap", "Hours between two shifts", rules.gap / 60, {
            step: "0.5",
            min: "0",
            max: "24",
          })}
          {number(
            "grace",
            "Minutes before someone counts as late",
            rules.grace,
            {
              min: 0,
              max: 120,
            },
          )}
        </div>
        <fieldset className="weekPick">
          <legend>Days with fewer staff</legend>
          {weekdays.map((w, i) => (
            <label className="check" key={w}>
              <input
                type="checkbox"
                checked={quiet.includes(i)}
                onChange={(e) =>
                  set(
                    e.target.checked
                      ? [...quiet, i]
                      : quiet.filter((x) => x !== i),
                  )
                }
              />
              {w}
            </label>
          ))}
        </fieldset>
        <Field
          name="year"
          label="Leave year starts in"
          defaultValue={rules.year}
          options={[
            { value: 1, label: "January" },
            { value: 4, label: "April" },
          ]}
        />
        {check("sign", "Staff sign in and out themselves", rules.sign)}
        {check("approve", "A lead approves every swap", rules.approve)}
        {check(
          "inside",
          "Days off and holidays inside a leave also use up leave",
          rules.inside,
        )}
      </Form>
    </Modal>
  );
}

function Part({ title, text, add, children }) {
  return (
    <section className="card stack">
      <header>
        <h2>{title}</h2>
        {add}
      </header>
      {text && <p>{text}</p>}
      {children}
    </section>
  );
}

const Row = ({ title, text, label, open, more }) => (
  <div className="task">
    <span>
      <b>{title}</b>
      {text && <small>{text}</small>}
      {more}
    </span>
    <Button aria-label={label} onClick={open}>
      Change
    </Button>
  </div>
);

export function Settings({ desk, post, refresh }) {
  const { facility, today } = desk;
  const [data, set] = useState(),
    [open, show] = useState(),
    [old, all] = useState(false),
    [error, fail] = useState("");
  const load = () => {
    fail("");
    return ask("settings", { facility })
      .then(set)
      .catch((e) => fail(e.message));
  };
  useEffect(() => {
    load();
  }, []);
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  const save = async (action, d) => {
    await post(action, { ...d, version: data.version });
    await load();
    await refresh();
  };
  if (!data.version) return <Start {...{ data, save }} />;
  const close = () => show();
  const live = (rows) => rows.filter((x) => old || x.active);
  const shifts = data.shifts.filter((s) => s.active);
  const teams = data.teams.filter((t) => t.active);
  const name = (rows, id) => rows.find((x) => x.id === id)?.name || "";
  const add = (kind, text) => (
    <Button icon="plus" onClick={() => show({ kind })}>
      {text}
    </Button>
  );
  const need = (t) => {
    const say = (group) =>
      shifts
        .filter((s) => t[group][s.id])
        .map((s) => `${t[group][s.id]} ${s.name}`)
        .join(", ");
    return say("need") ? "Needs " + say("need") : "No minimum set";
  };
  const about = (p) =>
    [
      roleName(p.post),
      name(data.teams, p.team),
      p.usual && "usually " + name(data.shifts, p.usual),
      p.off.length && "off on " + p.off.map((i) => weekdays[i]).join(", "),
      !p.evenings && "no duty from 7 pm to 6 am",
      !p.login && "no login",
    ]
      .filter(Boolean)
      .join(" · ");
  const shared = { data, shifts, teams, today, close, save };
  return (
    <>
      {errorBox(error)}
      <Part
        title="People"
        text="Everyone who works here, with or without a login."
        add={add("people", "Add people")}
      >
        <div>
          {live(data.people).map((p) => (
            <Row
              key={p.id}
              title={p.name + (p.active ? "" : " · left")}
              text={about(p)}
              label={"Change " + p.name}
              open={() => show({ kind: "person", row: p })}
            />
          ))}
        </div>
      </Part>
      <Part title="Shifts" add={add("shift", "Add a shift")}>
        <div>
          {live(data.shifts).map((s) => (
            <Row
              key={s.id}
              title={s.name + (s.active ? "" : " · no longer used")}
              text={`${time(s)}${s.call ? " · on call" : s.rest ? ` · ${s.rest} min break` : ""}`}
              more={<Code shift={s} />}
              label={"Change " + s.name}
              open={() => show({ kind: "shift", row: s })}
            />
          ))}
        </div>
      </Part>
      <Part title="Teams" add={add("team", "Add a team")}>
        <div>
          {live(data.teams).map((t) => (
            <Row
              key={t.id}
              title={t.name + (t.active ? "" : " · no longer used")}
              text={need(t)}
              label={"Change " + t.name}
              open={() => show({ kind: "team", row: t })}
            />
          ))}
        </div>
      </Part>
      <Part
        title="Roster leads"
        text="A lead plans the roster, answers requests and records attendance for their teams. Facility managers can already do this."
        add={add("lead", "Add a lead")}
      >
        {data.leads.length ? (
          <div>
            {data.leads.map((x) => (
              <Row
                key={x.id}
                title={x.name}
                text={`${x.teams.length ? x.teams.map((t) => name(data.teams, t)).join(", ") : "All teams"} · until ${dateText(x.through)}`}
                label={"Change " + x.name + " as lead"}
                open={() => show({ kind: "lead", row: x })}
              />
            ))}
          </div>
        ) : (
          <Empty>Only facility managers plan the roster.</Empty>
        )}
      </Part>
      <Part
        title="Types of leave"
        text="Enter the days your clinic gives. The 2020 labour code gives one day for every 20 days worked, after 180 days of work in a year."
        add={add("kind", "Add a type")}
      >
        <div>
          {live(data.kinds).map((k) => (
            <Row
              key={k.id}
              title={k.name + (k.active ? "" : " · no longer used")}
              text={`${k.days === null ? "No yearly number" : dayCount(k.days) + " a year"} · ${k.paid ? "paid" : "unpaid"}`}
              label={"Change " + k.name}
              open={() => show({ kind: "kind", row: k })}
            />
          ))}
        </div>
      </Part>
      <Part title="Holidays" add={add("holiday", "Add a holiday")}>
        {data.holidays.length ? (
          <ul className="plainList">
            {data.holidays.map((h) => (
              <li key={h.date}>
                <b>{dateText(h.date)}</b> {h.name}{" "}
                <Button
                  aria-label={`Remove ${h.name}, ${dateText(h.date)}`}
                  icon="close"
                  onClick={() =>
                    save("holiday", { date: h.date, remove: true }).catch((e) =>
                      fail(e.message),
                    )
                  }
                />
              </li>
            ))}
          </ul>
        ) : (
          <Empty>No holidays yet.</Empty>
        )}
      </Part>
      <Part
        title="Limits and rules"
        add={
          <Button onClick={() => show({ kind: "limits" })}>
            Change limits
          </Button>
        }
      >
        <p>
          {hours(data.rules.day)} a day, {hours(data.rules.week)} a week,{" "}
          {data.rules.row} days in a row, {data.rules.nights} nights in a row
          and {hours(data.rules.gap)} between shifts.{" "}
          {data.rules.sign
            ? "Staff sign in and out themselves."
            : "Leads record attendance."}
        </p>
      </Part>
      <Check
        name="old"
        required={false}
        checked={old}
        onChange={(e) => all(e.target.checked)}
      >
        Show people, shifts and teams that are no longer used
      </Check>
      {open?.kind === "people" && <AddPeople {...shared} />}
      {open?.kind === "person" && <Person {...shared} row={open.row} />}
      {open?.kind === "lead" && <Lead {...shared} row={open.row} />}
      {open?.kind === "shift" && <Shift row={open.row} {...{ close, save }} />}
      {open?.kind === "team" && (
        <Team
          row={open.row}
          shifts={data.shifts}
          quiet={data.rules.quiet}
          {...{ close, save }}
        />
      )}
      {open?.kind === "kind" && <Kind row={open.row} {...{ close, save }} />}
      {open?.kind === "holiday" && <Holiday {...{ today, close, save }} />}
      {open?.kind === "limits" && (
        <Limits rules={data.rules} {...{ close, save }} />
      )}
    </>
  );
}
