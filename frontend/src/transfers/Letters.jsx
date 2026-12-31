import { useEffect, useState } from "react";
import { Button, Check, Field, Form } from "../shared/UI";
import { act, demographics } from "../shared/api";
import { readTransfers } from "./Transfers";

const parts = [
  ["need", "What is needed", 160, true],
  ["reason", "Reason", 1000, true, true],
  ["condition", "Present condition", 1000, true, true],
  ["treatment", "Treatment given", 1500, false, true],
  ["medicines", "Medicines", 1500, false, true],
  ["allergies", "Allergies", 300],
  ["pending", "Results still awaited", 500],
  ["precautions", "Infection or other precautions", 300],
];
export function LetterFields({ start = {} }) {
  return parts.map(([name, label, maxLength, required, multi]) => (
    <Field
      key={name}
      {...{ name, maxLength, multi }}
      label={required ? label : label + " · optional"}
      optional={!required}
      defaultValue={start[name]}
    />
  ));
}
export const letterOf = (d) =>
  Object.fromEntries(parts.map(([name]) => [name, d[name] || ""]));

function Type({ outgoing }) {
  return (
    <div className="grid">
      <Field
        name="kind"
        label="Type"
        options={[
          {
            value: "Referral",
            label: outgoing
              ? "Referral · patient goes on their own"
              : "Referral",
          },
          {
            value: "Transfer",
            label: outgoing ? "Transfer · care moves there" : "Transfer",
          },
        ]}
      />
      <Field
        name="urgency"
        label="Urgency"
        options={["Routine", "Urgent", "Emergency"]}
      />
    </div>
  );
}

export function HospitalFields({ options }) {
  const [known, pick] = useState({});
  return (
    <fieldset className="spec stack">
      <legend>Hospital</legend>
      {options.hospitals.length > 0 && (
        <Field
          name="known"
          label="Used before"
          optional
          onChange={(e) => pick(options.hospitals[e.target.value] || {})}
          options={[
            { value: "", label: "Enter a new hospital" },
            ...options.hospitals.map((h, i) => ({
              value: i,
              label: [h.name, h.city].filter(Boolean).join(", "),
            })),
          ]}
        />
      )}
      <div className="grid" key={known.name}>
        <Field
          name="hospitalName"
          label="Hospital name"
          defaultValue={known.name}
          maxLength={120}
        />
        <Field
          name="hospitalCity"
          label="City · optional"
          optional
          defaultValue={known.city}
          maxLength={80}
        />
        <Field
          name="hospitalContact"
          label="Doctor or contact · optional"
          optional
          defaultValue={known.contact}
          maxLength={80}
        />
        <Field
          name="hospitalPhone"
          label="Phone · optional"
          type="tel"
          optional
          defaultValue={known.phone}
          maxLength={24}
        />
      </div>
    </fieldset>
  );
}
export const hospitalOf = (d) => ({
  name: d.hospitalName,
  city: d.hospitalCity,
  contact: d.hospitalContact,
  phone: d.hospitalPhone,
});

export function Incoming({ options, post, done }) {
  return (
    <Form
      label="Add to the list"
      submit={async (d) =>
        done(
          await post("log", {
            kind: d.kind,
            urgency: d.urgency,
            expected: d.expected || "",
            hospital: hospitalOf(d),
            patient: { name: d.name, phone: d.phone, about: d.about },
            ...letterOf(d),
          }),
        )
      }
    >
      <p>
        Write down what the other hospital tells you. A doctor here then accepts
        or declines.
      </p>
      <Type />
      <HospitalFields options={options} />
      <div className="grid">
        <Field
          name="name"
          label="Patient name · optional"
          optional
          maxLength={80}
        />
        <Field
          name="phone"
          label="Phone · optional"
          type="tel"
          optional
          maxLength={24}
        />
        <Field
          name="about"
          label="Age and sex · optional"
          optional
          placeholder="Woman, 54"
          maxLength={60}
        />
        <Field
          name="expected"
          label="Expected · IST · optional"
          type="datetime-local"
          optional
        />
      </div>
      <LetterFields />
    </Form>
  );
}

function PickPatient({ options, dentist, choose }) {
  const [people, set] = useState();
  return (
    <div className="stack">
      {options.visits.map((v) => (
        <Button key={v.value} onClick={() => choose({ encounter: v.value })}>
          {v.label}
        </Button>
      ))}
      {!options.visits.length && !dentist && (
        <p>
          Open the patient’s visit or ward stay and choose “Refer or transfer”
          there.
        </p>
      )}
      {dentist && (
        <Form
          label="Find patient"
          submit={async (d) =>
            set((await act("lookup", { phone: d.phone })).people)
          }
        >
          <Field name="phone" label="Patient mobile number" type="tel" />
        </Form>
      )}
      {people?.length === 0 && <p>No patient found.</p>}
      {people?.map((p) => (
        <Button key={p.id} onClick={() => choose({ patientId: p.id })}>
          {p.name} · {demographics(p)}
        </Button>
      ))}
    </div>
  );
}

export function Destination({ options }) {
  const [to, set] = useState("outside");
  return (
    <>
      <Field
        name="to"
        label="Going to"
        value={to}
        onChange={(e) => set(e.target.value)}
        options={[
          { value: "outside", label: "Another hospital" },
          ...(options.sites.length
            ? [{ value: "site", label: "Our other branch" }]
            : []),
          ...(options.clinics.length
            ? [{ value: "clinic", label: "A linked hospital" }]
            : []),
        ]}
      />
      {to === "outside" && <HospitalFields options={options} />}
      {to === "site" && (
        <Field name="branch" label="Branch" options={options.sites} />
      )}
      {to === "clinic" && (
        <>
          <Field
            name="clinic"
            label="Linked hospital"
            options={options.clinics}
          />
          <small>
            They receive this letter with the patient’s name, age and phone.
            They cannot open the chart.
          </small>
        </>
      )}
    </>
  );
}
export const destinationOf = (d) => ({
  to: d.to,
  ...(d.to === "outside" ? { hospital: hospitalOf(d) } : {}),
  ...(d.to === "site" ? { branch: d.branch } : {}),
  ...(d.to === "clinic" ? { clinic: d.clinic } : {}),
});

export function Outgoing({ facility, options, source, dentist, post, done }) {
  const [from, choose] = useState(source),
    [start, set] = useState(),
    [error, fail] = useState(""),
    [who, agree] = useState("Patient");
  useEffect(() => {
    if (!from) return;
    readTransfers("prefill", { facility, ...from })
      .then(set)
      .catch((e) => {
        fail(e.message);
        choose(null);
      });
  }, [from]);
  if (!from)
    return (
      <>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <PickPatient {...{ options, dentist, choose }} />
      </>
    );
  if (!start) return <p role="status">Preparing the letter…</p>;
  return (
    <Form
      label="Sign letter and send"
      submit={async (d) =>
        done(
          await post("send", {
            ...from,
            ...destinationOf(d),
            ...letterOf(d),
            kind: d.kind,
            urgency: d.urgency,
            share: d.share === "on",
            consent: {
              by: d.agreedBy,
              name: d.agreedName || "",
              relation: d.agreedRelation || "",
              explained: d.explained === "on",
            },
          }),
        )
      }
    >
      <strong>
        {start.name} · Chart {start.chart}
      </strong>
      <Type outgoing />
      <Destination options={options} />
      <small>
        Filled in from the last signed visit. Check every line before signing.
      </small>
      <LetterFields start={start.letter} />
      <fieldset className="spec stack">
        <legend>Consent</legend>
        <Field
          name="agreedBy"
          label="Who agreed"
          value={who}
          onChange={(e) => agree(e.target.value)}
          options={["Patient", "Relative", "Emergency, no one available"]}
        />
        {who === "Relative" && (
          <div className="grid">
            <Field name="agreedName" label="Name" maxLength={80} />
            <Field name="agreedRelation" label="Relation" maxLength={40} />
          </div>
        )}
        <Check name="explained">
          {who === "Emergency, no one available"
            ? "This could not wait for consent"
            : "I explained the reason and the risks"}
        </Check>
      </fieldset>
      <Check name="share" required={false}>
        Show the letter in the patient’s portal
      </Check>
    </Form>
  );
}
