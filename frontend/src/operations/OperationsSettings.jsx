import { useState, useEffect } from "react";
import { Button, Field, Form } from "../shared/UI";
import { dateText } from "../shared/api";
import { roleName } from "../shared/jobs";
import { read, useCommands } from "./client";
export function OperationsSettings({ facility, revision, refresh }) {
  const [data, set] = useState(),
    [open, toggle] = useState(false),
    [error, fail] = useState(""),
    [user, select] = useState(""),
    [work, choose] = useState(""),
    [count, again] = useState(0);
  const { post } = useCommands(facility);
  useEffect(() => {
    if (!open) return;
    let live = true;
    read("grants", { facility })
      .then((d) => {
        if (live) set(d);
      })
      .catch((e) => fail(e.message));
    return () => (live = false);
  }, [facility, revision, open, count]);
  const person = data?.people[user];
  const options = person
    ? [...(person.dated ? [person.role] : []), ...person.choices]
    : [];
  const job = options.includes(work) ? work : options[0];
  const until =
    person && (job === person.role ? data.grants[user] : person.jobs[job]);
  const extra = Object.entries(data?.people || {}).flatMap(([id, m]) =>
    Object.entries(m.jobs).map(([name, through]) => ({ id, m, name, through })),
  );
  return (
    <section className="card stack">
      <header>
        <h2>Who does what</h2>
        <Button onClick={() => toggle(!open)}>
          {open ? "Close" : "Configure"}
        </Button>
      </header>
      {error && <p role="alert">{error}</p>}
      {open && data && (
        <>
          <p>
            {data.enabled
              ? "Tests and billing are active for new visits."
              : "After assignment a finance supervisor must review tariffs and activate this facility in Billing."}
          </p>
          <small>
            One person can do several jobs here, until the date you choose. A
            manager already covers the front desk and billing. Invite new staff
            through the organisation console.
          </small>
          {extra.length > 0 && (
            <div className="stack">
              <h3>Extra work</h3>
              {extra.map(({ id, m, name, through }) => (
                <article className="line" key={id + name}>
                  <div className="grow">
                    <strong>{m.name}</strong>
                    <small>
                      {roleName(m.role)}, also {name} · until{" "}
                      {dateText(through)}
                    </small>
                  </div>
                  <Button
                    onClick={() => {
                      select(id);
                      choose(name);
                    }}
                  >
                    Change
                  </Button>
                </article>
              ))}
            </div>
          )}
          <Field
            name="user"
            label="Team member"
            value={user}
            onChange={(e) => select(e.target.value)}
            options={[
              { value: "", label: "Choose team member" },
              ...Object.entries(data.people).map(([value, m]) => ({
                value,
                label: m.name + " · " + roleName(m.role),
              })),
            ]}
          />
          {person && (
            <>
              <Field
                name="job"
                label="Work"
                value={job}
                onChange={(e) => choose(e.target.value)}
                options={options}
              />
              {job === "Pharmacist" && person.role !== "Pharmacist" && (
                <small>
                  Only a registered pharmacist may sell medicines. A doctor may
                  supply their own patients where the drug rules allow it.
                </small>
              )}
              <Form
                key={user + job + data.revision + count}
                label="Save"
                submit={async (d) => {
                  await post("grant", {
                    user,
                    job,
                    revision: data.revision,
                    through: d.through,
                  });
                  select("");
                  again((n) => n + 1);
                  await refresh();
                }}
              >
                <Field
                  name="through"
                  label="Last day · clear to remove this work"
                  type="date"
                  optional
                  defaultValue={until || ""}
                />
              </Form>
            </>
          )}
        </>
      )}
    </section>
  );
}
