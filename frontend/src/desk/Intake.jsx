import { useState } from "react";
import { Field, Button } from "../shared/UI";
import { act, demographics } from "../shared/api";

export function Intake() {
  const [people, set] = useState(),
    [phone, number] = useState(""),
    [name, rename] = useState(""),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  async function lookup() {
    fail("");
    lock(true);
    try {
      set((await act("lookup", { phone })).people);
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  const matches = people?.filter(
    (x) =>
      x.name.toLowerCase() === name.trim().replace(/\s+/g, " ").toLowerCase(),
  );
  return (
    <>
      <Field
        name="name"
        label="Patient name"
        value={name}
        onChange={(e) => rename(e.target.value)}
        maxLength={80}
      />
      <div className="grid">
        <Field
          name="phone"
          label="Mobile number"
          type="tel"
          placeholder="+91"
          maxLength={24}
          readOnly={busy}
          value={phone}
          onChange={(e) => {
            number(e.target.value);
            set(undefined);
            fail("");
          }}
        />
        <Field
          name="age"
          label="Age in years · optional"
          type="number"
          min={0}
          max={125}
          optional
        />
      </div>
      <div>
        <small>
          A unique name and mobile match links automatically. Otherwise we
          create a chart for a new patient.
        </small>
        <Button disabled={!phone || busy} onClick={lookup} icon="patients">
          {busy ? "Looking up…" : "Choose chart · optional"}
        </Button>
      </div>
      {error && <small role="alert">{error}</small>}
      {people &&
        (!matches.length ? (
          <small>No matching name on this number.</small>
        ) : (
          <Field
            key={name + phone}
            name="chart"
            label="Patient chart"
            optional
            options={[
              { value: "", label: "Automatic" },
              ...matches.map((x) => ({
                value: x.id,
                label:
                  x.name + " · " + demographics(x) + " · " + x.id.slice(-6),
              })),
              { value: "new", label: "Different patient · create a chart" },
            ]}
          />
        ))}
    </>
  );
}
