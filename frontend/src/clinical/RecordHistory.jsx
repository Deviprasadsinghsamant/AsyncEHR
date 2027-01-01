import { useState } from "react";
import { Field, Tabs, Button, Empty } from "../shared/UI";
import { Icon } from "../shared/Icon";
import { money, clock, dateText, portal } from "../shared/api";
import { Document } from "./Document";
import { KIND, OpenPrivate, PrivateDocument } from "./PrivateNotes";

const groups = {
  Visits: [
    "Visit",
    "Summary",
    "Specialty summary",
    "Imported summary",
    "Referral outcome",
    "Referral letter",
    "Transfer letter",
    "Referral received",
    "Referral reply",
    "Discharge",
    "Addendum",
    "Procedure",
    KIND,
  ],
  Medicines: ["Prescription"],
  Files: ["Image", "Report", "Result"],
  Billing: [
    "Invoice",
    "Receipt",
    "Refund",
    "Statement",
    "Allocation",
    "Reversal",
    "Pricing",
    "Quote",
    "Credit",
    "Acceptance",
    "Pharmacy bill",
    "Pharmacy credit note",
  ],
};
const glyph = {
  Visits: "pulse",
  Medicines: "pulse",
  Files: "history",
  Billing: "done",
};
const labels = {
  Visit: "Consultation",
  Summary: "Visit summary",
  Discharge: "Discharge summary",
  Image: "Clinical image",
  Report: "Patient report",
  Result: "Diagnostic result",
  Addendum: "Correction",
};
function group(m) {
  return (
    Object.keys(groups).find((g) => groups[g].includes(m.kind)) || "Visits"
  );
}

export function RecordHistory({ p, doctor, read, write, onOpen }) {
  const [filter, select] = useState("All"),
    [q, set] = useState(""),
    [doc, show] = useState(null),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [author, choose] = useState(""),
    [locked, unlock] = useState(null);
  const clinicians = [
    ...new Set(p.timeline.map((m) => m.author).filter(Boolean)),
  ].sort();
  const rows = p.timeline.filter(
    (m) =>
      (!author || author === m.author) &&
      (filter === "All" || filter === group(m)) &&
      [
        labels[m.kind],
        m.kind,
        m.status,
        m.author,
        m.specialty,
        m.preview,
        dateText(m.at),
        m.at.slice(0, 10),
      ]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase().trim()),
  );
  const days = new Map();
  for (const m of rows) {
    const d = dateText(m.at);
    if (!days.has(d)) days.set(d, []);
    days.get(d).push(m);
  }
  async function view(id) {
    fail("");
    wait(true);
    try {
      const doc = await read("document", { id });
      if (doc.kind === KIND) show(doc);
      else (onOpen || show)(doc);
    } catch (e) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <section className="recordFlow stack">
      <header>
        <h2>{portal ? "My health records" : "Patient timeline"}</h2>
        <b>
          {rows.length} {rows.length === 1 ? "record" : "records"}
        </b>
      </header>
      {doctor && (
        <div className="healthStrip">
          {[
            ["allergies", "Allergies"],
            ["current", "Current medicines"],
            ["history", "Health history"],
          ].map(([key, title]) => (
            <div key={key}>
              <small>{title}</small>
              <p>{p.profile?.[key] || "Not recorded"}</p>
            </div>
          ))}
        </div>
      )}
      <div className="timelineSearch">
        <Field
          label="Search timeline"
          name="query"
          type="search"
          placeholder="Record, clinician, complaint or date"
          value={q}
          optional
          onChange={(e) => set(e.target.value)}
        />
        {clinicians.length > 1 && (
          <Field
            name="author"
            label="Recorded by"
            value={author}
            optional
            options={[{ label: "All clinicians", value: "" }, ...clinicians]}
            onChange={(e) => choose(e.target.value)}
          />
        )}
      </div>
      <Tabs
        choices={[
          "All",
          ...Object.keys(groups).filter((k) =>
            p.timeline.some((m) => group(m) === k),
          ),
        ]}
        value={filter}
        change={select}
      />
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      {!rows.length && (
        <Empty>
          {p.timeline.length
            ? "No matching records."
            : "No records available yet."}
        </Empty>
      )}
      {[...days].map(([day, events]) => (
        <div key={day} className="dayGroup">
          <h3>{day}</h3>
          {events.map((m) => (
            <button
              type="button"
              className={"event " + group(m)}
              disabled={busy}
              key={m.id}
              onClick={() => (m.locked ? unlock(m) : view(m.id))}
            >
              <span className="eventIcon">
                <Icon name={m.locked ? "lock" : glyph[group(m)]} />
              </span>
              <span className="grow">
                <strong>{labels[m.kind] || m.kind}</strong>
                {m.preview && <p>{m.preview}</p>}
                <small>
                  {clock(m.at)} · {m.author}
                  {m.specialty && " · " + m.specialty}
                  {m.locked && " · Ask them before opening"}
                  {m.released && !portal && " · Shared"}
                  {m.status !== "Issued" && " · " + m.status}
                </small>
                {portal &&
                  m.released &&
                  m.nextStep &&
                  m.status !== "Superseded" && <p>{m.nextStep}</p>}
                {m.balance != null && <b>Due {money(m.balance)}</b>}
              </span>
              <Icon name="next" />
            </button>
          ))}
        </div>
      ))}
      {doc?.kind === KIND ? (
        <PrivateDocument
          key={JSON.stringify(doc.allowed)}
          {...{ doc, write }}
          close={() => show(null)}
          reload={view}
        />
      ) : (
        doc && <Document doc={doc} close={() => show(null)} />
      )}
      {locked &&
        (write ? (
          <OpenPrivate
            item={locked}
            write={write}
            close={() => unlock(null)}
            done={async (id) => {
              unlock(null);
              await view(id);
            }}
          />
        ) : null)}
    </section>
  );
}
