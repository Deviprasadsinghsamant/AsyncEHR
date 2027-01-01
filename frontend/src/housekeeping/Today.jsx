import { useState } from "react";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import { toCheck, toRecord } from "./model";
import { Note, Worker } from "./Parts";

const ids = (rows) => rows.map((s) => ({ area: s.area.id, slot: s.slot }));

function Picker({ title, hint, rows, state, label, submit, children, other }) {
  const [picked, pick] = useState([]);
  const known = picked.filter((k) => rows.some((s) => s.key === k));
  return (
    <section className="card stack">
      <header>
        <h2>{title}</h2>
        {rows.length > 1 && (
          <Button
            onClick={() =>
              pick(known.length === rows.length ? [] : rows.map((s) => s.key))
            }
          >
            {known.length === rows.length ? "Clear all" : "Choose all"}
          </Button>
        )}
      </header>
      {hint && <p>{hint}</p>}
      <Form
        label={known.length ? `${label} · ${known.length}` : ""}
        submit={async (d) => {
          await submit(
            rows.filter((s) => known.includes(s.key)),
            d,
          );
          pick([]);
        }}
      >
        <div className="roundList">
          {rows.map((s) => (
            <div key={s.key}>
              <Check
                name="round"
                required={false}
                checked={known.includes(s.key)}
                onChange={() =>
                  pick(
                    known.includes(s.key)
                      ? known.filter((k) => k !== s.key)
                      : [...known, s.key],
                  )
                }
              >
                <span>
                  <b>{s.area.name}</b>
                  <small>{state(s)}</small>
                </span>
              </Check>
              {other(s)}
            </div>
          ))}
        </div>
        {known.length > 0 && children}
      </Form>
    </section>
  );
}

function Partly({ s, desk, day, close, save }) {
  return (
    <Modal title={`${s.area.name} · ${s.slot}`} close={close}>
      <Form
        label="Record this round"
        submit={async (d, form) => {
          const done = form.getAll("step");
          await save("round", {
            day,
            rounds: ids([s]),
            worker: d.worker || "",
            note: d.note,
            missed: s.area.steps.filter((x) => !done.includes(x)),
          });
          close();
        }}
      >
        <p>Untick what was not done and say why.</p>
        {s.area.steps.map((x) => (
          <Check key={x} name="step" value={x} required={false} defaultChecked>
            {x}
          </Check>
        ))}
        <Worker workers={desk.workers} />
        <Note label="Why something was left out" />
      </Form>
    </Modal>
  );
}

function SendBack({ s, day, close, save }) {
  return (
    <Modal title={`Send back ${s.area.name}`} close={close}>
      <Form
        label="Ask to clean again"
        submit={async (d) => {
          await save("check", {
            day,
            rounds: ids([s]),
            ok: false,
            note: d.note,
          });
          close();
        }}
      >
        <p>This adds an urgent request to the list.</p>
        <Note label="What is not clean" optional={false} />
      </Form>
    </Modal>
  );
}

function Entry({ s, desk, day, close, save }) {
  const e = s.entry;
  const mayUndo =
    !e.check &&
    (desk.rights.includes("lead") || (e.mine && desk.rights.includes("work")));
  return (
    <Modal title={`${s.area.name} · ${s.slot}`} close={close}>
      <div className="stack">
        <p>
          <b>{s.state}</b> · cleaned by {e.worker}, recorded by {e.by} on{" "}
          {dateText(e.at)} at {clock(e.at)}
        </p>
        {e.missed.length > 0 && <p>Left out: {e.missed.join(", ")}</p>}
        {e.note && <p>{e.note}</p>}
        <p>
          {e.check
            ? `${e.check.ok ? "Checked and clean" : "Sent back"} · ${e.check.by}, ${clock(e.check.at)}`
            : "Not checked yet"}
        </p>
        {e.check?.note && <p>{e.check.note}</p>}
        {mayUndo && (
          <details>
            <summary>Recorded by mistake?</summary>
            <Form
              label="Take this round back"
              submit={async (d) => {
                await save("undo", { day, rounds: ids([s]), note: d.note });
                close();
              }}
            >
              <Note label="What went wrong" optional={false} />
            </Form>
          </details>
        )}
      </div>
    </Modal>
  );
}

function Beds({ rows, desk, save }) {
  const [bed, open] = useState();
  return (
    <section className="card stack">
      <h2>Beds to clean</h2>
      {rows.map((b) => (
        <article className="task" key={b.id}>
          <div>
            <b>{b.name}</b>
            <small>
              {b.cleaned
                ? `Cleaned by ${b.cleaned.by} at ${clock(b.cleaned.at)} · a nurse must confirm it`
                : `Waiting since ${dateText(b.since)}, ${clock(b.since)}`}
            </small>
            {b.again && (
              <small className="danger">A nurse sent it back: {b.again}</small>
            )}
            {b.isolation && !b.cleaned && (
              <small className="danger">
                Clean after isolation. Follow your infection control steps.
              </small>
            )}
          </div>
          {!b.cleaned && (
            <Button
              primary
              aria-label={`${b.name} is cleaned`}
              onClick={() => open(b)}
            >
              Cleaned
            </Button>
          )}
        </article>
      ))}
      {bed && (
        <Modal title={bed.name} close={() => open()}>
          <Form
            label="Mark as cleaned"
            submit={async (d) => {
              await save("bed", {
                id: bed.id,
                ward: bed.ward,
                version: bed.version,
                worker: d.worker || "",
                note: d.note,
              });
              open();
            }}
          >
            <Worker workers={desk.workers} />
            <Note />
          </Form>
        </Modal>
      )}
    </section>
  );
}

function Tasks({ rows, desk, save }) {
  const [open, show] = useState();
  const lead = desk.rights.includes("lead");
  const close = () => show();
  const x = open?.row;
  return (
    <section className="card stack">
      <header>
        <h2>Regular jobs</h2>
        {lead && (
          <Button onClick={() => show({ edit: true })}>Add a job</Button>
        )}
      </header>
      {!rows.length && (
        <p>
          Add jobs that come back, such as pest control or washing curtains.
        </p>
      )}
      {rows.map((t) => (
        <article className="task" key={t.id}>
          <div>
            <b>{t.name}</b>
            <small className={t.next <= desk.today ? "danger" : ""}>
              {t.next < desk.today
                ? "Overdue since "
                : t.next === desk.today
                  ? "Due today, "
                  : "Next on "}
              {dateText(t.next)} · every {t.every} days
            </small>
          </div>
          <span className="chips">
            {lead && (
              <Button
                aria-label={`Change ${t.name}`}
                onClick={() => show({ row: t, edit: true })}
              >
                Change
              </Button>
            )}
            {t.last !== desk.today && (
              <Button
                aria-label={`${t.name} is done`}
                onClick={() => show({ row: t })}
              >
                Done
              </Button>
            )}
          </span>
        </article>
      ))}
      {open && !open.edit && (
        <Modal title={x.name} close={close}>
          <Form
            label="Record as done today"
            submit={async (d) => {
              await save("task-done", { id: x.id, ...d });
              close();
            }}
          >
            <Field
              name="worker"
              label="Done by · person or company"
              maxLength={80}
              optional
            />
            <Note />
          </Form>
        </Modal>
      )}
      {open?.edit && (
        <Modal title={x ? "Change job" : "Add a regular job"} close={close}>
          <Form
            submit={async (d) => {
              await save("task", {
                id: x?.id,
                name: d.name,
                every: Number(d.every),
                next: d.next,
                retire: d.retire === "on",
              });
              close();
            }}
          >
            <Field
              name="name"
              label="Job"
              maxLength={60}
              defaultValue={x?.name}
            />
            <div className="grid">
              <Field
                name="every"
                type="number"
                min={1}
                max={730}
                label="Repeat after (days)"
                defaultValue={x?.every || 30}
              />
              <Field
                name="next"
                type="date"
                label="Next date"
                min={x && x.next < desk.today ? x.next : desk.today}
                defaultValue={x?.next || desk.today}
              />
            </div>
            {x && (
              <Check name="retire" required={false}>
                Stop this job
              </Check>
            )}
          </Form>
        </Modal>
      )}
    </section>
  );
}

export function Today({ desk, data, save }) {
  const [open, show] = useState();
  const work = desk.rights.includes("work"),
    lead = desk.rights.includes("lead");
  const day = data.day,
    before = day !== desk.today;
  const due = toRecord(data.rows),
    check = toCheck(data.rows);
  const close = () => show();
  return (
    <>
      {work && data.beds?.length > 0 && (
        <Beds rows={data.beds} {...{ desk, save }} />
      )}
      {work && due.length > 0 && (
        <Picker
          title={before ? "Rounds not recorded" : "Rounds to record"}
          rows={due}
          state={(s) => `${s.slot} · ${s.state}`}
          label="Record as cleaned"
          submit={(picked, d) =>
            save("round", {
              day,
              rounds: ids(picked),
              worker: d.worker || "",
              note: d.note,
            })
          }
          other={(s) =>
            s.area.steps.length > 0 && (
              <Button
                aria-label={`Partly done: ${s.area.name} at ${s.slot}`}
                onClick={() => show({ s, kind: "partly" })}
              >
                Partly done
              </Button>
            )
          }
        >
          <div className="grid">
            <Worker workers={desk.workers} />
            <Note
              label={before ? "Why it is recorded late" : undefined}
              optional={!before}
            />
          </div>
        </Picker>
      )}
      {lead && check.length > 0 && (
        <Picker
          title="Rounds to check"
          hint="Look at the place first. You cannot check rounds you cleaned or recorded."
          rows={check}
          state={(s) =>
            [
              s.slot,
              s.entry.worker,
              s.entry.missed.length && "Left out: " + s.entry.missed.join(", "),
              s.entry.note,
            ]
              .filter(Boolean)
              .join(" · ")
          }
          label="Checked and clean"
          submit={(picked) =>
            save("check", { day, rounds: ids(picked), ok: true })
          }
          other={(s) => (
            <Button
              aria-label={`Send back ${s.area.name} at ${s.slot}`}
              onClick={() => show({ s, kind: "back" })}
            >
              Send back
            </Button>
          )}
        />
      )}
      <section className="card stack">
        <h2>{before ? "Yesterday" : "All rounds today"}</h2>
        {!data.rows.length && (
          <Empty>
            {before
              ? "No rounds were planned."
              : desk.rights.includes("manage")
                ? "Add the places to clean and their times in Settings."
                : "No rounds are planned."}
          </Empty>
        )}
        {data.rows.map((area) => (
          <div className="roundRow" key={area.id}>
            <span>
              <b>{area.name}</b>
              <small>{area.risk} risk</small>
            </span>
            <span className="slots">
              {area.slots.map((s) => {
                const text = (
                  <>
                    <b>{s.slot}</b>
                    <small>
                      {s.entry?.check
                        ? s.entry.check.ok
                          ? "Checked"
                          : "Sent back"
                        : s.state}
                    </small>
                  </>
                );
                const tone =
                  s.entry?.check?.ok === false ? "Sent back" : s.state;
                return s.entry ? (
                  <button
                    type="button"
                    className="slot"
                    data-state={tone}
                    key={s.slot}
                    onClick={() => show({ s: { ...s, area }, kind: "entry" })}
                  >
                    {text}
                  </button>
                ) : (
                  <span className="slot" data-state={tone} key={s.slot}>
                    {text}
                  </span>
                );
              })}
            </span>
          </div>
        ))}
      </section>
      {work && !before && <Tasks rows={data.tasks} {...{ desk, save }} />}
      {open?.kind === "partly" && (
        <Partly s={open.s} {...{ desk, day, close, save }} />
      )}
      {open?.kind === "back" && (
        <SendBack s={open.s} {...{ day, close, save }} />
      )}
      {open?.kind === "entry" && (
        <Entry s={open.s} {...{ desk, day, close, save }} />
      )}
    </>
  );
}
