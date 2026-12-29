import { useState } from "react";
import { Button, Field, Modal, Form } from "../shared/UI";
import { indications } from "./suggestions";
import { variant } from "./medicineFields";
import { medicineIndex, searchMedicines } from "./search";

export function SuggestionLinks({
  general,
  options,
  context,
  select,
  navigate,
  hasCatalogue,
}) {
  return (
    <div className="stack">
      {options.reviewedByGroq && (
        <strong>Groq suggestions for clinician review</strong>
      )}
      {!general && (
        <Field
          label="Suggestion context · optional"
          optional
          options={indications}
          value={context}
          onChange={(e) => select(e.target.value)}
        />
      )}
      {options.medicines.length > 0 && (
        <div>
          <strong>Medicine suggestions</strong>
          <p>{options.medicines.map((m) => m.name).join(" / ")}</p>
        </div>
      )}
      {options.tests.length > 0 && (
        <div>
          <strong>Tests and imaging</strong>
          <p>{options.tests.map((m) => m.name).join(" / ")}</p>
        </div>
      )}
      <div className="assistJump">
        {[
          ["prescription", "Medicines", options.medicines],
          ["investigations", "Tests & imaging", options.tests],
        ].map(([id, label, items]) => (
          <Button
            key={id}
            icon="pulse"
            disabled={id === "prescription" && !hasCatalogue}
            onClick={() => navigate(id)}
          >
            {label} · {items.length}
          </Button>
        ))}
      </div>
      {!options.medicines.length && !options.tests.length && (
        <small>
          {options.reviewedByGroq
            ? "No eligible options returned. Check the consultation and history."
            : "Enter clinical findings or choose a context for local reference options."}
        </small>
      )}
    </div>
  );
}

export function SuggestionPanel({
  general,
  options,
  medication = false,
  context,
  select,
  catalog,
  items,
  add,
  write,
}) {
  const [pending, review] = useState();
  const rows = medication ? options.medicines : options.tests;
  const added = (row) =>
    items.some((x) =>
      medication
        ? row.id
          ? x.medicine.id === row.id
          : x.medicine.name.toLowerCase() === row.name.toLowerCase()
        : x.toLowerCase() === row.name.toLowerCase(),
    );
  function choose(row) {
    if (
      row.id ||
      searchMedicines(medicineIndex(catalog.medicines), row.name, 1).length
    ) {
      add({ id: row.id, name: row.name });
      return;
    }
    const choices = catalog.medicines.filter(
      (m) =>
        m.pending &&
        (m.name.toLowerCase() === row.name.toLowerCase() ||
          m.name.toLowerCase().startsWith(row.name.toLowerCase() + " ")),
    );
    if (choices.length) review(choices);
    else add({ name: row.name });
  }
  return (
    <div className="assistBox">
      <h3>
        {medication ? "Medicine suggestions" : "Suggested tests & imaging"} ·{" "}
        {rows.length}
      </h3>
      {!general && (
        <Field
          label={medication ? "Medicine context" : "Investigation context"}
          optional
          value={context}
          options={indications}
          onChange={(e) => select(e.target.value)}
        />
      )}
      {!rows.length && (
        <p className="assistDisclaimer">
          {medication
            ? "No matching medicine. Select a clinical context or search the active catalogue below."
            : "No matching test. Choose a relevant context or add a test manually."}
        </p>
      )}
      {medication &&
        options.warnings.map((w) => (
          <p key={w} className="notice">
            {w}
          </p>
        ))}
      {rows.length > 0 && (
        <p className="assistDisclaimer">
          {medication
            ? "Check indications, allergies, interactions and contraindications. Options are independent. No automatic safety clearance."
            : "Check indications and prior results. Adding a test records it in the visit only."}
        </p>
      )}
      {rows.map((row) => {
        const done = added(row);
        const selected =
          row.id && catalog?.medicines.find((m) => m.id === row.id);
        const label = selected ? variant(selected) : row.name;
        return (
          <article key={row.kind + row.name + row.id}>
            <div>
              <small>
                {row.kind} ·{" "}
                {row.url ? (
                  <a href={row.url} target="_blank" rel="noreferrer">
                    {row.source} reference ↗
                  </a>
                ) : (
                  row.source
                )}
              </small>
              <strong>{label}</strong>
              <small>{row.reason}</small>
            </div>
            <Button
              icon={done ? "done" : "plus"}
              disabled={done}
              aria-label={(done ? "Added " : "Add ") + label}
              onClick={() => (medication ? choose(row) : add(row.name))}
            >
              {done ? "Added" : "Add"}
            </Button>
          </article>
        );
      })}
      {pending && (
        <Modal title="Review a catalogue item" close={() => review(null)}>
          <Form
            label="Verify & activate for clinic"
            submit={async (d) => {
              await write("catalogue-change", {
                kind: "medicines",
                revision: catalog.version,
                activate: d.product,
                verified: true,
              });
              const chosen = pending.find((x) => x.id === d.product);
              review(null);
              add({ id: chosen.id, name: chosen.name });
            }}
          >
            <p>
              No matching active product. These imported presentations require
              local review. Activation changes the shared catalogue. Verify the
              local product, strength, availability and safety. Activation opens
              the directions form.
            </p>
            <Field
              name="product"
              label="Presentation"
              options={[
                { value: "", label: "Choose a presentation" },
                ...pending.map((x) => ({ value: x.id, label: x.name })),
              ]}
            />
          </Form>
        </Modal>
      )}
    </div>
  );
}
