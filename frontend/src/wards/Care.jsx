import { useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { OrderAlerts } from "../operations/OrderAlerts";
import { query, Identify, selectFirst } from "./Forms";
import { stamp, Pages } from "./Ledger";
import Discharge from "./Discharge";
import { Infection } from "./Infection";
import { Diet } from "./Meals";
import { ist } from "./time";

function ChartEntry({ r, save, amend }) {
  const [action, select] = useState(
    amend
      ? amend.kind === "Observation"
        ? "observe"
        : ["Intake", "Output"].includes(amend.kind)
          ? "fluid"
          : "note"
      : "observe",
  );
  const [code, choose] = useState(amend?.code || "Temperature");
  const kinds = amend
    ? [amend.kind]
    : action === "fluid"
      ? ["Intake", "Output"]
      : ["Assessment", "Progress", "Round", "Consultant review"];
  return (
    <div className="stack">
      {!amend && (
        <Field
          name="entry"
          label="Record"
          value={action}
          onChange={(e) => select(e.target.value)}
          options={[
            { value: "observe", label: "Observation" },
            { value: "fluid", label: "Intake / output" },
            { value: "note", label: "Notes & rounds" },
          ]}
        />
      )}
      <Form
        key={action}
        label={amend ? "Save amendment" : "Record entry"}
        submit={(d) =>
          save(action, {
            ...d,
            observed: d.observed ? ist(d.observed) : undefined,
            value: d.value ? Number(d.value) : undefined,
            amends: amend?.id,
          })
        }
      >
        {action === "observe" ? (
          <>
            <Field
              name="code"
              label="Observation"
              options={amend ? [code] : Object.keys(r.care.units)}
              value={code}
              onChange={(e) => choose(e.target.value)}
            />
            <div className="grid">
              <Field name="value" label="Value" type="number" step="any" />
              <Field
                key={code}
                name="unit"
                label="Unit"
                options={r.care.units[code]}
              />
            </div>
          </>
        ) : (
          <>
            <Field name="kind" label="Type" options={kinds} />
            {action === "fluid" && (
              <Field name="value" label="Volume (mL)" type="number" min="1" />
            )}
            <Field
              name="note"
              label="Note"
              optional={action === "fluid"}
              multi
            />
          </>
        )}
        {action !== "note" && (
          <Field
            name="observed"
            type="datetime-local"
            label="Observed · IST"
            defaultValue={(amend?.observed || r.care.today).slice(0, 16)}
          />
        )}
        {amend && <Field name="reason" label="Reason for amendment" />}
      </Form>
    </div>
  );
}

function Chart({ r, save, canEdit }) {
  const [page, set] = useState(),
    [error, fail] = useState("");
  async function load(page = -1) {
    try {
      set(await query("chart", { ward: r.ward, id: r.id, page }));
      fail("");
    } catch (e) {
      fail(e.message);
    }
  }
  return (
    <div className="stack">
      {canEdit && <ChartEntry r={r} save={save} />}
      <Button onClick={() => load()}>View observation & round history</Button>
      {error && <p role="alert">{error}</p>}
      {page && (
        <>
          <Pages {...page} load={load} />
          {page.items.map((x) => (
            <div key={x.id} className="wardBox stack">
              <strong>
                {x.code || x.kind} · {x.value} {x.unit}
              </strong>
              <p>{x.note}</p>
              <small>
                {stamp(x.observed || x.at)} · {x.by} {x.reason}{" "}
                {x.replaced && " · Superseded"}
              </small>
              {canEdit && !x.replaced && (
                <details>
                  <summary>Amend</summary>
                  <ChartEntry r={r} save={save} amend={x} />
                </details>
              )}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
function Tasks({ r, save, canEdit, me }) {
  return (
    <div className="stack">
      {Object.values(r.tasks || {}).map((t) => (
        <div className="wardBox stack" key={t.id}>
          <b>{t.work}</b>
          <p>
            {t.status} · {r.teamNames[r[t.duty]]} · {stamp(t.due)}{" "}
            {t.due < r.care.today && " · Overdue"}
          </p>
          <p>{t.outcome}</p>
          {canEdit && (
            <Form
              label="Update task"
              submit={(d) => save(d.action, { task: t.id, outcome: d.outcome })}
            >
              <Field
                label="Action"
                name="action"
                options={[
                  selectFirst,
                  ...(r[t.duty] === me
                    ? [{ value: "complete-task", label: "Complete" }]
                    : []),
                  { value: "escalate-task", label: "Escalate to clinician" },
                ]}
              />
              <Field label="Outcome or reason" name="outcome" />
            </Form>
          )}
        </div>
      ))}
      {canEdit && (
        <Form
          label="Assign task"
          submit={(d) => save("task", { ...d, due: ist(d.due) })}
        >
          <Field name="work" label="Task" />
          <Field
            name="duty"
            label="Current duty holder"
            options={["nurse", "doctor"]}
          />
          <Field name="due" label="Due · IST" type="datetime-local" />
        </Form>
      )}
    </div>
  );
}
function Prescribe({ m, save }) {
  return (
    <Form
      label={m ? "Replace & cancel future doses" : "Send to pharmacy"}
      submit={(d) =>
        save(m ? "replace-rx" : "prescribe", {
          ...d,
          start: ist(d.start),
          units: Number(d.units),
          interval: Number(d.interval),
          count: Number(d.count),
          rx: m?.id,
          orderVersion: m?.version,
        })
      }
    >
      <Field
        name="medicine"
        label="Medicine · strength and form"
        defaultValue={m?.medicine}
      />
      <div className="grid">
        {["dose", "route", "unit", "units", "interval", "count"].map((k, i) => (
          <Field
            key={k}
            name={k}
            label={
              [
                "Dose",
                "Route",
                "Base unit",
                "Units per dose",
                "Every (hours)",
                "Number of doses",
              ][i]
            }
            defaultValue={m?.[k]}
            {...(i >= 3 ? { type: "number", min: 1 } : {})}
          />
        ))}
      </div>
      <Field name="start" type="datetime-local" label="First dose · IST" />
      <Field
        name="directions"
        label="Directions"
        defaultValue={m?.directions}
      />
      {m && <Field name="reason" label="Reason for replacement" />}
    </Form>
  );
}
function Medication({ m, r, save, doctor, nurse }) {
  const next = m.doses.find((x) => x.status === "Scheduled");
  const [outcome, set] = useState("");
  const order = { rx: m.id, orderVersion: m.version };
  return (
    <section className="wardBox stack">
      <strong>
        {m.medicine} · v{m.version}
      </strong>
      <p>
        {m.dose} · {m.route} · every {m.interval} h · {m.state}
      </p>
      <small>
        {m.directions} · {m.prescriber} {m.lot && " · Batch " + m.lot}{" "}
        {m.remaining > 0 && " · " + m.remaining + " units with ward"}
      </small>
      {next && <b>Next · {stamp(next.due)}</b>}
      {nurse && next && m.state === "Dispensed" && (
        <Form
          label="Record outcome"
          submit={(d) =>
            save("dose", {
              ...d,
              ...order,
              patient: r.patient.id,
              slot: next.id,
            })
          }
        >
          <Identify />
          <Field
            name="outcome"
            label="Actual outcome"
            options={[selectFirst, "Given", "Held", "Omitted", "Refused"]}
            value={outcome}
            onChange={(e) => set(e.target.value)}
          />
          <Field
            name="reason"
            optional={outcome === "Given"}
            label="Reason / note"
          />
        </Form>
      )}
      <details>
        <summary>Administration record</summary>
        {m.doses.map((s) => (
          <p key={s.id}>
            {stamp(s.due)} · {s.status}{" "}
            {s.at && " · " + stamp(s.at) + " · " + s.author} {s.reason}
          </p>
        ))}
      </details>
      {doctor && next && (
        <>
          <details>
            <summary>Change order</summary>
            <Prescribe m={m} save={save} />
          </details>
          <details>
            <summary>Stop order</summary>
            <Form
              label="Stop & cancel future doses"
              submit={(d) => save("stop-rx", { ...d, ...order })}
            >
              <Field name="reason" label="Reason" />
            </Form>
          </details>
        </>
      )}
    </section>
  );
}
function Tests({ r, save, doctor, me, capabilities }) {
  const [wanted, plan] = useState({ name: "", category: "" });
  const departments = ["Laboratory", "Imaging"].filter(
    (x) =>
      capabilities?.[
        x === "Laboratory" ? "diagnostics.lab" : "diagnostics.imaging"
      ] !== false,
  );
  return (
    <div className="stack">
      {r.care.tests.map((x) => (
        <div className="wardBox stack" key={x.id}>
          <b>
            {x.urgent && "Urgent · "}
            {x.name}
          </b>
          <p>
            {x.status} · {x.review}
          </p>
          {r.pendingResults?.[x.id] &&
            x.review === "Action recorded" &&
            Object.values(r.reviewers).includes(me) && (
              <Form
                label="Record patient contact"
                submit={(d) =>
                  save("communicate", {
                    order: x.id,
                    revision: x.revision,
                    ...d,
                  })
                }
              >
                <Field
                  name="contact"
                  label="Patient communication and outcome"
                />
              </Form>
            )}
        </div>
      ))}
      {doctor && departments.length > 0 && (
        <Form
          label="Order investigation"
          submit={(d) => save("investigate", d)}
        >
          <Field
            name="name"
            label="Test or scan"
            onChange={(e) => plan({ ...wanted, name: e.target.value })}
          />
          <Field
            name="category"
            label="Department"
            options={departments}
            onChange={(e) => plan({ ...wanted, category: e.target.value })}
          />
          <OrderAlerts
            context={r.care.orderAlerts}
            name={wanted.name}
            category={wanted.category || departments[0]}
          />
          <Field
            name="priority"
            label="Priority"
            options={["Routine", "Urgent"]}
          />
          <Field name="site" optional label="Anatomical site" />
          <Field
            name="side"
            label="Side"
            options={[
              "Unspecified",
              "Left",
              "Right",
              "Bilateral",
              "Midline",
              "Not applicable",
            ]}
          />
          <Field name="instructions" optional label="Instructions" />
        </Form>
      )}
      {me !== r.nurse && (
        <Button href="/diagnostics">Review results in Diagnostics</Button>
      )}
    </div>
  );
}
export default function Care({ r, home, census, save, tab, select }) {
  const me = home.staff.id,
    active = r.status === "Admitted" && !r.summary && !r.transfer,
    doctor = active && me === r.doctor,
    nurse = active && me === r.nurse,
    canEdit = doctor || nurse;
  return (
    <div className="stack">
      <div className="careTabs">
        {[
          "Chart",
          "Tasks",
          "Medicines",
          "Tests",
          "Diet",
          "Infection control",
          "Discharge",
        ].map((x) => (
          <Button
            key={x}
            primary={tab === x}
            aria-pressed={tab === x}
            onClick={() => select(x)}
          >
            {x}
          </Button>
        ))}
      </div>
      {tab === "Chart" && (
        <Chart
          r={r}
          save={save}
          canEdit={canEdit || (active && home.staff.role !== "Nurse")}
        />
      )}
      {tab === "Tasks" && <Tasks {...{ r, save, canEdit, me }} />}
      {tab === "Medicines" && (
        <>
          {doctor && home.capabilities?.["pharmacy.dispense"] !== false && (
            <details>
              <summary>+ Medication order</summary>
              <Prescribe save={save} />
            </details>
          )}
          {Object.values(r.meds || {})
            .reverse()
            .map((m) => (
              <Medication key={m.id} {...{ m, r, save, doctor, nurse }} />
            ))}
          {!r.meds && <small>No medication orders.</small>}
        </>
      )}
      {tab === "Tests" && (
        <Tests capabilities={home.capabilities} {...{ r, save, doctor, me }} />
      )}
      {tab === "Diet" && <Diet {...{ r, save, canEdit }} />}
      {tab === "Infection control" && (
        <Infection {...{ r, save, canEdit, doctor }} />
      )}
      {tab === "Discharge" && <Discharge {...{ r, home, census, save }} />}
    </div>
  );
}
