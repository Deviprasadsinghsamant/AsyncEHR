import { useState } from "react";
import { Button, Empty, Field, Form } from "../shared/UI";
import { money } from "../shared/api";
import { Prescription } from "../clinical/Prescription";
import { PlanEditor } from "./PlanEditor";
import { blankPlan, total } from "./plan";

export function Templates({ catalog, write, back, safe }) {
  const [plan, set] = useState(null);
  const active = (catalog.plans || []).filter((x) => x.active);
  const patch = (attrs) => set((old) => ({ ...old, ...attrs }));
  return (
    <section className="stack">
      <header>
        <h2>Clinic treatment plans</h2>
        <Button
          onClick={() => {
            if (!plan || confirm("Discard unsaved template changes?")) back();
          }}
        >
          Back to catalogue
        </Button>
      </header>
      {!plan ? (
        <section className="stack card">
          <p>
            Create a reusable starting point. Using a plan in a consultation
            creates a separate patient copy.
          </p>
          <Button primary icon="plus" onClick={() => set(blankPlan())}>
            New treatment plan
          </Button>
          {!active.length && <Empty>No clinic templates yet.</Empty>}
          {active.map((x) => (
            <article className="line" key={x.id}>
              <div className="grow">
                <strong>{x.name}</strong>
                <small>
                  {x.sessions.length} sittings · {x.rx.length} medicines ·{" "}
                  {x.tests.length} investigations · {money(total(x.lines))}
                </small>
              </div>
              <div className="row">
                <Button onClick={() => set(structuredClone(x))}>Edit</Button>
                <Button
                  onClick={() =>
                    set({
                      ...structuredClone(x),
                      id: undefined,
                      name: x.name + " copy",
                    })
                  }
                >
                  Duplicate
                </Button>
                <Button
                  onClick={safe(
                    () =>
                      confirm(
                        "Archive this plan for future visits? Existing patient copies will remain.",
                      ) &&
                      write("catalogue-change", {
                        revision: catalog.version,
                        kind: "plans",
                        retire: x.id,
                      }),
                  )}
                >
                  Archive
                </Button>
              </div>
            </article>
          ))}
        </section>
      ) : (
        <>
          <section className="card stack">
            <h2>{plan.id ? "Edit template" : "New template"}</h2>
            <p>
              Shared with clinic dentists. Keep patient details out of this
              template.
            </p>
            <Field
              label="Treatment plan name"
              maxLength={100}
              value={plan.name}
              onChange={(e) => patch({ name: e.target.value })}
            />
            <PlanEditor value={plan} update={set} catalog={catalog} />
          </section>
          <section className="card stack">
            <h2>Tests & imaging</h2>
            {plan.tests.map((x, i) => (
              <div key={i} className="line">
                <strong className="grow">{x}</strong>
                <Button
                  onClick={() =>
                    patch({ tests: plan.tests.filter((_, n) => n !== i) })
                  }
                >
                  Remove
                </Button>
              </div>
            ))}
            <Form
              label="Add investigation"
              submit={(d, f, t) => {
                const item = d.category + " · " + d.name.trim();
                if (
                  !d.name.trim() ||
                  plan.tests.some((x) => x.toLowerCase() === item.toLowerCase())
                )
                  throw Error("Choose a different test.");
                patch({ tests: [...plan.tests, item] });
                t.reset();
              }}
            >
              <div className="grid">
                <Field
                  name="category"
                  label="Type"
                  options={["Laboratory", "Imaging", "Chairside"]}
                />
                <Field name="name" label="Test or scan" maxLength={100} />
              </div>
            </Form>
          </section>
          <Prescription
            template
            key={plan.id || "new"}
            items={plan.rx}
            update={(rx) => patch({ rx })}
            catalog={catalog}
            write={write}
          />
          <Form
            className="card stack"
            label={plan.id ? "Save new version" : "Save clinic template"}
            submit={async () => {
              if (!plan.name.trim()) throw Error("Give the plan a name.");
              await write("catalogue-change", {
                ...plan,
                kind: "plans",
                replace: plan.id,
                revision: catalog.version,
                rx: plan.rx.map((x) => ({ ...x, id: x.medicine.id })),
              });
              set(null);
            }}
          >
            <p>
              Review all fees, medicines, directions and visits before saving.
              Future changes only affect newly applied plans.
            </p>
            <Button
              onClick={() => {
                if (confirm("Discard this edit?")) set(null);
              }}
            >
              Cancel editing
            </Button>
          </Form>
        </>
      )}
    </section>
  );
}
