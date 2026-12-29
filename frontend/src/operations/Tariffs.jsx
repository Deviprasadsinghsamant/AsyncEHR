import { useState } from "react";
import { Button, Check, Field, Form } from "../shared/UI";
import { money } from "../shared/api";
import { rupees } from "./client";
import { Amount } from "./Parts";
export function Tariffs({ data, submit }) {
  const [item, set] = useState(),
    [category, choose] = useState("Laboratory");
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
              ...d,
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
                  : ["Laboratory", "Imaging", "Consultation"]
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
              defaultValue={item.department}
            />
            <Amount
              name="price"
              label="Fee (₹) · blank for pricing review"
              optional
              defaultValue={item.price == null ? "" : item.price / 100}
            />
          </div>
          {category !== "Consultation" && (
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
            </small>
          </div>
          <Button onClick={() => edit(x)}>Revise</Button>
        </article>
      ))}
    </section>
  );
}
