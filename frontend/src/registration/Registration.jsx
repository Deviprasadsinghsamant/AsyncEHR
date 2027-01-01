import { useState, useEffect } from "react";
import { ClinicShell } from "../shared/ClinicShell";
import { Button, Field, Form, Check, Opening } from "../shared/UI";
import { reg, useWrite } from "./shared";
import { Patients } from "./Patients";
import { Migration } from "./Migration";
import { Downtime } from "./Downtime";

const steps = [
  [
    "team",
    "Team and services",
    "Check facilities, roles, clinical services and published duties. Ask the organisation administrator to invite missing team members.",
  ],
  [
    "fields",
    "Registration fields",
    "Every new chart needs a name and mobile. Add only the other information this clinic needs.",
  ],
  [
    "migration",
    "Existing patients",
    "Resolve shared numbers and duplicates before import. Compare the source row totals with imported and skipped rows. Skip migration for a new practice.",
  ],
  [
    "rehearsal",
    "Rehearse check-in",
    "In the separate demo, check a returning patient, two people on one phone and a revoked card. Confirm the right patient reaches the right doctor.",
  ],
  [
    "downtime",
    "Recovery plan",
    "Name a lead and a second operator. Print secure paper registers in advance and rehearse reconciliation with the team.",
  ],
  [
    "restore",
    "Restore rehearsal",
    "Ask the recovery lead to run the encrypted snapshot drill in isolation. Record only the counts and duration from a successful comparison. Never upload a backup or passphrase.",
  ],
];
function Setup({ home, reload, go }) {
  const { config } = home;
  const [step, select] = useState(
    () => steps.find(([k]) => !config.steps.includes(k))?.[0] || "team",
  );
  const [items, set] = useState(() =>
    config.fields.map((f) => ({ ...f, options: f.choices.join(", ") })),
  );
  const write = useWrite();
  const [, title, hint] = steps.find(([key]) => step === key);
  const update = (i, patch) =>
    set(items.map((f, j) => (i === j ? { ...f, ...patch } : f)));
  async function save(d) {
    const fields =
      step === "fields"
        ? items.map(({ options, ...f }) => ({
            ...f,
            choices: options.split(",").map((x) => x.trim()),
          }))
        : config.fields;
    const done = [...new Set([...config.steps, step])];
    await write("configure", {
      fields,
      revision: config.revision,
      steps: done,
      restore:
        step === "restore"
          ? {
              matched: d.matched === "yes",
              records: +d.records,
              recoveryMs: +d.recoveryMs,
            }
          : undefined,
    });
    await reload();
    select(steps.find(([key]) => !done.includes(key))?.[0] || "downtime");
  }
  return (
    <div className="regColumns">
      <section className="card stack">
        <h2>
          Clinic setup · {config.steps.length}/{steps.length}
        </h2>
        <progress value={config.steps.length} max={steps.length} />
        {steps.map(([key, name], i) => (
          <Button primary={key === step} key={key} onClick={() => select(key)}>
            {config.steps.includes(key) ? "✓" : i + 1} · {name}
          </Button>
        ))}
        {config.startedAt && (
          <small>
            First review · {config.startedAt.slice(0, 16).replace("T", " ")} IST
          </small>
        )}
        {config.completedAt && config.startedAt && (
          <small>
            Setup time since first review ·{" "}
            {Math.ceil(
              (Date.parse(config.completedAt) - Date.parse(config.startedAt)) /
                60000,
            )}{" "}
            min
          </small>
        )}
        {config.steps.length === steps.length && (
          <small role="status">
            All steps reviewed. Revisit any step to make changes.
          </small>
        )}
      </section>
      <Form
        className="card stack"
        label={
          step === "fields"
            ? "Save fields & continue"
            : config.steps.includes(step)
              ? "Confirm review"
              : "Mark reviewed & continue"
        }
        submit={save}
      >
        <h2>{title}</h2>
        <p>{hint}</p>
        {step === "restore" && (
          <>
            {config.restore && (
              <p className="notice">
                Last recorded drill · {config.restore.at.slice(0, 10)} ·{" "}
                {config.restore.records} records · {config.restore.recoveryMs}{" "}
                ms
              </p>
            )}
            <div className="regGrid">
              <Field
                type="number"
                name="records"
                label="Snapshot records"
                min="1"
                max="10000"
              />
              <Field
                type="number"
                name="recoveryMs"
                label="Recovery time (ms)"
                min="1"
                max="10000000000"
              />
            </div>
            <Field
              label="Control totals compared"
              name="matched"
              options={[
                { value: "", label: "Select drill outcome" },
                { value: "yes", label: "I verified a matching comparison" },
              ]}
            />
            <small>
              If totals differ or comparison is unavailable, leave this step
              open and investigate before rollout.
            </small>
          </>
        )}
        {step === "team" && (
          <Button href="/desk/settings">Team & services</Button>
        )}
        {step === "migration" &&
          (home.canImport ? (
            <Button onClick={() => go("Migration")}>Review migration</Button>
          ) : (
            <small>
              Assign this task to a clinic-wide registration manager.
            </small>
          ))}
        {step === "downtime" && home.canRegister && (
          <Button onClick={() => go("Downtime")}>Open paper register</Button>
        )}
        {step === "fields" && (
          <>
            {items.map((f, i) => (
              <div className="regLine stack" key={i}>
                <div className="regGrid">
                  <Field
                    label="Field label"
                    value={f.label}
                    maxLength={45}
                    onChange={(e) => update(i, { label: e.target.value })}
                  />
                  <Field
                    label="Type"
                    options={[
                      { value: "text", label: "Short text" },
                      { value: "date", label: "Date" },
                      { value: "choice", label: "Dropdown" },
                    ]}
                    value={f.kind}
                    onChange={(e) => update(i, { kind: e.target.value })}
                  />
                </div>
                {f.kind === "choice" && (
                  <Field
                    label="Choices separated by commas"
                    value={f.options}
                    onChange={(e) => update(i, { options: e.target.value })}
                  />
                )}
                <div className="regRow">
                  <Check
                    required={false}
                    checked={f.required}
                    onChange={(e) => update(i, { required: e.target.checked })}
                  >
                    Required
                  </Check>
                  <Button onClick={() => set(items.filter((_, j) => i !== j))}>
                    Remove
                  </Button>
                </div>
              </div>
            ))}
            {items.length < 8 && (
              <Button
                onClick={() =>
                  set([
                    ...items,
                    { label: "", kind: "text", required: false, options: "" },
                  ])
                }
              >
                Add field · {items.length}/8
              </Button>
            )}
          </>
        )}
      </Form>
    </div>
  );
}
export function Registration() {
  const [home, set] = useState(null),
    [tab, go] = useState(""),
    [error, fail] = useState("");
  async function reload() {
    fail("");
    try {
      set(await reg("home"));
    } catch (e) {
      fail(e.message);
      throw e;
    }
  }
  useEffect(() => {
    reload().catch(() => {});
  }, []);
  if (!home)
    return error ? (
      <main className="desk stack">
        {error}
        <Button href="/">Back to desk</Button>
      </main>
    ) : (
      <Opening>Opening registration…</Opening>
    );
  const tabs = [
    home.canRegister && "Patients",
    home.canImport && "Migration",
    home.canRegister && "Downtime",
    home.canSetup && "Clinic setup",
  ].filter(Boolean);
  const active = tabs.includes(tab) ? tab : tabs[0];
  return (
    <ClinicShell
      staff={home.staff}
      workspace="Registration"
      clinic={home.clinic}
      multi={home.multi}
      wards={home.wards}
      capabilities={home.capabilities}
    >
      <main className="desk stack registration">
        <div className="regRow">
          <h1>Registration</h1>
          <nav aria-label="Registration tools" className="regActions">
            {tabs.map((t) => (
              <Button
                key={t}
                primary={t === active}
                aria-pressed={t === active}
                onClick={() => go(t)}
              >
                {t}
              </Button>
            ))}
          </nav>
        </div>
        {error && <div role="alert">{error}</div>}
        {active === "Patients" && <Patients home={home} />}
        {active === "Migration" && <Migration home={home} reload={reload} />}
        {active === "Downtime" && <Downtime home={home} />}
        {active === "Clinic setup" && (
          <Setup home={home} reload={reload} go={go} />
        )}
      </main>
    </ClinicShell>
  );
}
