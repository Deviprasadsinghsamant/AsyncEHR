import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { ask } from "./client";
import { Balances, LeaveForm, LeaveRecord } from "./Leave";
import { calendar, plainDay, range, shortDay, takeable } from "./model";
import { Ask, Code, Note, time, WeekBar } from "./Parts";

function SwapForm({ data, day, shift, close, save }) {
  const [to, choose] = useState(""),
    [both, trade] = useState(false);
  const people = data.team.filter((p) => p.login);
  const other = people.find((p) => p.id === to);
  const back = takeable(other, data.today);
  return (
    <Modal title={`${shift.name} on ${shortDay(day)}`} close={close}>
      {people.length ? (
        <Form
          label="Ask"
          submit={async (d) => {
            const [date, id] = (d.take || "").split("|");
            await save("swap-ask", {
              date: day,
              shift: shift.id,
              to,
              take: both && d.take ? { date, shift: id } : null,
              note: d.note,
            });
            close();
          }}
        >
          <Field
            name="to"
            label="Who could take this shift"
            value={to}
            onChange={(e) => choose(e.target.value)}
            options={[
              { value: "", label: "Choose a colleague" },
              ...people.map((p) => ({
                value: p.id,
                label:
                  p.name +
                  (p.days[day]
                    ? ` · already on ${p.days[day].map((s) => s.name).join(", ")}`
                    : ""),
              })),
            ]}
          />
          {back.length > 0 && (
            <Check
              name="both"
              required={false}
              checked={both}
              onChange={(e) => trade(e.target.checked)}
            >
              I take one of their shifts in exchange
            </Check>
          )}
          {both && back.length > 0 && (
            <Field name="take" label="The shift I take" options={back} />
          )}
          <Note />
          <small>
            {data.approve
              ? "Your colleague answers first. Then your roster lead approves it."
              : "The roster changes as soon as your colleague says yes."}
          </small>
        </Form>
      ) : (
        <Empty>
          No colleague with a login is on your team’s roster in these two weeks.
          Ask your roster lead.
        </Empty>
      )}
    </Modal>
  );
}

function Duty({ data, save }) {
  const [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const { sign } = data;
  const now = data.days.find((d) => d.date === data.today);
  if (!sign) return null;
  const go = async () => {
    wait(true);
    fail("");
    try {
      await save(sign.signed ? "sign-out" : "sign-in");
    } catch (e) {
      fail(e.message);
    }
    wait(false);
  };
  const before = (sign.times || []).map((t) => `${t.start}–${t.end}`);
  return (
    <section className="card dutyNow">
      <div>
        <h2>
          {sign.signed
            ? `On duty since ${sign.since}`
            : now?.shifts.length
              ? `Today: ${now.shifts.map((s) => `${s.name} ${time(s)}`).join(", ")}`
              : now?.duty.length
                ? `Outpatients today ${now.duty.map((d) => `${d.opens}–${d.closes}`).join(", ")}`
                : "No shift planned today"}
        </h2>
        {before.length > 0 && <small>Earlier today: {before.join(", ")}</small>}
      </div>
      <Button primary={!sign.signed} disabled={busy} onClick={go}>
        {busy ? "Saving…" : sign.signed ? "Sign out" : "Sign in"}
      </Button>
      {errorBox(error)}
    </section>
  );
}

function Waiting({ data, save }) {
  const [open, show] = useState();
  const rows = data.open.filter((x) => x.kind !== "leave");
  const leave = data.open.filter((x) => x.kind === "leave");
  if (!rows.length && !leave.length) return null;
  const card = (x) => {
    const when = `${shortDay(x.date)} · ${x.name} ${time(x)}`;
    if (x.kind === "cover") {
      const offered = x.offers.some((o) => o.id === data.me);
      return (
        <div className="task" key={x.id}>
          <span>
            <b>Someone is needed</b>
            <small>{when}</small>
            {offered && (
              <small className="status">You offered to take it</small>
            )}
          </span>
          {x.person !== data.me && (
            <Button
              aria-label={
                (offered ? "Take back my offer for " : "I can take ") + when
              }
              onClick={() => show({ row: x, offered })}
            >
              {offered ? "Take back" : "I can take it"}
            </Button>
          )}
        </div>
      );
    }
    const mine = x.person === data.me;
    const back =
      x.take && `${shortDay(x.take.date)} · ${x.take.name} ${time(x.take)}`;
    return (
      <div className="task" key={x.id}>
        <span>
          <b>{mine ? `You asked ${x.toName}` : `${x.personName} asks you`}</b>
          <small>
            {mine ? "To take" : "Take their shift"}: {when}
          </small>
          {back && (
            <small>
              {mine ? "You take" : "They take yours"}: {back}
            </small>
          )}
          {x.note && <small>{x.note}</small>}
          {x.accepted && (
            <small className="status">Waiting for the roster lead</small>
          )}
        </span>
        {(mine || !x.accepted) && (
          <Button
            aria-label={(mine ? "Withdraw: " : "Answer: ") + when}
            onClick={() => show({ row: x, mine })}
          >
            {mine ? "Withdraw" : "Answer"}
          </Button>
        )}
      </div>
    );
  };
  return (
    <section className="card stack">
      <h2>Requests</h2>
      <div>
        {rows.map(card)}
        {leave.map((x) => (
          <div className="task" key={x.id}>
            <span>
              <b>{x.leaveName}</b>
              <small>{range(x.from, x.through)}</small>
              <small className="status">Waiting for the roster lead</small>
            </span>
          </div>
        ))}
      </div>
      {open?.row.kind === "cover" && (
        <Ask
          title={`${open.row.name} on ${shortDay(open.row.date)}`}
          text={
            open.offered
              ? "Your lead will no longer see your offer."
              : "Your roster lead sees your offer and decides. The shift is yours only after that."
          }
          label={open.offered ? "Take back my offer" : "Offer to take it"}
          close={() => show()}
          go={() => save("cover-offer", { id: open.row.id, ok: !open.offered })}
        />
      )}
      {open?.mine && (
        <Ask
          title="Withdraw this request"
          text={`${open.row.toName} will no longer be asked.`}
          label="Withdraw"
          close={() => show()}
          go={() => save("swap-cancel", { id: open.row.id })}
        />
      )}
      {open && open.row.kind === "swap" && !open.mine && (
        <Modal title={`Answer ${open.row.personName}`} close={() => show()}>
          <Form
            label="Send answer"
            submit={async (d) => {
              await save("swap-answer", {
                id: open.row.id,
                ok: d.answer === "yes",
                note: d.note,
              });
              show();
            }}
          >
            <p>
              You would work {shortDay(open.row.date)}, {open.row.name}{" "}
              {time(open.row)}.
              {open.row.take &&
                ` They would take your ${open.row.take.name} on ${shortDay(open.row.take.date)}.`}
            </p>
            <Field
              name="answer"
              label="Your answer"
              options={[
                { value: "", label: "Choose" },
                { value: "yes", label: "Yes, I agree" },
                { value: "no", label: "No" },
              ]}
            />
            <Note />
          </Form>
        </Modal>
      )}
    </section>
  );
}

function Day({ day, today, shifts, swap }) {
  const free = day.off ? "Day off" : "No shift planned";
  return (
    <div className="myDay" data-today={day.date === today || undefined}>
      <span>
        <b>{shortDay(day.date)}</b>
        {day.holiday && <small>{day.holiday}</small>}
      </span>
      <span>
        {day.leave && <span className="status">{day.leave}</span>}
        {!day.whole &&
          day.shifts.map((s) => (
            <span className="dutyShift" key={s.id}>
              <Code shift={s} />
              <span>
                {s.name}
                <small>{time(s)}</small>
              </span>
              {day.date >= today && (
                <Button
                  aria-label={`Swap: ${s.name}, ${shortDay(day.date)}`}
                  onClick={() => swap(day.date, s)}
                >
                  Swap
                </Button>
              )}
            </span>
          ))}
        {!day.whole && !day.shifts.length && !day.duty.length && (
          <small>{free}</small>
        )}
        {day.duty
          .filter((x) => !x.away)
          .map((x) => (
            <small key={x.opens}>
              Outpatients {x.opens}–{x.closes} · {x.room}
            </small>
          ))}
      </span>
    </div>
  );
}

function keep(name, text) {
  const url = URL.createObjectURL(
    new Blob([text], { type: "text/calendar;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function Mine({ desk, post, name, again }) {
  const { facility, today } = desk;
  const [week, go] = useState(today),
    [data, set] = useState(),
    [open, show] = useState(),
    [error, fail] = useState("");
  const load = (which = week) => {
    fail("");
    return ask("mine", { facility, week: which })
      .then(set)
      .catch((e) => fail(e.message));
  };
  useEffect(() => {
    load();
  }, [week, again]);
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  const save = async (...d) => {
    await post(...d);
    await load();
  };
  const all = new Map(data.days.flatMap((d) => d.shifts).map((s) => [s.id, s]));
  const shifts = [...all.values()].sort((a, b) =>
    a.starts.localeCompare(b.starts),
  );
  const planned = data.days.some((d) => d.shifts.length);
  return (
    <>
      {errorBox(error)}
      <Duty {...{ data, save }} />
      <Waiting {...{ data, save }} />
      <section className="card stack">
        <WeekBar days={data.days.map((d) => d.date)} change={go} />
        {!data.published.some(Boolean) && (
          <Empty>Your roster for these two weeks is not published yet.</Empty>
        )}
        <div className="myDays">
          {[0, 1].map(
            (n) =>
              (data.published[n] ||
                data.days
                  .slice(n * 7, n * 7 + 7)
                  .some((d) => d.duty.length || d.leave)) && (
                <div key={n}>
                  <h3>
                    Week of {plainDay(data.days[n * 7].date)}
                    {!data.published[n] && " · not published"}
                  </h3>
                  {data.days.slice(n * 7, n * 7 + 7).map((d) => (
                    <Day
                      key={d.date}
                      day={d}
                      today={today}
                      shifts={shifts}
                      swap={(date, shift) => show({ date, shift })}
                    />
                  ))}
                </div>
              ),
          )}
        </div>
        {planned && (
          <div>
            <Button
              icon="calendar"
              onClick={() =>
                keep(`duties-${data.week}.ics`, calendar(data.days, name))
              }
            >
              Add to my phone’s calendar
            </Button>
          </div>
        )}
      </section>
      <section className="card stack">
        <header>
          <h2>My leave</h2>
          <div className="chips">
            <Button icon="plus" primary onClick={() => show({ leave: true })}>
              Ask for leave
            </Button>
            <Button onClick={() => show({ record: true })}>All my leave</Button>
          </div>
        </header>
        <Balances rows={data.balances} />
      </section>
      {data.done.length > 0 && (
        <details className="card">
          <summary>Earlier swaps</summary>
          {data.done.map((x) => (
            <p key={x.id}>
              {shortDay(x.date)} · {x.name}: {x.personName} and {x.toName}.{" "}
              <b>{x.state}</b>
              {x.note && ` · ${x.note}`}
            </p>
          ))}
        </details>
      )}
      {open?.shift && (
        <SwapForm
          data={data}
          day={open.date}
          shift={open.shift}
          close={() => show()}
          save={save}
        />
      )}
      {open?.leave && (
        <LeaveForm
          kinds={data.kinds}
          today={today}
          manage={desk.rights.includes("manage")}
          close={() => show()}
          save={save}
        />
      )}
      {open?.record && (
        <LeaveRecord
          facility={facility}
          today={today}
          close={() => show()}
          save={save}
        />
      )}
    </>
  );
}
