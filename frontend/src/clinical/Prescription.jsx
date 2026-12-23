import { PrescriptionFields } from "./PrescriptionFields";
import { useMemo, useState, useEffect, useRef } from "react";
import { medicineIndex, searchMedicines } from "./search";
import { Button, Field, Form, Modal } from "../shared/UI";
import { NewItem } from "./NewItem";
import { variant } from "./medicineFields";
export function Prescription({
  items,
  update,
  catalog,
  write,
  suggestion,
  children,
  template = false,
}) {
  const index = useMemo(() => medicineIndex(catalog.medicines), [catalog]);
  const [q, set] = useState(""),
    [medicine, choose] = useState(),
    [add, show] = useState(false);
  const section = useRef();
  const [editing, edit] = useState(null);
  function closeMedicine() {
    choose(null);
    edit(null);
  }
  useEffect(() => {
    if (!suggestion) return;
    if (suggestion.id) {
      const match = catalog.medicines.find(
        (m) => m.active && m.id === suggestion.id,
      );
      if (match) choose(match);
      return;
    }
    const matches = searchMedicines(index, suggestion.name, 2);
    if (
      matches.length === 1 &&
      matches[0].name.trim().toLowerCase() ===
        suggestion.name.trim().toLowerCase()
    )
      choose(matches[0]);
    else {
      set(suggestion.name);
      section.current.scrollIntoView({ block: "center" });
    }
  }, [suggestion]);
  return (
    <section id="prescription" ref={section} className="card stack">
      <header>
        <h2>{template ? "Default medicines" : "Prescription"}</h2>
        {!template && (
          <Button icon="plus" onClick={() => show(true)}>
            New medicine
          </Button>
        )}
      </header>
      {children}
      {items.map((x, i) => (
        <div key={i} className="line">
          <div className="grow">
            <strong>{variant(x.medicine)}</strong>
            <p>
              {[
                x.dose,
                x.route,
                x.timing,
                x.duration,
                x.quantity,
                x.directions,
              ].join(" · ")}
            </p>
          </div>
          <Button
            onClick={() => {
              edit(i);
              choose(x.medicine);
            }}
          >
            Edit
          </Button>
          <Button onClick={() => update(items.filter((_, j) => j !== i))}>
            Remove
          </Button>
        </div>
      ))}
      <Field
        name="medicine"
        label="Search clinic medicines"
        placeholder="Name, ingredient, strength or alias"
        autoComplete="off"
        type="search"
        value={q}
        onChange={(e) => set(e.target.value)}
        optional
      />
      {q && (
        <div className="results">
          {searchMedicines(index, q).map((m) => (
            <Button
              key={m.id}
              onClick={() => {
                choose(m);
                set("");
              }}
            >
              {variant(m)}
            </Button>
          ))}
          {!searchMedicines(index, q).length && (
            <p>No active match. Add a medicine to the catalogue.</p>
          )}
        </div>
      )}
      {medicine && (
        <Modal
          title={
            editing !== null
              ? "Edit directions"
              : template
                ? "Add default medicine"
                : "Add to prescription"
          }
          close={closeMedicine}
        >
          <Form
            label={editing !== null ? "Save directions" : "Add medicine"}
            submit={(d) => {
              if (editing !== null)
                update(
                  items.map((x, i) => (i === editing ? { ...x, ...d } : x)),
                );
              else update([...items, { ...d, medicine, id: medicine.id }]);
              closeMedicine();
            }}
          >
            <strong>{variant(medicine)}</strong>
            <PrescriptionFields
              medicine={medicine}
              values={editing === null ? null : items[editing]}
            />
          </Form>
        </Modal>
      )}
      {add && (
        <Modal title="New medicine" close={() => show(false)}>
          <NewItem
            catalog={catalog}
            write={write}
            kind="medicines"
            done={() => show(false)}
          />
        </Modal>
      )}
    </section>
  );
}
