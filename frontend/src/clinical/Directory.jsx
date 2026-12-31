import { useState, useEffect } from "react";
import { CareArt } from "../shared/CareArt";
import { act, demographics } from "../shared/api";
import { Field, Form, Button, Empty } from "../shared/UI";
import { ExtraFields, extras } from "../registration/shared";
export function Directory({
  active,
  resume,
  entry,
  write,
  safe,
  open,
  doctor,
}) {
  const [people, list] = useState(null),
    [phone, set] = useState("");
  async function search(number) {
    list(null);
    const r = await act("lookup", { phone: number });
    set(number);
    list(r.people);
  }
  useEffect(() => {
    if (entry) safe(search)(entry.phone);
  }, [entry]);
  const current = active.find((x) => x.status === "In consultation");
  return (
    <>
      {doctor && current && (
        <section className="chair">
          <CareArt />
          <div className="chairInfo">
            <small>In consultation · {current.token}</small>
            <header>
              <h2>{current.name}</h2>
              <Button
                onClick={safe(() =>
                  current.patient
                    ? open(current.patient, "Consultation", current)
                    : resume(current),
                )}
              >
                Resume visit
              </Button>
            </header>
          </div>
        </section>
      )}
      <div className="grid cardPair">
        <section className="card stack">
          <h2>{entry ? "Link an existing chart" : "Find a patient"}</h2>
          <Form
            key={entry?.id}
            label="Search patients"
            submit={(d) => search(d.phone)}
          >
            <Field
              name="phone"
              label="Mobile number"
              type="tel"
              placeholder="+91"
              defaultValue={entry?.phone}
              readOnly={!!entry}
            />
          </Form>
          {people === null && !entry && (
            <p className="notice">
              Search before creating a chart. If family members share a number,
              confirm the patient's identity.
            </p>
          )}
          {people?.length === 0 && <Empty>No charts for this number.</Empty>}
          {people?.map((person) => (
            <article className="line" key={person.id}>
              <div className="grow">
                <strong>{person.name}</strong>
                <small>
                  {demographics(person)} · {person.id.slice(-6)}
                  {person.duplicateOf
                    ? " · Duplicate of " + person.duplicateOf.slice(-6)
                    : ""}
                </small>
              </div>
              <Button
                disabled={!!entry && !!person.duplicateOf}
                onClick={safe(async () => {
                  if (entry) {
                    if (
                      !confirm(
                        "Verified identity, date of birth and authority to link this visit to " +
                          person.name +
                          "?",
                      )
                    )
                      return;
                    const { chart } = await act("view", {}, person.id);
                    await act(
                      "link",
                      { entry: entry.id, verified: true },
                      person.id,
                      chart.version,
                    );
                  }
                  await open(
                    person.id,
                    entry ? "Consultation" : "Timeline",
                    entry,
                  );
                })}
              >
                {entry ? "Verify & link" : "Open"}
              </Button>
            </article>
          ))}
        </section>
        {doctor && (
          <Form
            key={entry?.id || phone}
            className="card stack"
            label={entry ? "Create & link chart" : "Create chart"}
            submit={(d) =>
              write("register", {
                ...d,
                ...extras(d),
                age: d.age ? Number(d.age) : undefined,
                entry: entry?.id,
              })
            }
          >
            <h2>New patient chart</h2>
            <Field
              name="name"
              label="Full name"
              maxLength={80}
              defaultValue={entry?.name}
            />
            <Field
              name="phone"
              label="Mobile number"
              type="tel"
              defaultValue={entry?.phone || phone}
              readOnly={!!entry}
            />
            <Field
              name="age"
              label="Age in years · optional"
              type="number"
              min="0"
              max="125"
              optional
            />
            <ExtraFields />
          </Form>
        )}
      </div>
    </>
  );
}
