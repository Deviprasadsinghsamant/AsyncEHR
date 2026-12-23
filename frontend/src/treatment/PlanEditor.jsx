import { useState } from "react";
import { Button, Check, Field, Form, Modal } from "../shared/UI";
import { money, paise, dateText } from "../shared/api";
import { teeth } from "../clinical/teeth";
import { cost, total, scheduleDates } from "./plan";
import "./treatment.css";

function CostEditor({ line, catalog, sessions, save, close }) {
  const procedures = catalog.procedures.filter((x) => x.active);
  const [id, select] = useState(line?.id || "");
  const item = procedures.find((x) => x.id === id);
  return (
    <Modal title={line ? "Edit procedure" : "Add procedure"} close={close}>
      <Form
        label={line ? "Update line" : "Add line"}
        submit={(d) => {
          const row = {
            name: item?.name || d.name?.trim(),
            id: item?.id || "",
            price: paise(d.price),
            site: +d.site,
            qty: +d.qty,
            sitting: +d.sitting,
            discount: paise(d.discount),
            note: d.note,
            included: !!d.included,
          };
          if (!row.name || cost(row) < 0)
            throw Error("Check the name, fee and discount.");
          save(row);
          close();
        }}
      >
        <Field
          label="Procedure"
          optional
          value={id}
          onChange={(e) => select(e.target.value)}
          options={[
            { value: "", label: "Custom line · this plan only" },
            ...procedures.map((x) => ({
              value: x.id,
              label: x.name + " · " + money(x.price),
            })),
          ]}
        />
        {!item && (
          <Field
            name="name"
            label="Procedure name"
            defaultValue={line?.name}
            maxLength={100}
          />
        )}
        <div className="grid">
          <Field
            name="price"
            label="Unit fee (₹)"
            key={id}
            defaultValue={
              line && line.id === id
                ? line.price / 100
                : item
                  ? item.price / 100
                  : ""
            }
            type="number"
            min="0"
            max="1000000"
            step="0.01"
          />
          <Field
            name="qty"
            label="Quantity"
            type="number"
            defaultValue={line?.qty ?? 1}
            min="1"
            max="100"
          />
          <Field
            name="discount"
            label="Line discount (₹)"
            type="number"
            defaultValue={(line?.discount || 0) / 100}
            min="0"
            step="0.01"
          />
          <Field
            name="sitting"
            label="Sitting"
            defaultValue={line?.sitting || 1}
            options={sessions.map((s, i) => ({
              value: i + 1,
              label: i + 1 + " · " + s.label,
            }))}
          />
        </div>
        <Field
          name="site"
          label="Treatment site"
          defaultValue={line?.site || 0}
          options={[
            { value: 0, label: "Whole mouth" },
            ...teeth.map((t) => ({
              value: t.id,
              label: t.id + " · " + t.label,
            })),
          ]}
        />
        <Field
          name="note"
          label="Quotation note"
          optional
          defaultValue={line?.note}
          maxLength={240}
        />
        <Check
          name="included"
          required={false}
          defaultChecked={line?.included ?? true}
        >
          Include in total · uncheck for optional work
        </Check>
      </Form>
    </Modal>
  );
}

export function PlanEditor({ value: v, update, catalog, patient = false }) {
  const [editing, edit] = useState(null);
  const patch = (changes) => update({ ...v, ...changes });
  const changeSession = (i, attrs) =>
    patch({
      sessions: v.sessions.map((s, n) => (n === i ? { ...s, ...attrs } : s)),
    });
  const dates = scheduleDates(v.sessions, v.start);
  const line = (i, attrs) =>
    patch({
      lines: v.lines.map((row, n) => (i === n ? { ...row, ...attrs } : row)),
    });
  return (
    <div className="stack planEdit">
      <Field
        label={
          patient
            ? "Patient-specific treatment notes"
            : "Default treatment notes"
        }
        multi
        optional
        maxLength={1200}
        value={v.notes}
        onChange={(e) => patch({ notes: e.target.value })}
      />
      <header>
        <h3>Sittings · {v.sessions.length}</h3>
        <Button
          icon="plus"
          disabled={v.sessions.length >= 30}
          onClick={() =>
            patch({
              sessions: [
                ...v.sessions,
                { label: "Sitting " + (v.sessions.length + 1), gap: 7 },
              ],
            })
          }
        >
          Add sitting
        </Button>
      </header>
      {patient && (
        <>
          <Field
            label="Planned start"
            type="date"
            value={v.start}
            onChange={(e) => patch({ start: e.target.value })}
          />
          <small>Target dates only. Book chair times under Appointments.</small>
        </>
      )}
      {dates.map((s, i) => (
        <div className="sitting" key={i}>
          <b>{i + 1}</b>
          <Field
            label={patient && s.target ? dateText(s.target) : "Sitting name"}
            maxLength={60}
            value={s.label}
            onChange={(e) => changeSession(i, { label: e.target.value })}
          />
          {i > 0 && (
            <Field
              label="Days later"
              type="number"
              min="0"
              max="365"
              value={s.gap}
              onChange={(e) =>
                changeSession(i, {
                  gap: e.target.value === "" ? "" : +e.target.value,
                })
              }
            />
          )}
          {v.sessions.length > 1 && (
            <Button
              aria-label={"Remove sitting " + (i + 1)}
              onClick={() => {
                if (
                  v.lines.some((x) => x.sitting === i + 1) &&
                  !confirm(
                    "Move linked procedures to the closest previous sitting?",
                  )
                )
                  return;
                patch({
                  sessions: v.sessions
                    .filter((_, j) => i !== j)
                    .map((s, j) => (j ? s : { ...s, gap: 0 })),
                  lines: v.lines.map((x) => ({
                    ...x,
                    sitting:
                      x.sitting >= i + 1
                        ? Math.max(1, x.sitting - 1)
                        : x.sitting,
                  })),
                });
              }}
              icon="close"
            />
          )}
        </div>
      ))}
      <header>
        <h3>Procedures & estimate</h3>
        <Button
          icon="plus"
          disabled={v.lines.length >= 40}
          onClick={() => edit(-1)}
        >
          Add procedure
        </Button>
      </header>
      {!v.lines.length && (
        <small>Choose a catalogue procedure or enter a custom fee.</small>
      )}
      {v.lines.map((r, i) => (
        <div className="planLine" key={i}>
          <Check
            checked={r.included}
            required={false}
            onChange={(e) => line(i, { included: e.target.checked })}
          >
            {r.name}
          </Check>
          <strong>{money(cost(r))}</strong>
          <small>
            {r.included ? "Included" : "Optional"} · Sitting {r.sitting} ·{" "}
            {r.site ? "Tooth " + r.site : "Whole mouth"} · {money(r.price)} ×{" "}
            {r.qty}
            {r.discount ? " less " + money(r.discount) : ""}
          </small>
          {r.note && <p>{r.note}</p>}
          <div className="row">
            <Button onClick={() => edit(i)}>Edit fee & details</Button>
            <Button
              onClick={() =>
                patch({ lines: v.lines.filter((_, n) => n !== i) })
              }
            >
              Remove
            </Button>
          </div>
        </div>
      ))}
      {editing !== null && (
        <CostEditor
          sessions={v.sessions}
          line={v.lines[editing]}
          catalog={catalog}
          close={() => edit(null)}
          save={(row) =>
            editing < 0
              ? patch({ lines: [...v.lines, row] })
              : line(editing, row)
          }
        />
      )}
      <header className="planTotal">
        <span>Selected total</span>
        <strong>{money(total(v.lines))}</strong>
      </header>
      <Field
        label="Quotation terms"
        optional
        multi
        maxLength={500}
        value={v.terms}
        onChange={(e) => patch({ terms: e.target.value })}
      />
    </div>
  );
}
