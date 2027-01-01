import { useState } from "react";
import { Button, Field, Form, Modal } from "../shared/UI";
import { variant } from "./medicineFields";

const same = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();
const directions = (d) =>
  d &&
  [d.dose, d.route, d.timing, d.duration, d.quantity, d.directions]
    .filter(Boolean)
    .join(" · ");

/** What a set would add to this visit. Items already there are left alone. */
export function preview(set, draft, catalog) {
  const tests = set.tests.map((x) => ({
    ...x,
    there: (draft.tests || []).some((t) => same(t, x.name)),
  }));
  const medicines = set.medicines
    .map((id) => catalog.medicines.find((m) => m.id === id && m.active))
    .filter(Boolean)
    .map((medicine) => ({
      medicine,
      preset: catalog.presets?.[medicine.id],
      there: draft.rx.some((x) => x.medicine.id === medicine.id),
    }));
  return {
    tests,
    medicines,
    advice: set.advice,
    adviceThere: !!set.advice && (draft.advice || "").includes(set.advice),
    retired: set.medicines.length - medicines.length,
  };
}

/** Add the ticked items. Nothing already written is changed or removed. */
export function merge(draft, chosen, services = []) {
  const listed = (name) => services.some((s) => same(s.name, name));
  const advice = [draft.advice?.trim(), chosen.advice]
    .filter(Boolean)
    .join("\n");
  return {
    ...draft,
    tests: [...(draft.tests || []), ...chosen.tests.map((x) => x.name)],
    orderDetails: [
      ...(draft.orderDetails || []),
      ...chosen.tests
        .filter((x) => !listed(x.name))
        .map((x) => ({ name: x.name, category: x.category })),
    ],
    rx: [
      ...draft.rx,
      ...chosen.medicines.map(({ medicine, preset }) => ({
        dose: "",
        route: medicine.route || "",
        timing: "",
        duration: "",
        quantity: "",
        directions: "",
        ...preset,
        medicine,
        id: medicine.id,
      })),
    ],
    ...(chosen.advice ? { advice } : {}),
  };
}

export function OrderSets({ catalog, draft, replace, services }) {
  const [selected, open] = useState(null),
    [q, type] = useState(""),
    [message, note] = useState("");
  const sets = (catalog?.sets || []).filter((x) => x.active);
  if (!sets.length) return null;
  const shown = sets.filter((x) =>
    [x.name, x.use].join(" ").toLowerCase().includes(q.trim().toLowerCase()),
  );
  const plan = selected && preview(selected, draft, catalog);
  const tick = (name, there, label, detail, on = true) => (
    <label className="check" key={name}>
      <input
        type="checkbox"
        name={name}
        defaultChecked={on && !there}
        disabled={there}
      />
      <span>
        {label}
        <small>{there ? "Already in this visit" : detail}</small>
      </span>
    </label>
  );
  return (
    <section className="card stack orderSets">
      <h2>Order sets</h2>
      {sets.length > 8 && (
        <Field
          name="set"
          type="search"
          label="Find a set"
          optional
          value={q}
          onChange={(e) => type(e.target.value)}
        />
      )}
      <div className="row">
        {shown.slice(0, 12).map((x) => (
          <Button
            key={x.id}
            onClick={() => {
              note("");
              open(x);
            }}
          >
            {x.name}
          </Button>
        ))}
      </div>
      {message && <small role="status">{message}</small>}
      {plan && (
        <Modal title={selected.name} close={() => open(null)}>
          <Form
            label="Add ticked items"
            submit={(d) => {
              const chosen = {
                tests: plan.tests.filter((x, i) => !x.there && d["test-" + i]),
                medicines: plan.medicines.filter(
                  (x, i) => !x.there && d["medicine-" + i],
                ),
                advice: d.advice ? plan.advice : "",
              };
              const count = chosen.tests.length + chosen.medicines.length;
              if (!count && !chosen.advice)
                throw Error("Tick at least one item.");
              const next = merge(draft, chosen, services);
              if (next.tests.length > 20 || next.rx.length > 20)
                throw Error("A visit holds up to 20 tests and 20 medicines.");
              if ((next.advice || "").length > 3000)
                throw Error("The advice is too long. Shorten it first.");
              replace(next);
              open(null);
              note(
                "Added from " +
                  selected.name +
                  ". Check every test, medicine and direction before signing.",
              );
            }}
          >
            {selected.use && <p>{selected.use}</p>}
            {plan.tests.length > 0 && (
              <fieldset className="stack setItems">
                <legend>Tests</legend>
                {plan.tests.map((x, i) =>
                  tick("test-" + i, x.there, x.name, x.category),
                )}
              </fieldset>
            )}
            {plan.medicines.length > 0 && (
              <fieldset className="stack setItems">
                <legend>Medicines</legend>
                {plan.medicines.map((x, i) =>
                  tick(
                    "medicine-" + i,
                    x.there,
                    variant(x.medicine),
                    directions(x.preset) ||
                      "No directions yet. Add them before signing.",
                    false,
                  ),
                )}
                <small>
                  Medicines are not ticked for you. Tick only what this patient
                  needs.
                </small>
              </fieldset>
            )}
            {plan.advice && (
              <fieldset className="stack setItems">
                <legend>Advice</legend>
                {tick("advice", plan.adviceThere, plan.advice)}
              </fieldset>
            )}
            {plan.retired > 0 && (
              <small>
                {plan.retired} medicine{plan.retired > 1 ? "s are" : " is"} no
                longer in the clinic list.
              </small>
            )}
            <small>
              Based on {selected.basis} · {selected.author}
            </small>
          </Form>
        </Modal>
      )}
    </section>
  );
}
