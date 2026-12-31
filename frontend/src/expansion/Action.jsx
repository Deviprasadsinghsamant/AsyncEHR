import { useState } from "react";
import { PartnerFields, Reply } from "../interop/Exchange";
import { Button, Field, Form } from "../shared/UI";
import { demographics, money, uuid } from "../shared/api";
import { choices, rupees } from "../operations/client";
import { Identify, selectFirst, Patient } from "../wards/Forms";
import {
  caption,
  fields,
  labels,
  openLabels,
  options,
  read,
} from "./workflows";

function Lookup({ module, onSelect }) {
  const [items, set] = useState();
  return (
    <div className="stack">
      <Form
        label="Find patient"
        submit={async (d) => set((await read("search", module, d)).items)}
      >
        <Field
          type="tel"
          name="phone"
          label="Patient phone"
          maxLength={24}
          onChange={() => set(null)}
        />
      </Form>
      {items?.map((p) => (
        <Button key={p.id} onClick={() => onSelect(p)}>
          {p.name} · {demographics(p)} · {p.id.slice(-6).toUpperCase()}
        </Button>
      ))}
      {items?.length === 0 && (
        <p>No match. Check the number or register at reception.</p>
      )}
    </div>
  );
}
function Message({ module, patient, item, device }) {
  const [sample] = useState(() =>
    JSON.stringify(
      module === "device"
        ? {
            schema: "observation.v1",
            id: uuid(),
            patient: patient.id,
            device,
            code: "Pulse",
            unit: "beats/min",
            value: null,
            observed: new Date().toISOString(),
          }
        : {
            schema: "summary.v1",
            id: uuid(),
            patient: item.patient,
            source: item.title,
            summary: "",
          },
      null,
      2,
    ),
  );
  return (
    <>
      <small>
        {module === "device"
          ? "Enter the reading and check the device and observed time."
          : "Paste a summary packet or fill the example below."}
      </small>
      <Field
        multi
        name="payload"
        label={caption.payload}
        rows={11}
        className="hospitalJson"
        maxLength={6000}
        defaultValue={sample}
      />
    </>
  );
}
export default function Action({
  module,
  action,
  item = {},
  list,
  staff,
  save,
  cancel,
}) {
  const [p, set] = useState(),
    [claims, invoices] = useState(),
    [ward, select] = useState("");
  const create = action === "create",
    lookup =
      (create && !["blood", "emergency"].includes(module)) ||
      action === "link" ||
      action === "reserve";
  const needsVerification = lookup && (!p || (module === "claims" && !claims));
  const bridge = module === "exchange" && (create || item.link);
  const keys = (
    bridge
      ? {
          create: "partnerFields",
          ack: "reply",
          import: "identity reply",
          file: "identity review",
          export: "identity summary",
          amend: "identity summary reason",
          retry: "identity",
          "renew-permission": "identity authority expires",
          outage: "reason",
          reject: "reason",
          revoke: "reason",
        }[action] || ""
      : (fields[module][action] ??
        (["accept"].includes(action) ? "" : "reason"))
  )
    .split(" ")
    .filter(Boolean);
  const people = (role, pool = list.team) =>
    Object.entries(pool || {})
      .filter(([, x]) => x.role === role)
      .map(([value, x]) => ({ value, label: x.name }));
  const sets = {
    ...options,
    specialty: Object.keys(list.packs || {}),
    owner: people("Doctor"),
    receiving: people("Nurse"),
    receiver: [...people("Doctor"), ...people("Dentist")].filter(
      (option) => option.value !== staff.id,
    ),
    ward: Object.entries(list.wards || {}).map(([value, x]) => ({
      value,
      label: x.name,
    })),
    kind: list.wards?.[ward]?.kinds || [],
    nurse: people(
      "Nurse",
      module === "emergency" ? list.wards?.[ward]?.team || {} : list.team,
    ),
    invoice:
      claims?.items.map((i) => ({
        value: i.id,
        label: i.id.slice(-8) + " · " + money(i.balance) + " outstanding",
      })) || [],
    shift: list.shifts?.map((x) => ({ value: x.id, label: x.till })) || [],
  };
  const label = create ? openLabels[module] : labels[action];
  async function submit(d) {
    if (p) {
      d.patient = p.id;
      if (claims) d.identity = claims.identity;
    }
    if (d.amount) d.amount = rupees(d.amount);
    if (d.duration) d.duration = Number(d.duration);
    for (const k of ["due", "start"]) if (d[k]) d[k] += ":00+05:30";
    if (keys.includes("notes")) {
      d.notes = {};
      item.fields.forEach((name, i) => {
        d.notes[name] = d["note" + i];
        delete d["note" + i];
      });
    }
    await save(action, d);
  }
  return (
    <div className="stack">
      <div className="wardLine">
        <b>{label}</b>
        <Button onClick={cancel}>Back</Button>
      </div>
      {lookup && p && (
        <>
          <Patient p={p} />
          <Button
            onClick={() => {
              set(null);
              invoices(null);
            }}
          >
            Change patient
          </Button>
        </>
      )}
      {needsVerification ? (
        !p ? (
          <Lookup module={module} onSelect={set} />
        ) : (
          <Form
            label="Load outstanding invoices"
            submit={async (d) =>
              invoices({
                ...(await read("invoices", module, { ...d, patient: p.id })),
                identity: d.identity,
              })
            }
          >
            <Identify />
          </Form>
        )
      ) : (
        <Form submit={submit} label={label}>
          {p && !claims && <Identify />}
          {!keys.length && (
            <p>Confirm acceptance of this case and its handover.</p>
          )}
          {keys.map((k) => {
            if (k === "expires")
              return (
                <Field
                  key={k}
                  type="date"
                  name="expires"
                  label="New permission valid through"
                />
              );
            if (k === "partnerFields")
              return <PartnerFields key={k} options={list.partners || []} />;
            if (k === "reply") return <Reply key={k} />;
            if (k === "identity") return <Identify key={k} />;
            if (k === "payload")
              return (
                <Message
                  key={k}
                  module={module}
                  patient={p}
                  item={item}
                  device={list.device}
                />
              );
            if (k === "notes")
              return (
                <div className="stack" key={k}>
                  <small>
                    Private specialist record · excluded from AI review and
                    portal release
                  </small>
                  {item.fields.map((name, i) => (
                    <Field
                      name={"note" + i}
                      key={name}
                      label={name}
                      optional
                      multi={name !== "Laterality"}
                      options={
                        name === "Laterality"
                          ? [
                              { value: "", label: "Select…" },
                              "Left",
                              "Right",
                              "Bilateral",
                              "Not applicable",
                            ]
                          : undefined
                      }
                      defaultValue={item.notes?.[name]}
                      maxLength={1200}
                    />
                  ))}
                </div>
              );
            if (sets[k])
              return (
                <div key={k + (["nurse", "kind"].includes(k) ? ward : "")}>
                  <Field
                    name={k}
                    label={caption[k] || k}
                    options={[selectFirst, ...sets[k]]}
                    {...(k === "ward"
                      ? { value: ward, onChange: (e) => select(e.target.value) }
                      : {})}
                  />
                  {sets[k].length === 0 && (
                    <small>
                      {k === "shift"
                        ? "Open a billing till for today."
                        : k === "invoice"
                          ? "Choose an unpaid invoice without an active claim."
                          : !ward && module === "emergency"
                            ? "Choose a ward first."
                            : "No eligible options."}
                    </small>
                  )}
                </div>
              );
            const multi = [
              "assessment",
              "summary",
              "instructions",
              "review",
              "report",
              "plan",
              "handoff",
              "timeOut",
              "operativeNote",
              "request",
              "record",
              "trace",
            ].includes(k);
            const type = ["due", "start"].includes(k)
              ? "datetime-local"
              : k === "expiry"
                ? "date"
                : k === "duration"
                  ? "number"
                  : k === "phone"
                    ? "tel"
                    : "text";
            return (
              <Field
                key={k}
                name={k}
                label={caption[k] || k.replace(/([A-Z])/g, " $1")}
                type={type}
                multi={multi}
                maxLength={
                  ["summary", "report", "operativeNote"].includes(k)
                    ? 1500
                    : k === "complaint"
                      ? 200
                      : 500
                }
                defaultValue={
                  ["complaint", "summary"].includes(k) ? item[k] : undefined
                }
                {...(k === "duration"
                  ? { min: 15, max: 600, step: 15 }
                  : k === "amount"
                    ? { inputMode: "decimal" }
                    : {})}
              />
            );
          })}
        </Form>
      )}
    </div>
  );
}
