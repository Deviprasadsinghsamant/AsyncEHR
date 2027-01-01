import { useState } from "react";
import { Button, Check, Field, Form } from "../shared/UI";
import { money } from "../shared/api";
import { rupees } from "./client";
import { Amount } from "./Parts";
export function Tariffs({ data, submit }) {
  const [item, set] = useState(),
    [category, choose] = useState("Laboratory");
  const offered = Object.values(data.catalog.items).filter(
    (x) => x.active && ["Laboratory", "Imaging"].includes(x.category),
  );
  function edit(x) {
    set(x);
    choose(x?.category || "Laboratory");
  }
  return (
    <section className="card stack">
      <header>
        <h2>Facility tariffs · v{data.catalog.version}</h2>
        <Button onClick={() => edit({})}>Add service</Button>
      </header>
      {data.enabled && (
        <details>
          <summary>
            {data.paused ? "Paused for new visits" : "Active for new visits"}
          </summary>
          <Form
            label={
              data.paused ? "Resume for new visits" : "Pause for new visits"
            }
            submit={() =>
              submit("rollout", { paused: !data.paused, version: data.version })
            }
          >
            <small>
              Existing visits, orders and accounts stay available. Paused visits
              use the earlier text-only test list and do not create automatic
              charges.
            </small>
          </Form>
        </details>
      )}
      {!data.enabled && (
        <Form
          label="Activate diagnostics & billing"
          submit={() =>
            submit("activate", { approved: true, version: data.version })
          }
        >
          <p>
            Charges begin on finished consultations and performed in-house tests
            for new visits. Directory fees apply when a consultation has no
            tariff. Missing fees require pricing review. Services are self-pay
            in INR with no additional tax. Review the facility's fees, staffing
            and approval process first.
          </p>
          <Check name="approved">I approve these rules for this facility</Check>
        </Form>
      )}
      {item && (
        <Form
          key={item.code || "new"}
          label="Publish tariff"
          submit={(d) =>
            submit("tariff", {
              ...Object.fromEntries(
                Object.entries(d).filter(([k]) => !k.startsWith("test-")),
              ),
              ...(category === "Package"
                ? {
                    includes: offered
                      .filter((x) => d["test-" + x.code])
                      .map((x) => x.code),
                  }
                : {}),
              version: data.catalog.version,
              price: d.price === "" ? null : rupees(d.price),
              retire: !!d.retire,
            })
          }
        >
          <div className="grid">
            <Field
              name="code"
              label="Stable service code"
              readOnly={!!item.code}
              defaultValue={item.code}
              maxLength={32}
            />
            <Field
              name="category"
              label="Type"
              options={
                item.code
                  ? [item.category]
                  : ["Laboratory", "Imaging", "Consultation", "Package"]
              }
              value={category}
              onChange={(e) => choose(e.target.value)}
            />
            <Field
              name="name"
              label="Service name"
              maxLength={120}
              defaultValue={item.name}
            />
            {category === "Consultation" && (
              <Field
                name="service"
                label="Consultation"
                options={data.services}
                defaultValue={item.service}
              />
            )}
            <Field
              name="department"
              label="Performing department"
              maxLength={80}
              defaultValue={
                item.department ||
                (category === "Package" ? "Health check" : "")
              }
            />
            <Amount
              name="price"
              label={
                category === "Package"
                  ? "Price for the whole package (₹)"
                  : "Fee (₹) · blank for pricing review"
              }
              optional={category !== "Package"}
              defaultValue={item.price == null ? "" : item.price / 100}
            />
          </div>
          {category === "Package" && (
            <fieldset className="packageTests">
              <legend>Tests in this package</legend>
              {offered.map((x) => (
                <Check
                  key={x.code}
                  name={"test-" + x.code}
                  required={false}
                  defaultChecked={item.includes?.includes(x.code)}
                >
                  {x.name} · {x.price == null ? "No fee yet" : money(x.price)}
                </Check>
              ))}
              {!offered.length && (
                <small>Add your laboratory tests and scans first.</small>
              )}
            </fieldset>
          )}
          {category === "Package" && (
            <Field
              name="requirements"
              label="What the patient should do before coming"
              maxLength={240}
              optional
              defaultValue={item.requirements}
            />
          )}
          {!["Consultation", "Package"].includes(category) && (
            <>
              <Field
                name="requirements"
                label="Fulfilment requirements"
                maxLength={240}
                optional
                defaultValue={item.requirements}
              />
              <Field
                name="template"
                label="Reporting template"
                multi
                optional
                maxLength={400}
                defaultValue={item.template}
              />
            </>
          )}
          {item.code && (
            <Check name="retire" required={false} defaultChecked={!item.active}>
              Retire for future work
            </Check>
          )}
          <Button onClick={() => edit(null)}>Cancel</Button>
        </Form>
      )}
      {Object.values(data.catalog.items).map((x) => (
        <article className="task" key={x.code}>
          <div>
            <b>
              {x.name} · {x.price == null ? "Needs pricing" : money(x.price)}
            </b>
            <small>
              {x.code} · {x.category} · v{x.version} ·{" "}
              {x.active ? "Active" : "Retired"}
              {x.includes && " · " + x.includes.length + " tests"}
            </small>
          </div>
          <Button onClick={() => edit(x)}>Revise</Button>
        </article>
      ))}
    </section>
  );
}
