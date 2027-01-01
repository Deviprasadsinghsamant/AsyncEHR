import { useState } from "react";
import { rupees } from "../operations/client";
import { Field, Form } from "../shared/UI";

const modes = ["Not registered", "Regular", "Composition"];

export function Settings({ desk, post, refresh }) {
  const s = desk.settings;
  const [tax, choose] = useState(s.tax || ""),
    [saved, note] = useState("");
  return (
    <section className="card stack">
      <h2>Pharmacy settings</h2>
      <p>
        These details are printed on every bill. Ask your accountant to check
        the first bills before you use them for real sales.
      </p>
      <Form
        label="Save settings"
        submit={async (d) => {
          note("");
          await post("settings", {
            ...d,
            version: s.version || 0,
            tax,
            gstin: d.gstin || "",
            approve: rupees(d.approve),
            discount: Number(d.discount),
            returnDays: Number(d.returnDays),
          });
          await refresh();
          note("Settings saved.");
        }}
      >
        <div className="grid">
          <Field
            name="name"
            label="Pharmacy name, as on the licence"
            maxLength={120}
            defaultValue={s.name}
          />
          <Field
            name="phone"
            type="tel"
            label="Phone · optional"
            maxLength={24}
            optional
            defaultValue={s.phone}
          />
          <Field
            name="licence"
            label="Drug licence numbers"
            maxLength={120}
            defaultValue={s.licence}
          />
          <Field
            name="prefix"
            label="Two letters before bill numbers"
            maxLength={2}
            pattern="[A-Za-z]{2}"
            defaultValue={s.prefix || "PH"}
          />
          <Field
            name="pharmacist"
            label="Registered pharmacist in charge"
            maxLength={120}
            defaultValue={s.pharmacist}
          />
          <Field
            name="registration"
            label="Pharmacist’s registration number"
            maxLength={60}
            defaultValue={s.registration}
          />
        </div>
        <Field
          name="address"
          label="Address"
          multi
          rows={2}
          maxLength={300}
          defaultValue={s.address}
        />
        <div className="grid">
          <Field
            name="tax"
            label="GST status"
            value={tax}
            onChange={(e) => choose(e.target.value)}
            options={[{ value: "", label: "Choose" }, ...modes]}
          />
          {tax && tax !== modes[0] && (
            <Field
              name="gstin"
              label="GSTIN"
              maxLength={15}
              defaultValue={s.gstin}
            />
          )}
          <Field
            name="approve"
            label="Orders above this need approval (₹)"
            inputMode="decimal"
            defaultValue={s.approve === undefined ? "10000" : s.approve / 100}
          />
          <Field
            name="discount"
            type="number"
            min={0}
            max={100}
            label="Highest discount at the counter (%)"
            defaultValue={s.discount ?? 0}
          />
          <Field
            name="returnDays"
            type="number"
            min={0}
            max={60}
            label="Days a patient can return medicine"
            defaultValue={s.returnDays ?? 7}
          />
        </div>
        {saved && (
          <p className="notice" role="status">
            {saved}
          </p>
        )}
      </Form>
    </section>
  );
}
