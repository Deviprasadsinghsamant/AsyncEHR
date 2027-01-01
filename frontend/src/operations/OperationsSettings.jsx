import { useState, useEffect } from "react";
import { Button, Field, Form } from "../shared/UI";
import { read, useCommands } from "./client";
export function OperationsSettings({ facility, revision, refresh }) {
  const [data, set] = useState(),
    [open, toggle] = useState(false),
    [error, fail] = useState(""),
    [user, select] = useState("");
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
  }, [facility, revision, open]);
  return (
    <section className="card stack">
      <header>
        <h2>Diagnostics, billing & pharmacy access</h2>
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
            Invite operators, verifiers, finance staff and pharmacists through
            the organisation console. Access covers this facility only. A
            pharmacist also needs the pharmacy settings filled in.
          </small>
          <Field
            name="user"
            label="Team member"
            value={user}
            onChange={(e) => select(e.target.value)}
            options={[
              { value: "", label: "Choose team member" },
              ...Object.entries(data.people).map(([value, m]) => ({
                value,
                label: m.name + " · " + m.role,
              })),
            ]}
          />
          {user && (
            <Form
              key={user + data.revision}
              label="Update access"
              submit={async (d) => {
                await post("grant", {
                  user,
                  revision: data.revision,
                  through: d.through,
                });
                select("");
                await refresh();
              }}
            >
              <Field
                name="through"
                label="Through date (IST) · clear to revoke"
                type="date"
                optional
                defaultValue={data.grants[user] || ""}
              />
            </Form>
          )}
        </>
      )}
    </section>
  );
}
