import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { PrintDialog } from "../pharmacy/Sheets";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import { roleName } from "../shared/jobs";
import { ask } from "./client";
import {
  fullDays,
  hours,
  OFF,
  parts,
  plainDay,
  shortDay,
  staffed,
  tap,
  weekdays,
  weekText,
  words,
} from "./model";
import { Ask, Code, time, WeekBar } from "./Parts";

function Codes({ cell, shifts }) {
  if (cell === OFF) return <b className="shiftCode off">Off</b>;
  return parts(cell).map((k) => {
    const s = shifts.find((x) => x.id === k);
    return s ? (
      <Code key={k} shift={s} />
    ) : (
      <b className="shiftCode" key={k}>
        ?
      </b>
    );
  });
}

const Extra = ({ row, i }) => (
  <>
    {row.leave[i] && <small className="away">{row.leave[i]}</small>}
    {row.asked[i] && <small className="away">Asked for leave</small>}
    {row.duty[i].map((d) => (
      <small key={d.opens}>
        {d.away ? "No outpatients" : `OPD ${d.opens}–${d.closes}`}
      </small>
    ))}
  </>
);

/** The same table for staff, for the lead who plans, and on paper. */
function Grid({ data, rows, paint, paper }) {
  const faults = new Map();
  for (const x of data.problems || []) {
    const key = x.person + x.day;
    faults.set(key, [...(faults.get(key) || []), x.text]);
  }
  const open = (i) => paint && data.days[i] >= data.today;
  return (
    <div
      className="rosterScroll"
      ref={(box) => {
        // On a narrow screen, start at today instead of a day that is over.
        const now = box?.querySelector("thead [data-today]");
        if (now && !box.dataset.placed) {
          box.dataset.placed = "yes";
          const first = box.querySelector("thead th");
          box.scrollLeft = now.offsetLeft - first.offsetWidth;
        }
      }}
      {...(!paper && {
        tabIndex: 0,
        role: "region",
        "aria-label": "Roster of " + data.teamName,
      })}
    >
      <table className="rosterTable">
        <caption className="visuallyHidden">
          {data.teamName}, {weekText(data.days)}
        </caption>
        <thead>
          <tr>
            <th scope="col">Name</th>
            {data.days.map((d, i) => (
              <th
                scope="col"
                key={d}
                data-today={d === data.today || undefined}
                data-quiet={Boolean(data.holidays[d]) || undefined}
              >
                {weekdays[i]}
                <small>{plainDay(d)}</small>
                {data.holidays[d] && <small>{data.holidays[d]}</small>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} data-me={r.me || undefined}>
              <th scope="row">
                {r.name}
                <small>{roleName(r.post)}</small>
                {paint && <small>{hours(r.minutes)}</small>}
              </th>
              {r.cells.map((cell, i) => {
                const bad = faults.get(r.id + i);
                const inside = (
                  <>
                    <span>
                      {!cell && open(i) ? (
                        <i aria-hidden="true">·</i>
                      ) : (
                        <Codes cell={cell} shifts={data.shifts} />
                      )}
                    </span>
                    <Extra row={r} i={i} />
                  </>
                );
                return (
                  <td
                    key={i}
                    data-away={
                      (r.leave[i] && !r.leave[i].endsWith("half)")) || undefined
                    }
                    data-fault={Boolean(bad) || undefined}
                  >
                    {open(i) ? (
                      <button
                        type="button"
                        onClick={() => paint(r.id, i)}
                        title={bad?.join(" ")}
                        aria-label={`${r.name}, ${fullDays[i]}: ${words(cell, data.shifts)}${r.leave[i] ? ", " + r.leave[i] : ""}`}
                      >
                        {inside}
                      </button>
                    ) : (
                      <div>{inside}</div>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
        {data.need && !paper && (
          <tfoot>
            {data.shifts
              .filter((s) => data.need.some((n) => n[s.id]))
              .map((s) => (
                <tr key={s.id}>
                  <th scope="row">
                    <Code shift={s} /> staff
                  </th>
                  {data.need.map((n, i) => {
                    const have = staffed(rows, i, s.id);
                    return (
                      <td
                        key={i}
                        data-fault={have < (n[s.id] || 0) || undefined}
                      >
                        {n[s.id] || have ? `${have} of ${n[s.id] || 0}` : "–"}
                      </td>
                    );
                  })}
                </tr>
              ))}
          </tfoot>
        )}
      </table>
    </div>
  );
}

const Key = ({ shifts }) => (
  <p className="shiftKey">
    {shifts.map((s) => (
      <span key={s.id}>
        <Code shift={s} /> {s.name} {time(s)}
      </span>
    ))}
  </p>
);

function Paper({ data, name, draft }) {
  return (
    <article className="invoiceSheet rosterSheet">
      <header>
        <div>
          <h2>{name}</h2>
          <p>
            Duty roster, {data.teamName}, {weekText(data.days)}
          </p>
        </div>
        <p>
          {draft
            ? "Draft. Not published."
            : `Published ${dateText(data.published.at)} by ${data.published.by}`}
        </p>
      </header>
      <Grid data={{ ...data, problems: [] }} rows={data.rows} paper />
      <Key shifts={data.shifts} />
    </article>
  );
}

function CopyForm({ data, close, save }) {
  const [turn, set] = useState([]);
  const duty = data.shifts.filter((s) => !s.call && !s.old);
  return (
    <Modal title="Repeat this week" close={close}>
      <Form
        label="Copy"
        submit={async (d) => {
          await save("copy", {
            weeks: Number(d.weeks),
            replace: d.replace === "on",
            turn,
          });
          close();
        }}
      >
        <Field
          name="weeks"
          label="Copy to"
          options={[1, 2, 3, 4, 5, 6].map((n) => ({
            value: n,
            label: n === 1 ? "The next week" : `The next ${n} weeks`,
          }))}
        />
        {duty.length > 1 && (
          <fieldset className="pickList">
            <legend>Shifts that take turns · optional</legend>
            {duty.map((s) => (
              <Check
                key={s.id}
                name={"turn:" + s.id}
                required={false}
                checked={turn.includes(s.id)}
                onChange={(e) =>
                  set(
                    duty
                      .map((x) => x.id)
                      .filter((x) =>
                        x === s.id ? e.target.checked : turn.includes(x),
                      ),
                  )
                }
              >
                {s.name}
              </Check>
            ))}
            {turn.length > 1 && (
              <small>
                Each week, everyone moves on:{" "}
                {[...turn, turn[0]]
                  .map((k) => duty.find((s) => s.id === k).name)
                  .join(" → ")}
              </small>
            )}
          </fieldset>
        )}
        <Check name="replace" required={false}>
          Replace duties that are already planned in those weeks
        </Check>
        <small>The copies stay drafts until you publish each week.</small>
      </Form>
    </Modal>
  );
}

function Problems({ data, rows, post, dirty }) {
  const [open, show] = useState(),
    [asked, mark] = useState([]);
  const gaps = data.gaps.filter((g) => g.day >= data.today);
  if (!data.problems.length && !gaps.length) return null;
  const shift = (g) => data.shifts.find((s) => s.id === g.shift);
  const people = new Map();
  for (const x of data.problems)
    people.set(x.person, [...(people.get(x.person) || []), x]);
  return (
    <section className="card stack">
      <h2>Look at these first</h2>
      {dirty && <small>Save the draft to check your last changes.</small>}
      {people.size > 0 && (
        <ul className="plainList">
          {[...people.values()].map((list) => (
            <li
              key={list[0].person}
              data-clash={list[0].kind === "clash" || undefined}
            >
              <b>{list[0].name}</b> {list.map((x) => x.text).join(" ")}
            </li>
          ))}
        </ul>
      )}
      {gaps.length > 0 && (
        <div>
          {gaps.map((g) => {
            const key = g.day + g.shift;
            return (
              <div className="task" key={key}>
                <span>
                  <b>
                    {shift(g).name}, {shortDay(g.day)}
                  </b>
                  <small>
                    {g.have} of {g.need} people
                  </small>
                </span>
                {data.published && !data.changed && !dirty && (
                  <Button
                    disabled={asked.includes(key)}
                    aria-label={`Ask the team: ${shift(g).name}, ${shortDay(g.day)}`}
                    onClick={() => show(g)}
                  >
                    {asked.includes(key) ? "Asked" : "Ask the team"}
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      )}
      {open && (
        <Ask
          title={`${shift(open).name} on ${shortDay(open.day)}`}
          text={`Everyone in ${data.teamName} with a login sees this shift and can offer to take it. You choose who gets it.`}
          label="Ask the team"
          close={() => show()}
          go={async () => {
            await post("cover-open", {
              team: data.team,
              date: open.day,
              shift: open.shift,
              short: open.need - open.have,
            });
            mark([...asked, open.day + open.shift]);
          }}
        />
      )}
    </section>
  );
}

const count = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const openGaps = (data) => data.gaps.filter((g) => g.day >= data.today).length;
const filled = (data) => {
  const left = data ? openGaps(data) : 0;
  return left
    ? `Filled what your limits allow. ${count(left, "shift")} still ${left === 1 ? "needs" : "need"} someone.`
    : "Every shift is filled. Check it before you publish.";
};

export function Week({ desk, post, name, guard, again }) {
  const { facility, today } = desk;
  const [place, go] = useState({ week: today, team: "" }),
    [data, set] = useState(),
    [edits, edit] = useState({}),
    [brush, pick] = useState(""),
    [also, both] = useState(false),
    [open, show] = useState(""),
    [busy, wait] = useState(false),
    [told, tell] = useState(""),
    [error, fail] = useState("");
  const dirty = Object.keys(edits).length > 0;
  const load = async (to = place) => {
    fail("");
    try {
      const found = await ask("week", {
        facility,
        week: to.week,
        team: to.team || undefined,
      });
      set(found);
      edit({});
      return found;
    } catch (e) {
      fail(e.message);
    }
  };
  useEffect(() => {
    load();
  }, [place, again]);
  const send = async (action, more = {}, version = data.version) => {
    await post(action, { week: data.week, team: data.team, version, ...more });
  };
  const save = async () => {
    if (dirty) await send("cells", { rows: edits });
  };
  // Nothing typed here is lost when someone opens another week, team or tab.
  guard.current = { dirty, save };
  useEffect(() => {
    const stop = (e) => guard.current?.dirty && e.preventDefault();
    window.addEventListener("beforeunload", stop);
    return () => {
      guard.current = undefined;
      window.removeEventListener("beforeunload", stop);
    };
  }, []);
  const run = async (work, text) => {
    wait(true);
    fail("");
    tell("");
    try {
      await work();
      const found = await load();
      tell(typeof text === "string" ? text : text(found));
    } catch (e) {
      fail(e.message);
    }
    wait(false);
  };
  const move = async (to) => {
    try {
      await save();
      tell(dirty ? "Your draft was saved." : "");
      go({ ...place, team: data.team, ...to });
    } catch (e) {
      fail(e.message);
    }
  };
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  const rows = data.rows.map((r) => {
    const cells = edits[r.id];
    if (!cells) return r;
    const minutes = cells.reduce(
      (n, c, i) =>
        r.leave[i] && !r.leave[i].endsWith("half)")
          ? n
          : n +
            parts(c).reduce(
              (m, k) => m + (data.shifts.find((s) => s.id === k)?.minutes || 0),
              0,
            ),
      0,
    );
    return { ...r, cells, minutes };
  });
  const past = data.days[6] < today;
  const planning = data.lead && !past;
  const paint = (id, i) => {
    if (!brush) return fail("Choose a shift above first. Then tap the days.");
    fail("");
    tell("");
    const row = data.rows.find((r) => r.id === id);
    edit((now) => {
      const cells = [...(now[id] || row.cells)];
      cells[i] = brush === "clear" ? "" : tap(cells[i], brush, also);
      return { ...now, [id]: cells };
    });
  };
  const planned = rows.some((r) => r.cells.some(Boolean));
  const clash = data.problems?.some(
    (x) => x.kind === "clash" && data.days[x.day] >= today,
  );
  const state = !data.published
    ? planned
      ? "Draft. Staff cannot see it yet."
      : "Nothing planned yet."
    : data.changed || dirty
      ? "Published, with changes that staff cannot see yet."
      : `Published ${dateText(data.published.at)}, ${clock(data.published.at + ":00+05:30")}, by ${data.published.by}.`;
  return (
    <>
      <section className="card stack">
        <WeekBar days={data.days} change={(week) => move({ week })}>
          {data.teams.length > 1 && (
            <Field
              name="team"
              label="Team"
              value={data.team}
              onChange={(e) => move({ team: e.target.value })}
              options={data.teams.map((t) => ({ value: t.id, label: t.name }))}
            />
          )}
        </WeekBar>
        {errorBox(error)}
        {(data.lead || data.published) && (
          <p role="status" className="rosterState">
            {[told, state].filter(Boolean).join(" ")}
          </p>
        )}
        {planning && rows.length > 0 && (
          <div className="brushes" role="group" aria-label="What a tap adds">
            {data.shifts
              .filter((s) => !s.old)
              .map((s) => (
                <button
                  type="button"
                  key={s.id}
                  aria-pressed={brush === s.id}
                  onClick={() => pick(s.id)}
                >
                  <Code shift={s} />
                  <span>
                    {s.name}
                    <small>{time(s)}</small>
                  </span>
                </button>
              ))}
            <button
              type="button"
              aria-pressed={brush === OFF}
              onClick={() => pick(OFF)}
            >
              <b className="shiftCode off">Off</b>
              <span>Day off</span>
            </button>
            <button
              type="button"
              aria-pressed={brush === "clear"}
              onClick={() => pick("clear")}
            >
              <span>Clear</span>
            </button>
            <Check
              name="also"
              required={false}
              checked={also}
              onChange={(e) => both(e.target.checked)}
            >
              Add as a second shift
            </Check>
          </div>
        )}
        {rows.length ? (
          <>
            <Grid
              data={data}
              rows={rows}
              paint={planning ? paint : undefined}
            />
            {!planning && <Key shifts={data.shifts} />}
          </>
        ) : (
          <Empty>
            {data.lead
              ? "Nobody is in this team yet. A facility manager adds people in Settings."
              : "This week is not published yet."}
          </Empty>
        )}
        {rows.length > 0 && (
          <div className="sectionBar">
            {planning && (
              <>
                <Button
                  disabled={!dirty || busy}
                  onClick={() => run(save, "Draft saved.")}
                >
                  Save draft
                </Button>
                <Button
                  primary
                  disabled={
                    busy ||
                    !planned ||
                    !(dirty || data.changed || !data.published)
                  }
                  onClick={() =>
                    dirty
                      ? run(save, "Draft saved.").then(() => show("publish"))
                      : show("publish")
                  }
                >
                  Publish
                </Button>
                <Button
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      await save();
                      await send(
                        "fill",
                        { mode: "usual" },
                        data.version + (dirty ? 1 : 0),
                      );
                    }, "Empty days filled.")
                  }
                >
                  Fill usual shifts
                </Button>
                <Button
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      await save();
                      await send(
                        "fill",
                        { mode: "needed" },
                        data.version + (dirty ? 1 : 0),
                      );
                    }, filled)
                  }
                >
                  Fill open shifts for me
                </Button>
              </>
            )}
            {data.lead && planned && !dirty && (
              <Button disabled={busy} onClick={() => show("copy")}>
                Repeat this week
              </Button>
            )}
            {planning && (dirty || (data.published && data.changed)) && (
              <Button
                disabled={busy}
                onClick={() =>
                  dirty ? (edit({}), tell("Changes undone.")) : show("revert")
                }
              >
                Undo changes
              </Button>
            )}
            {!dirty && planned && (
              <Button onClick={() => show("print")}>Print</Button>
            )}
          </div>
        )}
      </section>
      {planning && rows.length > 0 && (
        <Problems {...{ data, rows, post: (a, d) => post(a, d), dirty }} />
      )}
      {data.log?.length > 0 && (
        <details className="card">
          <summary>Changes after this week was published</summary>
          <ul className="plainList">
            {data.log.map((x, i) => (
              <li key={i}>
                <b>
                  {x.name}, {shortDay(x.day)}
                </b>{" "}
                {x.was} → {x.now} · {x.by}, {dateText(x.at)}
              </li>
            ))}
          </ul>
        </details>
      )}
      {open === "publish" && (
        <Ask
          title={`Publish ${weekText(data.days)}`}
          text={
            clash
              ? "Some shifts overlap. Correct them first."
              : `Everyone in ${data.teamName} can see the week after this.`
          }
          label="Publish"
          close={() => show("")}
          go={async () => {
            await send("publish");
            await load();
            tell("");
          }}
        >
          {data.problems.length > 0 && (
            <p>
              Over one of your limits:{" "}
              <b>
                {count(
                  new Set(data.problems.map((x) => x.person)).size,
                  "person",
                  "people",
                )}
              </b>
            </p>
          )}
          {openGaps(data) > 0 && (
            <p>
              With too few people: <b>{count(openGaps(data), "shift")}</b>
            </p>
          )}
        </Ask>
      )}
      {open === "revert" && (
        <Ask
          title="Undo changes"
          text="The draft goes back to what staff can see now."
          label="Undo changes"
          close={() => show("")}
          go={async () => {
            await send("revert");
            await load();
            tell("Changes undone.");
          }}
        />
      )}
      {open === "copy" && (
        <CopyForm
          data={data}
          close={() => show("")}
          save={async (action, more) => {
            await send(action, more);
            tell("Copied. Open the next week to check and publish it.");
          }}
        />
      )}
      {open === "print" && (
        <PrintDialog title="Print the roster" close={() => show("")}>
          <Paper
            data={{ ...data, rows }}
            name={name}
            draft={!data.published || data.changed}
          />
        </PrintDialog>
      )}
    </>
  );
}

/** Who is here now. Useful to everyone who has to reach someone quickly. */
export function OnDuty({ facility, again }) {
  const [data, set] = useState(),
    [error, fail] = useState("");
  useEffect(() => {
    let live = true;
    ask("now", { facility })
      .then((d) => live && set(d))
      .catch((e) => live && fail(e.message));
    return () => (live = false);
  }, [again]);
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  return (
    <section className="card stack">
      <h2>On duty at {clock(data.at + ":00+05:30")}</h2>
      {data.people.length ? (
        <div className="onDuty">
          {data.people.map((x) => (
            <div key={x.id + x.call}>
              <b>{x.name}</b>
              <small>
                {[...new Set([roleName(x.post), x.team])]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
              <small>
                {x.call ? <b>On call</b> : x.shift} until {x.until}
              </small>
              {x.phone && <a href={"tel:" + x.phone}>{x.phone}</a>}
            </div>
          ))}
        </div>
      ) : (
        <Empty>Nobody is planned at this hour.</Empty>
      )}
    </section>
  );
}
