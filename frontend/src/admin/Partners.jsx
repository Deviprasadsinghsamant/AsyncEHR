import { useState } from "react";
import { api, dateText } from "../shared/api";
import { Button, Field, Check, Form } from "../shared/UI";

function Directory({ clinic, site }) {
  const [book, set] = useState(null),
    [busy, lock] = useState(false),
    [error, fail] = useState("");
  const items = Object.values(book?.items || {});
  async function run(action, d = {}) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      set(
        await api("admin", {
          action: "partners-" + action,
          clinic,
          facility: site,
          revision: book?.revision,
          ...d,
        }),
      );
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  return (
    <section className="card stack">
      <div className="bridgeActions">
        <h2>Approved partners</h2>
        <Button disabled={busy} onClick={() => run("list")}>
          {book ? "Refresh" : "Load partners"}
        </Button>
      </div>
      <small>
        Use the codes agreed with the recipient. Register the reverse pairing at
        a partner facility. No information is sent automatically.
      </small>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {book && (
        <>
          {items.length === 0 && (
            <p className="notice">No partners registered for this site.</p>
          )}
          {items.map((x) => (
            <article className="bridgeItem" key={x.partner}>
              <div>
                <strong>
                  {x.name} · {x.active ? "Active" : "Paused"}
                </strong>
                <small>
                  {x.kind} · {x.local} → {x.partner}
                </small>
                <small>
                  {dateText(x.at)} · {x.evidence}
                </small>
              </div>
              <Form
                label={x.active ? "Pause exchange" : "Resume exchange"}
                submit={(d) =>
                  run("status", { ...d, partner: x.partner, active: !x.active })
                }
              >
                <Field
                  label="Change reference"
                  name="evidence"
                  maxLength={64}
                />
              </Form>
            </article>
          ))}
          <Form
            key={book.revision}
            label="Add partner"
            submit={(d) =>
              run("add", { ...d, confirmed: d.confirmed === "on" })
            }
          >
            <h3>Register a partner</h3>
            <div className="bridgeGrid">
              <Field
                name="kind"
                label="Exchange type"
                options={[
                  { label: "External laboratory", value: "Lab" },
                  { label: "Partner facility", value: "Facility" },
                ]}
              />
              <Field name="name" label="Display name" maxLength={80} />
              <Field
                name="local"
                label="Our facility code"
                readOnly={!!items.length}
                defaultValue={items[0]?.local || ""}
                maxLength={64}
              />
              <Field name="partner" label="Partner code" maxLength={64} />
              <Field
                name="evidence"
                label="Agreement reference"
                maxLength={64}
              />
            </div>
            <small>
              Use codes of 2–64 letters, digits, dots, underscores or dashes.
              Codes are saved in uppercase. Keep approval documents outside this
              directory.
            </small>
            <Check name="confirmed">
              I verified the recipient, agreed format and transfer channel.
            </Check>
            <small>
              Pausing stops new exchanges with this recipient. Review
              outstanding work and arrange follow-up before pausing.
            </small>
          </Form>
        </>
      )}
    </section>
  );
}
export function Partners({ data, back }) {
  const [site, select] = useState(data.facilities[0]?.id);
  return (
    <div className="bridge stack">
      <div className="bridgeActions">
        <Button onClick={back}>Clinics</Button>
        <h1>Partner connections</h1>
      </div>
      <strong>{data.clinics.find((x) => x.id === data.selected)?.name}</strong>
      {site ? (
        <>
          <Field
            options={data.facilities.map((x) => ({
              value: x.id,
              label: x.name,
            }))}
            label="Facility"
            value={site}
            onChange={(e) => select(e.target.value)}
          />
          <Directory key={site} clinic={data.selected} site={site} />
        </>
      ) : (
        <p className="notice">Choose a clinic with an active facility first.</p>
      )}
    </div>
  );
}
