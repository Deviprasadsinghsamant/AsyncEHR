import { useState } from "react";
import { Field, Button, Check } from "../shared/UI";
import {
  Finder,
  description,
  ExtraFields,
  extras,
  SlipFields,
} from "../registration/shared";

export function intakePayload(d) {
  if (!d.chart && !d.name)
    throw Error("Find a patient by mobile or card first.");
  const registration = {
    ...extras(d),
    expectNew: !d.chart,
    dob: d.dob,
    card: d.card,
  };
  if (d.outage)
    registration.outage = { reference: d.reference, time: d.timeOriginal };
  const values = Object.fromEntries(
    Object.entries(d).filter(
      ([k]) =>
        !/^extra\d+$|^(schema|dob|lookup|card|outage|reference|timeOriginal)$/.test(
          k,
        ),
    ),
  );
  return { ...values, registration };
}

export function Intake({ walk }) {
  const [selected, set] = useState(null),
    [slip, toggle] = useState(false);
  if (!selected)
    return (
      <Finder
        auto
        select={(p, card) => set({ ...p, card })}
        create={(phone, distinct) => set({ phone, distinct })}
      />
    );
  return (
    <>
      <div className="regRow">
        <div>
          <strong>{selected.id ? description(selected) : "New patient"}</strong>
          <small>{selected.phone}</small>
        </div>
        <Button
          onClick={() => {
            set(null);
            toggle(false);
          }}
        >
          Change
        </Button>
      </div>
      <input
        type="hidden"
        name="chart"
        value={selected.id || (selected.distinct ? "new" : "")}
      />
      <input type="hidden" name="phone" value={selected.phone} />
      {selected.card && (
        <input type="hidden" name="card" value={selected.card} />
      )}
      {selected.id ? (
        <input type="hidden" name="name" value={selected.name} />
      ) : (
        <>
          <Field label="Patient name" name="name" maxLength={80} />
          <div className="regGrid">
            <Field
              label="Date of birth · optional"
              type="date"
              name="dob"
              optional
            />
            <Field
              label="Or age in years"
              name="age"
              type="number"
              min={0}
              max={125}
              optional
            />
          </div>
          <ExtraFields />
        </>
      )}
      {walk && (
        <>
          <Check
            required={false}
            name="outage"
            checked={slip}
            onChange={(e) => toggle(e.target.checked)}
          >
            Waiting since a system outage
          </Check>
          {slip && <SlipFields />}
        </>
      )}
    </>
  );
}
