import { useState, useEffect } from "react";
import { Button, Form, Field } from "../shared/UI";
import { api, uuid } from "../shared/api";
import { useCommands, choices } from "../operations/client";

const first = { value: "", label: "Choose a team member" };
const people = (data, roles) =>
  Object.entries(data.people)
    .filter(([, p]) => !roles || roles.includes(p.role))
    .map(([value, p]) => ({ value, label: p.name + " · " + p.role }));

function Release({ data, module, save }) {
  return (
    <Form
      label="Record review and keep intake paused"
      submit={(d) => save("release", d)}
    >
      <p>
        Record the partner’s review before assigning access. Use references to
        training and recovery records. Leave patient information out.
      </p>
      <Field
        name="clinical"
        label="Registered clinical lead"
        options={[first, ...people(data, ["Doctor", "Dentist"])]}
      />
      <Field
        name="operations"
        label="Operations lead"
        options={[first, ...people(data)]}
      />
      <Field
        name="training"
        label="Team training record"
        multi
        maxLength={500}
      />
      <Field
        name="recovery"
        label="Recovery exercise and outcome"
        multi
        maxLength={500}
      />
      <Field
        name="evidence"
        label="Partner approval reference"
        maxLength={160}
      />
      {["device", "exchange"].includes(module) && (
        <Field
          name="resource"
          label={
            module === "device"
              ? "Registered device identifier"
              : "Sending organisation identifier"
          }
          maxLength={60}
        />
      )}
    </Form>
  );
}

function Access({ data, module, entry, save }) {
  const [member, select] = useState("");
  const expiry = entry.through?.[member];
  const covered = Object.entries(entry.through || {});
  return (
    <>
      <section className="notice">
        <strong>
          {entry.clinical} · {entry.operations}
        </strong>
        <p>Review {entry.evidence}</p>
        <small>
          {module === "wards"
            ? "Assign doctors and nurses under Ward settings. Use this form for reception and pharmacy."
            : "Assign the team here, then use Manage service to resume or pause new intake."}
        </small>
      </section>
      {covered.length > 0 && (
        <details>
          <summary>Team coverage ({covered.length})</summary>
          {covered.map(([id, date]) => (
            <div className="row" key={id}>
              <span>
                {data.people[id]?.name || "Inactive account"} ·{" "}
                {date < data.today ? "Expired" : "Through"} {date}
              </span>
              <Button onClick={() => select(id)}>Review</Button>
            </div>
          ))}
        </details>
      )}
      <Field
        label="Staff access"
        name="member"
        options={[
          first,
          ...people(data, data.roles[module]),
          ...covered
            .filter(([id]) => !data.people[id])
            .map(([value]) => ({
              value,
              label: "Inactive · " + value.slice(-6),
            })),
        ]}
        value={member}
        onChange={(e) => select(e.target.value)}
      />
      {member && (
        <div key={member} className="stack">
          {data.people[member] && (
            <Form
              label="Save access"
              submit={(d, form) =>
                save("access", {
                  member,
                  through: d.through,
                  specialties: form.getAll("specialty"),
                })
              }
            >
              <Field
                label="Coverage through"
                type="date"
                name="through"
                min={data.today}
                defaultValue={expiry || ""}
              />
              {module === "specialty" && (
                <fieldset className="stack">
                  <legend>Approved specialties</legend>
                  {data.packs.map((k) => (
                    <label key={k} className="check">
                      <input
                        type="checkbox"
                        name="specialty"
                        value={k}
                        defaultChecked={entry.specialties?.[member]?.includes(
                          k,
                        )}
                      />
                      {k}
                    </label>
                  ))}
                </fieldset>
              )}
            </Form>
          )}
          {expiry && (
            <Form
              label="Revoke access"
              submit={() => save("access", { member, through: "" })}
            >
              <small>Reassign outstanding work before revoking access.</small>
            </Form>
          )}
        </div>
      )}
    </>
  );
}

export default function HospitalSetup({ facility, revision, refresh }) {
  const [open, toggle] = useState(false),
    [data, set] = useState(),
    [error, fail] = useState(""),
    [module, choose] = useState("wards");
  const { post, busy } = useCommands(facility, "v2/hospital/setup");
  useEffect(() => {
    if (!open) return;
    let current = true;
    set(null);
    fail("");
    api("v2/hospital/setup", {
      action: "status",
      request_id: uuid(),
      data: { facility },
    })
      .then((d) => {
        if (current) set(d);
      })
      .catch((e) => {
        if (current) fail(e.message);
      });
    return () => {
      current = false;
    };
  }, [facility, revision, open]);
  async function save(action, d) {
    await post(action, { ...d, version: data.version, module });
    await refresh();
  }
  const entry = data?.modules[module];
  return (
    <section className="card stack">
      <header>
        <h2>Hospital service access</h2>
        <Button
          aria-expanded={open}
          disabled={busy}
          onClick={() => toggle(!open)}
        >
          {open ? "Close" : "Configure"}
        </Button>
      </header>
      {open && (
        <>
          {error && <p role="alert">{error}</p>}
          {!data && !error && <p role="status">Loading access…</p>}
          {data && (
            <div className="stack" inert={busy}>
              <Field
                name="module"
                label="Service"
                options={choices(
                  data.active ? data.names : { wards: data.names.wards },
                )}
                value={module}
                onChange={(e) => choose(e.target.value)}
              />
              {entry?.evidence ? (
                <Access
                  key={module + data.version}
                  {...{ data, module, entry, save }}
                />
              ) : (
                <Release key={module} {...{ data, module, save }} />
              )}
              {data.active && (
                <div className="row">
                  <Button href="/wards">Ward settings</Button>
                  {Object.keys(data.modules).some(
                    (k) => k !== "wards" && data.modules[k].evidence,
                  ) && <Button href="/hospital">Manage services</Button>}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}
