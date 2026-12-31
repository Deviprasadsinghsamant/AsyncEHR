import { useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { api, uuid, demographics } from "../shared/api";
import { choices, rupees } from "../operations/client";
import { LegalLabel } from "../safety/LegalLabel";

export const query = (action, data = {}) =>
  api("v2/wards/read", { action, data, request_id: uuid() });
export const selectFirst = { value: "", label: "Select…" };
export function personOptions(people, role, exclude) {
  return [
    selectFirst,
    ...Object.entries(people)
      .filter(
        ([id, m]) =>
          id !== exclude &&
          (!role || (role === "nurse") === (m.role === "Nurse")),
      )
      .map(([value, m]) => ({ value, label: m.name + " · " + m.role })),
  ];
}
export function Team({ home, ward, kinds }) {
  const team = home.teams[ward] || {};
  return (
    <div className="grid" key={ward}>
      <Field
        name="doctor"
        label="Receiving clinician"
        options={personOptions(team, "doctor")}
      />
      <Field
        name="nurse"
        label="Receiving nurse"
        options={personOptions(team, "nurse")}
      />
      <Field
        name="kind"
        label="Bed type"
        maxLength={40}
        {...(kinds?.length ? { options: kinds } : { defaultValue: "Standard" })}
      />
    </div>
  );
}
export const notes = {
  summary: "Handover summary",
  orders: "Outstanding orders",
  carePlan: "Care plan",
  observations: "Next observations",
  medications: "Medication tasks",
  alerts: "Unresolved alerts",
};
export function Handoff({ initial = {} }) {
  return (
    <div className="stack">
      {Object.entries(notes).map(([name, label]) => (
        <Field
          key={name}
          name={name}
          label={label}
          multi={name === "summary"}
          maxLength={name === "summary" ? 1000 : 500}
          optional={name !== "summary"}
          defaultValue={initial[name] || ""}
        />
      ))}
    </div>
  );
}
export function Patient({ p }) {
  return (
    <div className="wardPatient">
      <strong>{p.name}</strong>
      <span>
        {demographics(p)} · Phone ending {p.ending} · Chart{" "}
        {p.id.slice(-6).toUpperCase()}
      </span>
      {p.legal?.length > 0 && <LegalLabel numbers={p.legal} />}
    </div>
  );
}
export function Identify() {
  return (
    <Field
      name="identity"
      label="Verify identity · last six chart characters"
      autoComplete="off"
      minLength={6}
      maxLength={6}
    />
  );
}
export function Request({ home, census, visit, save }) {
  const [ward, setWard] = useState(census.ward),
    [source, choose] = useState(visit ? "Outpatient" : "Direct"),
    [list, setList] = useState(null),
    [patient, select] = useState(visit?.patient),
    [phone, setPhone] = useState("");
  const reception = home.staff.role === "Reception";
  return (
    <div className="stack">
      <Field
        name="ward"
        label="Receiving ward"
        value={ward}
        onChange={(e) => setWard(e.target.value)}
        options={home.visible.map((value) => ({
          value,
          label: home.wards[value],
        }))}
      />
      {visit ? (
        <p>
          Signed visit · {visit.service} · {visit.day}
        </p>
      ) : (
        <>
          <Field
            name="source"
            label="Admission from"
            options={["Direct", "External referral", "Emergency"]}
            value={source}
            onChange={(e) => choose(e.target.value)}
          />
          {!patient && (
            <>
              <Form
                label="Find chart"
                submit={async (d) => {
                  setList(null);
                  setPhone(d.phone);
                  setList(
                    (await query("search", { ward, phone: d.phone })).items,
                  );
                }}
              >
                <Field
                  name="phone"
                  type="tel"
                  label="Patient phone"
                  maxLength={24}
                  onChange={() => setList(null)}
                />
              </Form>
              {list?.map((x) => (
                <Button key={x.id} onClick={() => select(x)}>
                  {x.name} · {demographics(x)} · {x.id.slice(-6).toUpperCase()}
                </Button>
              ))}
              {list?.length === 0 && (
                <p>
                  No chart found.{" "}
                  {reception ? "" : "Ask reception to register the patient."}
                </p>
              )}
              {list && reception && (
                <Button onClick={() => select({ new: true })}>
                  Register a new patient
                </Button>
              )}
            </>
          )}
          {patient && (
            <Button
              onClick={() => {
                select(null);
                setList(null);
              }}
            >
              Change patient
            </Button>
          )}
        </>
      )}
      {patient && (
        <Form
          label={"Send request to " + home.wards[ward]}
          submit={(d) =>
            save("request", {
              ...d,
              source,
              ward,
              encounter: visit?.encounter,
              ...(patient.new
                ? { new: true, phone, age: d.age ? Number(d.age) : undefined }
                : { patient: patient.id }),
            })
          }
        >
          {patient.new ? (
            <>
              <b>{phone}</b>
              <Field name="name" label="Patient name" maxLength={80} />
              <Field
                name="age"
                label="Age in years"
                optional
                type="number"
                min="0"
                max="125"
              />
            </>
          ) : (
            <>
              <Patient p={patient} />
              <Identify />
            </>
          )}
          {["External referral", "Emergency"].includes(source) && (
            <Field
              name="reference"
              label="Referral or emergency reference"
              maxLength={120}
            />
          )}
          <Team home={home} ward={ward} kinds={home.kinds[ward]} />
          <Field
            name="reason"
            label="Reason for admission"
            multi
            maxLength={500}
          />
          <Field name="pending" label="Pending work" optional maxLength={500} />
        </Form>
      )}
    </div>
  );
}

export function Setup({ home, current, save }) {
  const [ward, select] = useState(current || Object.keys(home.wards)[0]),
    [action, change] = useState("grant");
  const labels = {
    grant: "Set coverage",
    revoke: "Remove coverage",
    create: "Create ward",
    "add-bed": "Add bed",
    rate: "Change hourly rate",
    pause: home.paused
      ? "Resume admission requests"
      : "Pause admission requests",
  };
  const grants = home.grants[ward] || {};
  return (
    <div className="stack">
      <Field
        name="setup"
        label="Ward settings"
        value={action}
        options={choices(labels)}
        onChange={(e) => change(e.target.value)}
      />
      {!["create", "pause"].includes(action) && (
        <Field
          name="ward"
          label="Ward"
          value={ward}
          options={choices(home.wards)}
          onChange={(e) => select(e.target.value)}
        />
      )}
      <Form
        key={action + ward}
        label={labels[action]}
        submit={(d) =>
          save(action === "revoke" ? "grant" : action, {
            ...d,
            ward,
            setupVersion: home.version,
            ...(d.price ? { price: rupees(d.price) } : {}),
            ...(d.count ? { count: Number(d.count) } : {}),
            ...(action === "pause" ? { paused: !home.paused } : {}),
          })
        }
      >
        {["grant", "revoke"].includes(action) && (
          <>
            {Object.entries(grants).map(([id, g]) => (
              <small key={id}>
                {home.people[id]?.name || "Inactive staff"} · {g.start} –{" "}
                {g.through}
              </small>
            ))}
            <Field
              name="member"
              label="Staff member"
              options={
                action === "grant"
                  ? personOptions(home.people)
                  : [
                      selectFirst,
                      ...Object.keys(grants).map((value) => ({
                        value,
                        label: home.people[value]?.name || value,
                      })),
                    ]
              }
            />
            {action === "grant" && (
              <div className="grid">
                <Field
                  type="date"
                  name="start"
                  label="First day"
                  defaultValue={home.today}
                />
                <Field
                  type="date"
                  name="through"
                  label="Through"
                  min={home.today}
                />
              </div>
            )}
          </>
        )}
        {["create", "add-bed"].includes(action) && (
          <>
            <Field
              name="name"
              label={action === "create" ? "Ward name" : "Bed label"}
              maxLength={action === "create" ? 50 : 30}
            />
            <Field
              name="kind"
              label="Bed type"
              defaultValue="Standard"
              maxLength={40}
            />
          </>
        )}
        {action === "create" && (
          <Field name="count" type="number" label="Beds" min={1} max={60} />
        )}
        {["create", "rate"].includes(action) && (
          <Field
            name="price"
            label="Hourly rate in ₹ · effective immediately"
            inputMode="decimal"
          />
        )}
        {action === "pause" && (
          <p>Existing stays and pending requests remain accessible.</p>
        )}
      </Form>
    </div>
  );
}
