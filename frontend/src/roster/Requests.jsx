import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { Button, Empty, Field, Form, Modal } from "../shared/UI";
import { dateText } from "../shared/api";
import { ask } from "./client";
import { LeaveRecord } from "./Leave";
import { dayCount, range, shortDay } from "./model";
import { Ask, Note, time, useLoaded } from "./Parts";

function Facts({ row, data }) {
  const { balance: b } = data;
  return (
    <>
      {b && (
        <p>
          {b.left === null
            ? `${b.name}: ${dayCount(b.used)} taken this year. No yearly number is set.`
            : `${b.name}: ${dayCount(b.left)} left of ${b.given}, before this request.`}
          {b.left !== null && b.left < row.days && (
            <b> This is more than what is left.</b>
          )}
        </p>
      )}
      {data.away?.length > 0 && (
        <p>Also away on some of these days: {data.away.join(", ")}.</p>
      )}
      {data.uncovered?.length > 0 && (
        <div className="attention spec">
          <p>
            These shifts would have too few people. After you approve, the team
            is asked to cover them.
          </p>
          <ul className="plainList">
            {data.uncovered.map((x) => (
              <li key={x.date + x.shift}>
                {shortDay(x.date)} · {x.name} {time(x)}
              </li>
            ))}
          </ul>
        </div>
      )}
      {data.waiting && (
        <p className="error">
          Patients are waiting for this doctor today. Finish or move them before
          you approve.
        </p>
      )}
      {data.bookings?.length > 0 && (
        <p className="error">
          Patients are booked on {data.bookings.map(shortDay).join(", ")}. Move
          or cancel those bookings before you approve.
        </p>
      )}
      {data.half && (
        <p>
          A half day does not close outpatient hours. Move the bookings that do
          not fit.
        </p>
      )}
      {data.problems?.length > 0 && (
        <div className="attention spec">
          <p>This goes over your limits:</p>
          <ul className="plainList">
            {data.problems.map((x, i) => (
              <li key={i}>
                <b>{x.name}</b> {x.text}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function Decide({ facility, row, person, close, save }) {
  const [data, error] = useLoaded("weigh", {
    facility,
    id: row.id,
    person: person?.id,
  });
  const cover = row.kind === "cover";
  const title = cover
    ? `Give this shift to ${person.name}`
    : row.kind === "swap"
      ? `${row.personName} and ${row.toName}`
      : `${row.personName} · ${row.leaveName}`;
  const answer = (ok) => async (d) => {
    if (cover) await save("cover-give", { id: row.id, person: person.id });
    else
      await save(row.kind === "swap" ? "swap-decide" : "leave-decide", {
        id: row.id,
        ok,
        note: d.note || "",
      });
    close();
  };
  const [no, refuse] = useState(false);
  return (
    <Modal title={title} close={close}>
      <div className="stack">
        {row.kind === "leave" ? (
          <p>
            <b>
              {range(row.from, row.through)}
              {row.half && `, ${row.half} half`}
            </b>{" "}
            · {dayCount(row.days)}
            {row.note && <small>{row.note}</small>}
          </p>
        ) : (
          <p>
            <b>
              {shortDay(row.date)} · {row.name} {time(row)}
            </b>
            {row.kind === "swap" && (
              <small>
                {row.toName} takes this shift from {row.personName}.
                {row.take &&
                  ` ${row.personName} takes ${row.take.name} on ${shortDay(row.take.date)}.`}
                {row.note && ` ${row.note}`}
              </small>
            )}
          </p>
        )}
        {error}
        {!data && !error && <p role="status">Checking the roster…</p>}
        {data && <Facts {...{ row, data }} />}
        {data && !no && (
          <Form
            label={cover ? "Give the shift" : "Approve"}
            submit={answer(true)}
          >
            {!cover && <Note />}
          </Form>
        )}
        {!cover && !no && <Button onClick={() => refuse(true)}>Refuse</Button>}
        {no && (
          <Form label="Refuse" submit={answer(false)}>
            <Note
              label={row.kind === "leave" ? "Why" : undefined}
              optional={row.kind !== "leave"}
            />
          </Form>
        )}
      </div>
    </Modal>
  );
}

export function Requests({ desk, post, again }) {
  const { facility, today } = desk;
  const [data, set] = useState(),
    [open, show] = useState(),
    [error, fail] = useState("");
  const load = () => {
    fail("");
    return ask("requests", { facility })
      .then(set)
      .catch((e) => fail(e.message));
  };
  useEffect(() => {
    load();
  }, [again]);
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  const save = async (...d) => {
    await post(...d);
    await load();
  };
  const ready = data.open.filter((x) => x.kind !== "swap" || x.accepted);
  const early = data.open.filter((x) => x.kind === "swap" && !x.accepted);
  return (
    <>
      {errorBox(error)}
      <section className="card stack">
        <h2>Waiting for you</h2>
        {!ready.length && <Empty>Nothing to answer.</Empty>}
        <div>
          {ready.map((x) => {
            const when =
              x.kind === "leave"
                ? range(x.from, x.through)
                : `${shortDay(x.date)} · ${x.name} ${time(x)}`;
            return (
              <div className="task" key={x.id}>
                <span>
                  <b>
                    {x.kind === "leave"
                      ? `${x.personName} · ${x.leaveName}`
                      : x.kind === "swap"
                        ? `${x.personName} and ${x.toName} want to swap`
                        : "A shift needs someone"}
                  </b>
                  <small>
                    {when}
                    {x.kind === "leave" && ` · ${dayCount(x.days)}`} ·{" "}
                    {x.teamName}
                  </small>
                  {x.kind === "leave" && x.note && <small>{x.note}</small>}
                  {x.kind === "cover" && (
                    <span className="chips offers">
                      {x.offers.map((p) => (
                        <Button
                          key={p.id}
                          onClick={() => show({ row: x, person: p })}
                        >
                          Give to {p.name}
                        </Button>
                      ))}
                      {!x.offers.length && (
                        <small>Nobody has offered yet.</small>
                      )}
                    </span>
                  )}
                </span>
                {x.kind === "cover" ? (
                  <Button
                    aria-label={"Close: " + when}
                    onClick={() => show({ close: x })}
                  >
                    Close
                  </Button>
                ) : (
                  <Button
                    primary
                    aria-label={`Open: ${x.personName}, ${when}`}
                    onClick={() => show({ row: x })}
                  >
                    Open
                  </Button>
                )}
              </div>
            );
          })}
        </div>
        {early.length > 0 && (
          <small>
            {early.length} more{" "}
            {early.length === 1 ? "swap waits" : "swaps wait"} for the
            colleague’s answer.
          </small>
        )}
      </section>
      <section className="card stack">
        <h2>Away in the next 30 days</h2>
        {data.away.length ? (
          <ul className="plainList">
            {data.away.map((x, i) => (
              <li key={i}>
                <b>{x.name}</b> {range(x.from, x.through)} · {x.text}
              </li>
            ))}
          </ul>
        ) : (
          <Empty>Nobody has approved leave.</Empty>
        )}
      </section>
      <section className="card stack">
        <h2>Leave of one person</h2>
        <p>
          See balances, record leave or change it. Useful for people without a
          login.
        </p>
        <Form
          label="Open"
          submit={(d) =>
            show({ person: data.people.find((p) => p.id === d.person) })
          }
        >
          <Field
            name="person"
            label="Person"
            options={[
              { value: "", label: "Choose" },
              ...data.people.map((p) => ({ value: p.id, label: p.name })),
            ]}
          />
        </Form>
      </section>
      {data.done.length > 0 && (
        <details className="card">
          <summary>Closed swaps and open shifts</summary>
          <ul className="plainList">
            {data.done.map((x) => (
              <li key={x.id}>
                <b>{x.state}</b> {shortDay(x.date)} · {x.name}
                {x.kind === "swap" && ` · ${x.personName} and ${x.toName}`}
                {x.by && ` · ${x.by}, ${dateText(x.closed)}`}
              </li>
            ))}
          </ul>
        </details>
      )}
      {open?.row && (
        <Decide
          facility={facility}
          row={open.row}
          person={open.person}
          close={() => show()}
          save={save}
        />
      )}
      {open?.close && (
        <Ask
          title="Close this request"
          text="The team no longer sees this shift. It stays short of people on the roster."
          label="Close the request"
          close={() => show()}
          go={() => save("cover-close", { id: open.close.id })}
        />
      )}
      {open?.person && !open.row && (
        <LeaveRecord
          facility={facility}
          person={open.person}
          today={today}
          close={() => show()}
          save={save}
        />
      )}
    </>
  );
}
