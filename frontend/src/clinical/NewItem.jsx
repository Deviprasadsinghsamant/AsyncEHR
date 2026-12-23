import { useState } from "react";
import { Field, Form } from "../shared/UI";
import { paise } from "../shared/api";
import { PrescriptionFields } from "./PrescriptionFields";
import { forms, routes } from "./medicineFields";
export function NewItem({ catalog, kind, write, done, initial = "" }) {
  const [generation, reset] = useState(0);
  return (
    <Form
      key={generation}
      className="stack"
      label={
        kind === "medicines"
          ? "Save medicine"
          : kind === "tests"
            ? "Save test"
            : "Save procedure"
      }
      submit={async (d, f, t) => {
        if (kind === "medicines") {
          const { dose, timing, quantity, duration, directions, ...item } = d;
          d = item;
          if ([dose, timing, quantity, duration, directions].some(Boolean))
            d.preset = {
              dose,
              route: item.route,
              timing,
              quantity,
              duration,
              directions,
            };
        }
        await write("catalogue-change", {
          ...d,
          kind,
          revision: catalog.version,
          price: d.price ? paise(d.price) : undefined,
        });
        t.reset();
        reset((v) => v + 1);
        done?.();
      }}
    >
      <Field
        name="name"
        label="Name *"
        defaultValue={initial}
        maxLength={kind === "tests" ? 120 : 100}
      />
      {kind === "medicines" ? (
        <>
          {["ingredient", "strength", "form", "route", "alias"].map((k) => (
            <Field
              key={k}
              name={k}
              label={k[0].toUpperCase() + k.slice(1)}
              maxLength={100}
              optional
              options={
                k === "form" ? forms : k === "route" ? routes : undefined
              }
            />
          ))}
          <details>
            <summary>Prescription preset · optional</summary>
            <p>
              Use the route above and these defaults for future prescriptions.
              You can edit each patient’s copy.
            </p>
            <PrescriptionFields medicine={{}} omitRoute />
          </details>
        </>
      ) : kind === "tests" ? (
        <>
          <Field
            name="category"
            label="Category"
            options={["Laboratory", "Imaging", "Chairside", "Other"]}
          />
          <Field
            name="alias"
            label="Abbreviation or alternative name"
            maxLength={100}
            optional
          />
          <small>Saved for the clinic. Add it to a visit separately.</small>
        </>
      ) : (
        <Field
          name="price"
          label="Price (₹)"
          type="number"
          min="0.01"
          step="0.01"
        />
      )}
    </Form>
  );
}
