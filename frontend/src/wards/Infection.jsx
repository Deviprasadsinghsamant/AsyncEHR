import { useEffect, useState } from "react";
import { Button, Check, Field, Form } from "../shared/UI";
import { dateText } from "../shared/api";
import { ist } from "./time";
import { query } from "./Forms";
import { stamp } from "./Ledger";

/** Which day the device is on. The day it was put in is day 1. */
export function dayNumber(start, now) {
  const day = (t) => Date.parse(t.slice(0, 10));
  return Math.round((day(now) - day(start)) / 86400000) + 1;
}

export function Infection({ r, save, canEdit, doctor }) {
  const { devices = {}, isolation, infections = {}, care } = r;
  const { choices, today } = care;
  const rows = Object.values(devices).sort((a, b) =>
    b.start.localeCompare(a.start),
  );
  const open = rows.filter((x) => !x.end),
    past = rows.filter((x) => x.end);
  return (
    <div className="stack">
      <section className="wardBox stack">
        <strong>
          {isolation
            ? isolation.kind + " precautions"
            : "No isolation precautions"}
        </strong>
        {isolation && (
          <p>
            {isolation.reason} · {isolation.by} · {stamp(isolation.since)}
          </p>
        )}
        {canEdit && (
          <details>
            <summary>{isolation ? "Change or end" : "Start isolation"}</summary>
            <div className="stack">
              <Form label="Save precautions" submit={(d) => save("isolate", d)}>
                <Field
                  name="kind"
                  label="Precautions"
                  options={choices.isolation}
                  defaultValue={isolation?.kind}
                />
                <Field name="reason" label="Reason" maxLength={300} />
              </Form>
              {isolation && (
                <Form
                  label="End isolation"
                  submit={(d) => save("end-isolation", d)}
                >
                  <Field name="reason" label="Why it can end" maxLength={300} />
                </Form>
              )}
            </div>
          </details>
        )}
      </section>
      {open.map((x) => (
        <section className="wardBox stack" key={x.id}>
          <strong>
            {x.kind} · Day {dayNumber(x.start, today)}
          </strong>
          <p>
            {[x.site, "In since " + stamp(x.start), x.by]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {dayNumber(x.start, today) > 2 && (
            <small>Check every day whether it is still needed.</small>
          )}
          {canEdit && (
            <details>
              <summary>Record removal</summary>
              <Form
                label="Save removal"
                submit={(d) =>
                  save("device-out", {
                    device: x.id,
                    end: ist(d.end),
                    mistake: !!d.mistake,
                  })
                }
              >
                <Field
                  name="end"
                  label="Removed at · IST"
                  type="datetime-local"
                  defaultValue={today.slice(0, 16)}
                />
                <Check name="mistake" required={false}>
                  It was never in place. Delete this entry.
                </Check>
              </Form>
            </details>
          )}
        </section>
      ))}
      {!open.length && <small>No line, catheter or ventilator in place.</small>}
      {canEdit && (
        <details className="wardBox">
          <summary>Add a line, catheter or ventilator</summary>
          <Form
            label="Save device"
            submit={(d) => save("device-in", { ...d, start: ist(d.start) })}
          >
            <Field name="kind" label="Device" options={choices.devices} />
            <Field
              name="site"
              label="Site · optional"
              optional
              maxLength={80}
            />
            <Field
              name="start"
              label="Put in at · IST"
              type="datetime-local"
              defaultValue={today.slice(0, 16)}
            />
          </Form>
        </details>
      )}
      {Object.values(infections).map((x) => (
        <section className="wardBox stack" key={x.id}>
          <strong>
            {x.kind}
            {x.withdrawn && " · Withdrawn"}
          </strong>
          <p>
            {[
              "Started " + dateText(x.onset),
              x.organism,
              x.basis,
              x.wardName,
              x.number,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {x.withdrawn && <p>{x.withdrawn}</p>}
          {doctor && !x.withdrawn && (
            <details>
              <summary>Withdraw</summary>
              <Form
                label="Withdraw this infection"
                submit={(d) =>
                  save("withdraw-infection", { ...d, infection: x.id })
                }
              >
                <Field name="reason" label="Reason" maxLength={300} />
              </Form>
            </details>
          )}
        </section>
      ))}
      {doctor && (
        <details className="wardBox">
          <summary>Record an infection caught in hospital</summary>
          <Form
            label="Save and tell the manager"
            submit={(d) => save("infection", { ...d, serious: !!d.serious })}
          >
            <Field name="kind" label="Infection" options={choices.infections} />
            <Field
              name="onset"
              label="Date it started"
              type="date"
              max={today.slice(0, 10)}
              min={r.admitted.slice(0, 10)}
            />
            <Field
              name="organism"
              label="Germ found · optional"
              optional
              maxLength={120}
            />
            <Field
              name="basis"
              label="Signs and test results"
              multi
              maxLength={500}
            />
            <Check name="serious" required={false}>
              The patient was seriously harmed
            </Check>
          </Form>
        </details>
      )}
      {past.length > 0 && (
        <details>
          <summary>Removed devices</summary>
          {past.map((x) => (
            <p key={x.id}>
              {x.kind} · {stamp(x.start)} to {stamp(x.end)} · {x.endBy || ""}
            </p>
          ))}
        </details>
      )}
    </div>
  );
}

/** Monthly rates for one ward. */
export function InfectionRates({ ward }) {
  const [data, set] = useState(),
    [n, choose] = useState(0),
    [error, fail] = useState("");
  useEffect(() => {
    query("infection", { ward })
      .then(set)
      .catch((e) => fail(e.message));
  }, []);
  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!data) return <p role="status">Loading…</p>;
  const month = data.months[n];
  return (
    <div className="stack">
      <Field
        name="month"
        label="Month"
        options={data.months.map((x, i) => ({
          value: i,
          label: new Date(x.month + "-15").toLocaleDateString("en-IN", {
            month: "long",
            year: "numeric",
          }),
        }))}
        value={n}
        onChange={(e) => choose(Number(e.target.value))}
      />
      <div className="wardTable">
        <table>
          <thead>
            <tr>
              <th scope="col">Infection</th>
              <th scope="col">Cases</th>
              <th scope="col">Device days</th>
              <th scope="col">Per 1,000 days</th>
            </tr>
          </thead>
          <tbody>
            {month.rows.map((x) => (
              <tr key={x.kind}>
                <th scope="row">{x.kind}</th>
                <td>{x.cases}</td>
                <td>{x.days ?? "—"}</td>
                <td>{x.rate ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <small>
        Device days are counted once a day, at midnight. With few device days
        the rate swings a lot, so look at several months together.
      </small>
    </div>
  );
}
