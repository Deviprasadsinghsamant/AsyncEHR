import { useState } from "react";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { dateText } from "../shared/api";
import { addDays, dayCount, range, signed } from "./model";
import { Note, useLoaded } from "./Parts";

const none = { value: "", label: "Choose" };
const options = (kinds) => [
  none,
  ...kinds.map((k) => ({ value: k.id, label: k.name })),
];

/** A request by the person, or leave that a lead writes down for someone. */
export function LeaveForm({ kinds, today, person, manage, close, save }) {
  const [from, start] = useState(""),
    [through, end] = useState(""),
    [half, part] = useState("");
  const one = !through || through === from;
  return (
    <Modal
      title={person ? "Record leave · " + person.name : "Ask for leave"}
      close={close}
    >
      <Form
        label={person ? "Record as approved" : "Send request"}
        submit={async (d) => {
          await save("leave-ask", {
            ...d,
            through: through || from,
            half: one ? half : "",
            person: person?.id,
            approve: d.approve === "on",
          });
          close();
        }}
      >
        <Field name="leave" label="Type of leave" options={options(kinds)} />
        <div className="grid">
          <Field
            name="from"
            type="date"
            label="First day"
            min={addDays(today, -62)}
            max={addDays(today, 365)}
            value={from}
            onChange={(e) => start(e.target.value)}
          />
          <Field
            name="through"
            type="date"
            label="Last day"
            optional
            min={from || addDays(today, -62)}
            max={addDays(today, 365)}
            value={through || from}
            onChange={(e) => end(e.target.value)}
          />
        </div>
        {one && (
          <Field
            name="half"
            label="How long"
            optional
            value={half}
            onChange={(e) => part(e.target.value)}
            options={[
              { value: "", label: "Whole day" },
              { value: "first", label: "First half" },
              { value: "second", label: "Second half" },
            ]}
          />
        )}
        <Note maxLength={200} />
        {manage && (
          <Check name="approve" required={false} defaultChecked>
            Approve it now
          </Check>
        )}
        <small>
          {person
            ? "Their shifts on these days are emptied, and the team is asked to cover them."
            : "Only your roster lead and manager can read the type and the note. Colleagues see that you are away."}
        </small>
      </Form>
    </Modal>
  );
}

const amount = (x) =>
  x.left === null
    ? `${dayCount(x.used)} taken`
    : `${dayCount(x.left)} left of ${x.given}`;

export const Balances = ({ rows }) => (
  <div className="totals">
    {rows
      .filter((x) => x.active || x.used)
      .map((x) => (
        <div key={x.id}>
          <small>{x.name}</small>
          <b>{x.left === null ? x.used : x.left}</b>
          <small>
            {amount(x)}
            {x.waiting > 0 && ` · ${x.waiting} waiting`}
          </small>
        </div>
      ))}
  </div>
);

function Change({ row, year, person, lead, close, save }) {
  const [stop, choose] = useState("");
  const long = row.state === "Approved" && lead && row.from < row.through;
  return (
    <Modal
      title={`${row.name} · ${range(row.from, row.through)}`}
      close={close}
    >
      <Form
        label={row.state === "Asked" ? "Withdraw this request" : "Cancel leave"}
        submit={async () => {
          await save("leave-cancel", {
            id: row.id,
            year,
            person,
            last: stop || undefined,
          });
          close();
        }}
      >
        {long && (
          <Field
            name="last"
            type="date"
            label="Last day of leave, if they came back early · optional"
            optional
            min={row.from}
            max={addDays(row.through, -1)}
            value={stop}
            onChange={(e) => choose(e.target.value)}
          />
        )}
        <p>
          {row.state === "Asked"
            ? "Your lead will no longer see it."
            : stop
              ? "The leave ends on that day. Planned shifts after it come back."
              : "The whole leave is taken back, and planned shifts return to the roster."}
        </p>
      </Form>
    </Modal>
  );
}

function Credit({ kinds, person, close, save }) {
  return (
    <Modal title="Change a balance" close={close}>
      <Form
        submit={async (d) => {
          await save("leave-credit", {
            person,
            leave: d.leave,
            days: Number(d.days),
            note: d.note,
          });
          close();
        }}
      >
        <Field name="leave" label="Type of leave" options={options(kinds)} />
        <Field
          name="days"
          label="Days to add. Use a minus sign to take days away"
          type="number"
          step="0.5"
          min="-366"
          max="366"
        />
        <Note
          label="Why"
          optional={false}
          placeholder="Opening balance, or worked on a holiday"
        />
      </Form>
    </Modal>
  );
}

/** One person's leave year, for that person and for their lead. */
export function LeaveRecord({ facility, person, today, close, save }) {
  const [year, pick] = useState();
  return (
    <Record
      key={year || "now"}
      {...{ facility, person, today, close, save, year, pick }}
    />
  );
}

function Record({ facility, person, today, close, save, year, pick }) {
  const [data, error, load] = useLoaded("leave", {
      facility,
      person: person?.id,
      year,
    }),
    [open, show] = useState();
  const after = async (...d) => {
    await save(...d);
    await load();
  };
  const years = data && [
    ...new Set([data.current + 1, data.current, data.current - 1, data.year]),
  ];
  return (
    <Modal title={person ? person.name : "My leave"} close={close}>
      <div className="stack">
        {error}
        {!data && !error && <p role="status">Loading…</p>}
        {data && (
          <>
            <Field
              name="year"
              label="Leave year"
              value={data.year}
              onChange={(e) => pick(Number(e.target.value))}
              options={years.map((n) => ({
                value: n,
                label: data.label.includes("–")
                  ? `${n}–${String((n + 1) % 100).padStart(2, "0")}`
                  : String(n),
              }))}
            />
            <Balances rows={data.balances} />
            {data.lead && data.year === data.current && (
              <div className="chips">
                <Button icon="plus" onClick={() => show({ give: true })}>
                  Record leave
                </Button>
                <Button onClick={() => show({ credit: true })}>
                  Change a balance
                </Button>
              </div>
            )}
            {!data.rows.length && <Empty>No leave in this year.</Empty>}
            <div>
              {data.rows.map((x) => (
                <div className="task" key={x.id}>
                  <span>
                    <b>{x.name}</b>
                    <small>
                      {range(x.from, x.through)}
                      {x.half && `, ${x.half} half`} · {dayCount(x.days)}
                    </small>
                    <small>
                      <span className="status">{x.state}</span>
                      {x.decided && ` by ${x.decided.by}`}
                      {x.decided?.note && ` · ${x.decided.note}`}
                    </small>
                    {x.note && <small>{x.note}</small>}
                  </span>
                  {x.can && (
                    <Button
                      aria-label={`Change ${x.name}, ${range(x.from, x.through)}`}
                      onClick={() => show({ row: x })}
                    >
                      Change
                    </Button>
                  )}
                </div>
              ))}
            </div>
            {data.credit.length > 0 && (
              <details>
                <summary>Changes to the balance</summary>
                {data.credit.map((x, i) => (
                  <p key={i}>
                    <b>
                      {x.name} {signed(x.days)}
                    </b>{" "}
                    {x.note} · {dateText(x.at)}, {x.by}
                  </p>
                ))}
              </details>
            )}
          </>
        )}
      </div>
      {open?.give && (
        <LeaveForm
          kinds={data.balances.filter((x) => x.active)}
          person={data}
          today={today}
          close={() => show()}
          save={after}
        />
      )}
      {open?.credit && (
        <Credit
          kinds={data.balances.filter((x) => x.active)}
          person={data.id}
          close={() => show()}
          save={after}
        />
      )}
      {open?.row && (
        <Change
          row={open.row}
          year={data.year}
          person={data.id}
          lead={data.lead}
          close={() => show()}
          save={after}
        />
      )}
    </Modal>
  );
}
