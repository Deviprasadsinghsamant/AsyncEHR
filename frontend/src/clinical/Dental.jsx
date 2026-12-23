import { useEffect, useRef, useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { surfaces, teeth } from "./teeth";
import { drawTeeth } from "./arches";
import { dateText } from "../shared/api";

export function Dental({ existing, items, update }) {
  const canvas = useRef(),
    [id, pick] = useState(11),
    [mode, set] = useState("FDI"),
    [tilt, rotate] = useState(0);
  useEffect(() => {
    drawTeeth(
      canvas.current,
      id,
      new Set([...existing, ...items].map((x) => x.tooth)),
      mode,
      tilt,
      pick,
    );
  }, [existing, items, id, mode, tilt]);
  return (
    <section id="teeth" className="card stack">
      <header>
        <h2>Dental chart</h2>
        <Button onClick={() => set(mode === "FDI" ? "Universal" : "FDI")}>
          {mode} numbering
        </Button>
      </header>
      <div className="grid">
        <div className="dentalModel">
          <canvas
            ref={canvas}
            aria-label="Permanent teeth. Select a tooth below or tap the chart."
          />
          <Field
            label="Viewing angle"
            type="range"
            min="-35"
            max="35"
            value={tilt}
            onChange={(e) => rotate(+e.target.value)}
          />
          <small>Violet · Selected &nbsp; Amber · Recorded finding</small>
        </div>
        <div className="stack">
          <div className="toothHeader">
            <b>
              {mode === "FDI" ? id : teeth.find((x) => x.id === id).universal}
            </b>
            <div>
              <strong>{teeth.find((x) => x.id === id).label}</strong>
              <small>Selected tooth · {mode}</small>
            </div>
          </div>
          <Field
            label="Tooth"
            value={id}
            onChange={(e) => pick(+e.target.value)}
            options={teeth.map((t) => ({
              label: (mode === "FDI" ? t.id : t.universal) + " · " + t.label,
              value: t.id,
            }))}
          />
          {existing
            .filter((x) => x.tooth === id)
            .map((x, i) => (
              <small key={i}>
                {dateText(x.at)} · {x.surface} · {x.finding} {x.note}
              </small>
            ))}
          <Form
            key={id}
            label="Add finding"
            submit={(d, f, t) => {
              update([...items, { ...d, tooth: id }]);
              t.reset();
            }}
          >
            <Field name="surface" options={surfaces(id)} />
            <Field
              name="finding"
              list="findings"
              placeholder="Select or type a finding"
              maxLength={80}
            />
            <datalist id="findings">
              {[
                "Caries",
                "Missing",
                "Fracture",
                "Restoration",
                "Mobility",
                "Sensitivity",
                "Impaction",
                "Crown",
                "Root canal treatment",
              ].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </datalist>
            <Field name="note" maxLength={500} optional multi />
          </Form>
        </div>
      </div>
      {items.map((x, i) => (
        <div className="line" key={i}>
          <strong className="grow">
            FDI {x.tooth} · {x.surface} · {x.finding} {x.note}
          </strong>
          <Button onClick={() => update(items.filter((_, n) => n !== i))}>
            Remove
          </Button>
        </div>
      ))}
    </section>
  );
}
