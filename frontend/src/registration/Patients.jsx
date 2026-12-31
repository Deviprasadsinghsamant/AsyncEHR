import { useState, useRef } from "react";
import { Button, Field, Form, Check } from "../shared/UI";
import {
  Card,
  ExtraFields,
  extras,
  reg,
  useWrite,
  Finder,
  description,
} from "./shared";

function Relationship({ person }) {
  return (
    <Field
      name="relation"
      label={"This person is " + person.name + "’s…"}
      options={[
        { value: "", label: "Select relationship" },
        "Child",
        "Parent",
        "Guardian",
        "Dependent",
        "Sibling",
        "Spouse",
        "Other",
      ]}
    />
  );
}
const pair = (p, other) => ({
  patient: p.id,
  version: p.version,
  other: other.id,
  otherVersion: other.version,
});

function NewPatient({ draft, config, open, cancel }) {
  const write = useWrite(),
    { relative } = draft;
  return (
    <Form
      className="card stack"
      label={relative ? "Create and link" : "Create chart"}
      submit={async (d) => {
        const done = await write("create", {
          name: d.name,
          phone: d.phone,
          dob: d.dob,
          age: d.age ? Number(d.age) : null,
          ...extras(d),
          distinct: !!d.distinct,
          relative: relative?.id,
          relativeVersion: relative?.version,
          relation: d.relation,
        });
        await open(done.patient);
      }}
    >
      <div className="regRow">
        <h2>{relative ? "New family member" : "Register patient"}</h2>
        <Button onClick={cancel}>Cancel</Button>
      </div>
      <div className="regGrid">
        <Field label="Patient name" name="name" maxLength={80} />
        <Field
          label="Mobile"
          name="phone"
          defaultValue={draft.phone}
          readOnly={!relative}
          type="tel"
        />
        <Field label="Birth date · optional" name="dob" type="date" optional />
        <Field
          label="Or age in years"
          name="age"
          type="number"
          min={0}
          max={125}
          optional
        />
        <ExtraFields config={config} />
        {relative && <Relationship person={relative} />}
      </div>
      {(draft.distinct || relative) && (
        <Check name="distinct" required={!!draft.distinct}>
          I checked for an existing chart. This is a separate person.
        </Check>
      )}
    </Form>
  );
}
function Link({ p, mode, change, close }) {
  const [other, set] = useState();
  const undo = mode === "undo",
    family = mode === "family";
  return (
    <section className="card stack">
      <div className="regRow">
        <h2>
          {family
            ? "Link family"
            : undo
              ? "Restore separate chart"
              : "Compare two charts"}
        </h2>
        <Button onClick={close}>Cancel</Button>
      </div>
      {!other ? (
        <Finder
          exclude={p.id}
          select={async (row) => {
            try {
              set(await reg("profile", { patient: row.id }));
            } catch (e) {
              window.alert(e.message);
            }
          }}
        />
      ) : (
        <Form
          label={
            family ? "Link family" : undo ? "Restore chart" : "Save decision"
          }
          submit={(d) =>
            change(family ? "relate" : undo ? "undo" : d.decision, {
              ...pair(p, other),
              ...d,
            })
          }
        >
          <div className="regGrid">
            {[p, other].map((x, i) => (
              <div className="notice" key={x.id}>
                <small>{i ? "Selected" : "Current"}</small>
                <strong>{description(x)}</strong>
                <small>{x.phone}</small>
              </div>
            ))}
          </div>
          {family ? (
            <Relationship person={p} />
          ) : (
            <>
              {!undo && (
                <>
                  <p>
                    Marking a duplicate retires the current card and directs new
                    check-ins to the selected chart. Histories remain separate.
                  </p>
                  <Field
                    name="decision"
                    label="Identity decision"
                    options={[
                      { value: "", label: "Choose…" },
                      { value: "distinct", label: "Different people" },
                      {
                        value: "duplicate",
                        label:
                          "Use " +
                          other.name +
                          " · " +
                          other.id.slice(-6) +
                          " instead",
                      },
                    ]}
                  />
                </>
              )}
              <Field
                name="reason"
                label="How did you verify this?"
                maxLength={300}
              />
            </>
          )}
        </Form>
      )}
    </section>
  );
}

function Profile({ p, open, config, create }) {
  const [mode, set] = useState(""),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  const write = useWrite();
  async function change(action, data = {}) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      await write(action, { patient: p.id, version: p.version, ...data });
      await open(p.id);
      set("");
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  const duplicate = !!p.duplicateOf;
  return (
    <div className="stack">
      <section className="card stack">
        <div className="regRow">
          <div>
            <h2>{p.name}</h2>
            <small>
              {p.phone} · {p.id.slice(-6).toUpperCase()}
              {p.source ? " · " + p.source : ""}
            </small>
          </div>
          <Button onClick={() => open(p.id)}>Refresh</Button>
        </div>
        {p.fields.length > 0 && (
          <dl className="regGrid">
            {p.fields.map((f) => (
              <div key={f.label}>
                <dt>{f.label}</dt>
                <dd>{f.value}</dd>
              </div>
            ))}
          </dl>
        )}
        {p.review && (
          <small>
            Last review ·{" "}
            {
              {
                duplicate: "Duplicate",
                distinct: "Different people",
                undo: "Restored",
              }[p.review.decision]
            }{" "}
            · {p.review.other.slice(-6)}
          </small>
        )}
        <div className="regActions">
          {duplicate ? (
            <>
              <Button primary onClick={() => open(p.duplicateOf)}>
                Preferred chart · {p.duplicateOf.slice(-6)}
              </Button>
              <Button onClick={() => set("undo")}>Undo decision</Button>
            </>
          ) : (
            <>
              {config.fields.length > 0 && (
                <Button onClick={() => set("details")}>Edit details</Button>
              )}
              <Button onClick={() => set("compare")}>Review duplicate</Button>
            </>
          )}
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </section>
      {mode === "details" ? (
        <Form
          className="card stack"
          label="Save registration details"
          submit={(d) => change("details", extras(d))}
        >
          <ExtraFields config={config} values={p.fields} />
          <Button onClick={() => set("")}>Cancel</Button>
        </Form>
      ) : (
        mode && (
          <Link
            key={mode}
            p={p}
            mode={mode}
            change={change}
            close={() => set("")}
          />
        )
      )}
      {!duplicate && (
        <>
          <section className="card stack">
            <h2>Family & dependents</h2>
            <small>
              These relationships do not give access to records or portal
              accounts.
            </small>
            {p.family.map((other) => (
              <div className="regRow" key={other.id}>
                <Button onClick={() => open(other.id)}>
                  {other.relation} · {description(other)}
                </Button>
                <Button
                  disabled={busy}
                  onClick={() => {
                    if (confirm("Remove this link from both profiles?"))
                      change("unlink", pair(p, other));
                  }}
                >
                  Unlink
                </Button>
              </div>
            ))}
            <div className="regActions">
              <Button onClick={() => set("family")}>Link existing</Button>
              <Button onClick={() => create({ phone: p.phone, relative: p })}>
                New family member
              </Button>
            </div>
          </section>
          <section className="card stack">
            <h2>Patient card</h2>
            {p.card ? (
              <Card person={p} />
            ) : (
              <small>
                Issue a QR code for faster check-in. The code cannot sign in to
                the portal.
              </small>
            )}
            <div className="regActions">
              <Button
                primary
                disabled={busy}
                onClick={() => {
                  if (
                    !p.card ||
                    confirm("Replace and invalidate the old card?")
                  )
                    change("issue");
                }}
              >
                {p.card ? "Replace card" : "Issue card"}
              </Button>
              {p.card && (
                <>
                  <Button onClick={() => window.print()}>Print</Button>
                  <Button
                    disabled={busy}
                    onClick={() => {
                      if (confirm("Deactivate this card?")) change("revoke");
                    }}
                  >
                    Revoke
                  </Button>
                </>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
export function Patients({ home }) {
  const [person, set] = useState(),
    [draft, create] = useState(),
    [error, fail] = useState("");
  const request = useRef(0);
  async function open(patient) {
    const id = ++request.current;
    fail("");
    try {
      const result = await reg("profile", { patient });
      if (request.current === id) {
        set(result);
        create(null);
      }
    } catch (e) {
      if (request.current === id) fail(e.message);
    }
  }
  return (
    <div className="regColumns">
      <section className="card stack">
        <h2>Patient search</h2>
        <Finder
          select={(p) => open(p.id)}
          create={(phone, distinct) => {
            request.current++;
            create({ phone, distinct });
          }}
        />
        {error && <p role="alert">{error}</p>}
      </section>
      {draft ? (
        <NewPatient
          key={draft.phone}
          draft={draft}
          config={home.config}
          open={open}
          cancel={() => create(null)}
        />
      ) : person ? (
        <Profile
          key={person.id + ":" + person.version}
          p={person}
          open={open}
          create={create}
          config={home.config}
        />
      ) : (
        <div className="card stack">
          <h2>Find or register a patient</h2>
          <p>
            Start with their mobile number. Check family members who share a
            number, review duplicates or issue a patient card.
          </p>
        </div>
      )}
    </div>
  );
}
