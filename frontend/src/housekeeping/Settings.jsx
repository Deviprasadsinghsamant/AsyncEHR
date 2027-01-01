import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { dateText } from "../shared/api";
import { ask } from "./client";
import { count } from "../pharmacy/bill";
import { PrintDialog } from "../pharmacy/Sheets";
import { lines, suggested } from "./model";

const basic = [
  "Sweep and damp mop the floor",
  "Wipe surfaces that are touched often",
];

function Times({ value, change }) {
  return (
    <fieldset className="timeList">
      <legend>Rounds each day</legend>
      {value.map((t, i) => (
        <span key={i}>
          <input
            type="time"
            aria-label={`Round ${i + 1}`}
            required
            value={t}
            onChange={(e) =>
              change(value.map((x, n) => (n === i ? e.target.value : x)))
            }
          />
          <Button
            aria-label={`Remove round ${i + 1}`}
            icon="close"
            onClick={() => change(value.filter((_, n) => n !== i))}
          />
        </span>
      ))}
      {value.length < 6 && (
        <Button onClick={() => change([...value, ""])}>Add a time</Button>
      )}
      {!value.length && <small>Cleaned only when someone asks.</small>}
    </fieldset>
  );
}

function AreaForm({ row, risks, save, close }) {
  const [risk, choose] = useState(row?.risk || "Moderate"),
    [times, set] = useState(row?.times || suggested.Moderate);
  return (
    <Modal title={row ? "Change place" : "Add places"} close={close}>
      <Form
        submit={async (d) => {
          const shared = { risk, times, steps: lines(d.steps) };
          await save(
            "area",
            row
              ? {
                  ...shared,
                  id: row.id,
                  name: d.name,
                  retire: d.retire === "on",
                }
              : { ...shared, names: lines(d.names) },
          );
          close();
        }}
      >
        {row ? (
          <Field
            name="name"
            label="Name"
            maxLength={60}
            defaultValue={row.name}
          />
        ) : (
          <Field
            name="names"
            label="Places with the same plan, one on each line"
            multi
            rows={4}
          />
        )}
        <Field
          name="risk"
          label="Risk of infection"
          options={risks}
          value={risk}
          onChange={(e) => {
            choose(e.target.value);
            if (!row) set(suggested[e.target.value]);
          }}
        />
        <small>
          High: theatres, intensive care, emergency, labour room, dialysis and
          their toilets. Moderate: wards, laboratory, pharmacy, kitchen. Low:
          offices, stores. The groups and times shown first follow the health
          ministry’s Kayakalp guidelines. Your infection control lead decides.
        </small>
        <Times value={times} change={set} />
        <Field
          name="steps"
          label="Checklist, one step on each line · optional"
          multi
          rows={4}
          optional
          defaultValue={(row?.steps || basic).join("\n")}
        />
        {row && (
          <Check name="retire" required={false} defaultChecked={!row.active}>
            No longer cleaned
          </Check>
        )}
      </Form>
    </Modal>
  );
}

function AccessForm({ member, person, held, today, save, close }) {
  return (
    <Modal title={person.name} close={close}>
      <Form
        submit={async (d) => {
          await save("person", {
            member,
            through: d.stop === "on" ? "" : d.through,
            lead: d.lead === "on",
          });
          close();
        }}
      >
        <Field
          name="through"
          type="date"
          label="Works here until"
          min={today}
          defaultValue={
            held?.through > today
              ? held.through
              : `${Number(today.slice(0, 4)) + 1}${today.slice(4, 8)}28`
          }
        />
        <Check name="lead" required={false} defaultChecked={held?.lead}>
          Supervisor: checks rounds, corrects registers and sees reports
        </Check>
        {held && (
          <Check name="stop" required={false}>
            Remove access now
          </Check>
        )}
      </Form>
    </Modal>
  );
}

function WorkerForm({ row, today, save, close }) {
  const date = (name, label) => (
    <Field
      name={name}
      type="date"
      label={label + " · optional"}
      max={today}
      optional
      defaultValue={row?.[name]}
    />
  );
  return (
    <Modal title={row ? row.name : "Add cleaning staff"} close={close}>
      <Form
        submit={async (d) => {
          await save("worker", {
            ...d,
            id: row?.id,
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
            name="agency"
            label="Agency · optional"
            maxLength={80}
            optional
            defaultValue={row?.agency}
          />
          {date("trained", "Last waste training")}
          {date("health", "Last health check")}
          {date("hepB", "Hepatitis B vaccine completed")}
          {date("tetanus", "Last tetanus vaccine")}
        </div>
        <small>
          The 2016 waste rules ask for training and a health check at the start
          and every year, and for both vaccines.
        </small>
        {row && (
          <Check name="retire" required={false} defaultChecked={!row.active}>
            No longer works here
          </Check>
        )}
      </Form>
    </Modal>
  );
}

function LaundryForm({ row, save, close }) {
  return (
    <Modal title={row ? row.name : "Add a laundry"} close={close}>
      <Form
        submit={async (d) => {
          await save("laundry", {
            id: row?.id,
            name: d.name,
            outside: d.outside === "on",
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
        <Check name="outside" required={false} defaultChecked={row?.outside}>
          Outside company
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

const Line = ({ title, notes, warn, name, edit }) => (
  <article className="task">
    <div>
      <b>{title}</b>
      <small>{notes.filter(Boolean).join(" · ")}</small>
      {warn && <small className="danger">{warn}</small>}
    </div>
    <Button aria-label={`Change ${name || title}`} onClick={edit}>
      Change
    </Button>
  </article>
);

/** To hang on the wall, or to fill in by hand when the internet is down. */
const Plan = ({ name, rows }) => (
  <article className="invoiceSheet billSheet houseSheet">
    <header>
      <div>
        <h2>{name}</h2>
        <p>Cleaning plan. Sign each round when it is done.</p>
        <p>Date ____________________</p>
      </div>
    </header>
    <div className="billScroll">
      <table>
        <thead>
          <tr>
            <th>Place</th>
            <th>Steps</th>
            <th>Time</th>
            <th className="planSign">Cleaned by</th>
            <th className="planSign">Checked by</th>
          </tr>
        </thead>
        <tbody>
          {rows.flatMap((x) =>
            (x.times.length ? x.times : ["When asked"]).map((t, i, all) => (
              <tr key={x.id + t}>
                {!i && (
                  <>
                    <td rowSpan={all.length}>
                      {x.name}
                      <small>{x.risk} risk</small>
                    </td>
                    <td rowSpan={all.length}>{x.steps.join("; ")}</td>
                  </>
                )}
                <td>{t}</td>
                <td />
                <td />
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  </article>
);

export function Settings({ desk, post, refresh, name }) {
  const { facility, today } = desk;
  const [data, set] = useState(),
    [open, show] = useState(),
    [error, fail] = useState(""),
    [saved, note] = useState("");
  const load = async () => set(await ask("settings", { facility }));
  useEffect(() => {
    load().catch((e) => fail(e.message));
  }, []);
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  const save = async (action, d) => {
    note("");
    await post(action, { ...d, version: data.version });
    await Promise.all([load(), refresh()]);
  };
  const close = () => show();
  const shared = { save, close, today };
  const staff = Object.entries(data.staff).sort((a, b) =>
    a[1].name.localeCompare(b[1].name),
  );
  return (
    <>
      <section className="card stack">
        <h2>Targets and waste collector</h2>
        <Form
          label={desk.ready ? "Save" : "Save and start"}
          submit={async (d) => {
            await save("settings", {
              ...d,
              urgent: Number(d.urgent),
              other: Number(d.other),
            });
            note("Saved.");
          }}
        >
          <div className="grid">
            <Field
              name="urgent"
              type="number"
              min={5}
              max={240}
              label="Finish urgent requests in (minutes)"
              defaultValue={data.targets.urgent}
            />
            <Field
              name="other"
              type="number"
              min={15}
              max={1440}
              label="Finish other requests in (minutes)"
              defaultValue={data.targets.other}
            />
            <Field
              name="operator"
              label="Medical waste collector · optional"
              maxLength={120}
              optional
              defaultValue={data.waste.operator}
            />
            <Field
              name="phone"
              type="tel"
              label="Collector’s phone · optional"
              maxLength={24}
              optional
              defaultValue={data.waste.phone}
            />
          </div>
          {saved && (
            <p className="notice" role="status">
              {saved}
            </p>
          )}
        </Form>
      </section>
      {desk.ready && (
        <>
          <section className="card stack">
            <header>
              <h2>Places to clean</h2>
              <span className="chips">
                {data.areas.some((x) => x.active) && (
                  <Button onClick={() => show({ kind: "plan" })}>
                    Print the plan
                  </Button>
                )}
                <Button primary onClick={() => show({ kind: "area" })}>
                  Add places
                </Button>
              </span>
            </header>
            {!data.areas.length && (
              <Empty>Add the first places, such as toilets and wards.</Empty>
            )}
            {data.areas.map((x) => (
              <Line
                key={x.id}
                title={x.name}
                notes={[
                  !x.active && "No longer cleaned",
                  x.risk + " risk",
                  x.active && (x.times.join(", ") || "When asked"),
                  x.steps.length > 0 && count(x.steps.length, "step"),
                ]}
                edit={() => show({ kind: "area", row: x })}
              />
            ))}
          </section>
          <section className="card stack">
            <h2>Who can record cleaning</h2>
            <p>
              Any staff member can ask for cleaning. Choose who records the
              work. Facility managers always can.
            </p>
            {!staff.length && (
              <Empty>
                Invite someone with the Housekeeping role in Organisation first.
              </Empty>
            )}
            {staff.map(([k, p]) => {
              const held = data.people[k];
              return (
                <Line
                  key={k}
                  title={p.name}
                  notes={[
                    p.role,
                    !held
                      ? "No access"
                      : held.through < today
                        ? "Ended " + dateText(held.through)
                        : (held.lead ? "Supervisor until " : "Until ") +
                          dateText(held.through),
                  ]}
                  edit={() =>
                    show({ kind: "person", member: k, person: p, held })
                  }
                />
              );
            })}
          </section>
          <section className="card stack">
            <header>
              <h2>Cleaning staff</h2>
              <Button onClick={() => show({ kind: "worker" })}>
                Add a person
              </Button>
            </header>
            <p>
              They need no login. The person who records a round chooses the
              name.
            </p>
            {data.workers.map((x) => (
              <Line
                key={x.id}
                title={x.name}
                notes={[!x.active && "No longer works here", x.agency]}
                warn={
                  x.active &&
                  x.gaps.length > 0 &&
                  "Missing: " + x.gaps.join(", ")
                }
                edit={() => show({ kind: "worker", row: x })}
              />
            ))}
          </section>
          <section className="card stack">
            <header>
              <h2>Laundries</h2>
              <Button onClick={() => show({ kind: "laundry" })}>
                Add a laundry
              </Button>
            </header>
            {data.laundries.map((x) => (
              <Line
                key={x.id}
                title={x.name}
                notes={[
                  !x.active && "No longer used",
                  x.outside ? "Outside company" : "Our own",
                ]}
                edit={() => show({ kind: "laundry", row: x })}
              />
            ))}
          </section>
        </>
      )}
      {open?.kind === "plan" && (
        <PrintDialog title="Cleaning plan" close={close}>
          <Plan name={name} rows={data.areas.filter((x) => x.active)} />
        </PrintDialog>
      )}
      {open?.kind === "area" && (
        <AreaForm row={open.row} risks={desk.risks} {...shared} />
      )}
      {open?.kind === "person" && <AccessForm {...open} {...shared} />}
      {open?.kind === "worker" && <WorkerForm row={open.row} {...shared} />}
      {open?.kind === "laundry" && <LaundryForm row={open.row} {...shared} />}
    </>
  );
}
