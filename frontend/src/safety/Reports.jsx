import { useEffect, useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { act, demographics } from "../shared/api";
import { readSafety } from "./client";

const now = () => new Date(Date.now() + 19800000).toISOString().slice(0, 16);

/** Find a chart by mobile number, then confirm it with the chart code. */
export function ChartFields({ optional }) {
  const [phone, type] = useState(""),
    [people, set] = useState(),
    [person, pick] = useState(),
    [error, fail] = useState("");
  if (person)
    return (
      <div className="stack">
        <div className="line">
          <strong className="grow">
            {person.name} · {demographics(person)}
          </strong>
          <Button onClick={() => pick()}>Change</Button>
        </div>
        <input type="hidden" name="patientId" value={person.id} />
        <Field
          name="identity"
          label={
            "Last six characters of the chart number · " +
            person.id.slice(-6).toUpperCase()
          }
          autoComplete="off"
          minLength={6}
          maxLength={6}
        />
      </div>
    );
  return (
    <div className="stack">
      <div className="row chartSearch">
        <Field
          name="searchPhone"
          label={"Patient mobile number" + (optional ? " · optional" : "")}
          type="tel"
          optional
          value={phone}
          onChange={(e) => type(e.target.value)}
        />
        <Button
          disabled={!phone.trim()}
          onClick={async () => {
            fail("");
            try {
              set((await act("lookup", { phone })).people);
            } catch (e) {
              fail(e.message);
            }
          }}
        >
          Find chart
        </Button>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {people?.length === 0 && <p role="status">No chart found.</p>}
      {people?.map((p) => (
        <Button key={p.id} onClick={() => pick(p)}>
          {p.name} · {demographics(p)}
        </Button>
      ))}
    </div>
  );
}

/** Doctors choose one of their own open visits. Other teams search by phone. */
export function PatientFields({ home, facility, optional }) {
  const [visits, set] = useState([]);
  const doctor = home.staff.role === "Doctor";
  useEffect(() => {
    if (doctor)
      readSafety("visits", { facility })
        .then((r) => set(r.items))
        .catch(() => {});
  }, []);
  if (["Dentist", "Reception"].includes(home.staff.role))
    return <ChartFields optional={optional} />;
  if (!doctor || (optional && !visits.length)) return null;
  if (!visits.length)
    return (
      <p>Open the patient’s visit first, or ask reception to link the chart.</p>
    );
  return (
    <Field
      name="encounter"
      label={"Your patient" + (optional ? " · optional" : "")}
      optional={optional}
      options={[
        ...(optional ? [{ value: "", label: "Not one of my visits" }] : []),
        ...visits,
      ]}
    />
  );
}

export function Rating({ optional = true }) {
  return (
    <Field
      name="rating"
      label="Rating · optional"
      optional={optional}
      options={[
        { value: "", label: "No rating" },
        { value: "5", label: "5 · Very good" },
        { value: "4", label: "4 · Good" },
        { value: "3", label: "3 · Fair" },
        { value: "2", label: "2 · Poor" },
        { value: "1", label: "1 · Very poor" },
      ]}
    />
  );
}
export const feedbackOf = (d) => ({
  type: d.type,
  area: d.area,
  text: d.text,
  rating: d.rating ? Number(d.rating) : 0,
});

export function ReportForm({ kind, home, facility, submit }) {
  const { choices, clinician } = home;
  if (kind === "legal")
    return (
      <Form label="Open case" submit={submit}>
        <p>
          The chart gets a police case label for every team. Treat the patient
          first. Inform the police as soon as you can.
        </p>
        <Field name="category" label="Type of case" options={choices.cases} />
        <PatientFields {...{ home, facility }} optional />
        <Field
          name="about"
          label="Description, if the person has no chart yet"
          placeholder="Man, about 30, blue shirt"
          maxLength={120}
          optional
        />
        <div className="grid">
          <Field name="broughtBy" label="Brought by" maxLength={200} />
          <Field
            name="happened"
            label="When it happened · IST · optional"
            type="datetime-local"
            max={now()}
            optional
          />
          <Field
            name="place"
            label="Where · optional"
            maxLength={200}
            optional
          />
        </div>
        {clinician && (
          <Field
            name="injuries"
            label="Injuries found · optional"
            multi
            maxLength={2000}
            optional
          />
        )}
      </Form>
    );
  if (kind === "disease")
    return (
      <Form label="Save report" submit={submit}>
        <p>
          Reports are prepared on their own when a listed diagnosis is signed.
          Use this form for anything that was missed.
        </p>
        <PatientFields {...{ home, facility }} />
        <div className="grid">
          <Field name="category" label="Disease" options={choices.diseases} />
          <Field
            name="certainty"
            label="How sure"
            options={["Suspected", "Confirmed"]}
          />
        </div>
        <Field name="text" label="Details" multi maxLength={500} />
      </Form>
    );
  if (kind === "incident")
    return (
      <Form label="Send report" submit={submit}>
        <p>Report facts, not blame. Near misses count too.</p>
        <div className="grid">
          <Field
            name="category"
            label="What happened"
            options={choices.incidents}
          />
          <Field name="harm" label="Harm" options={choices.harm} />
          <Field
            name="happened"
            label="When · IST"
            type="datetime-local"
            max={now()}
            defaultValue={now()}
          />
          <Field name="place" label="Where" maxLength={120} />
        </div>
        <Field name="text" label="Describe it" multi maxLength={2000} />
        <Field
          name="action"
          label="What was done straight away · optional"
          multi
          maxLength={1000}
          optional
        />
        <PatientFields {...{ home, facility }} optional />
      </Form>
    );
  return (
    <Form
      label="Save feedback"
      submit={(d) =>
        submit({ ...feedbackOf(d), name: d.name || "", phone: d.phone || "" })
      }
    >
      <div className="grid">
        <Field name="type" label="Type" options={["Feedback", "Complaint"]} />
        <Field name="area" label="About" options={choices.areas} />
        <Rating />
        <Field name="name" label="Name · optional" maxLength={80} optional />
        <Field
          name="phone"
          label="Phone, if they want a call"
          type="tel"
          maxLength={24}
          optional
        />
      </div>
      <Field name="text" label="What they said" multi maxLength={2000} />
    </Form>
  );
}
