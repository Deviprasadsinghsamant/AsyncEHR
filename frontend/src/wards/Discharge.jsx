import { useState } from "react";
import { Field, Form, Button } from "../shared/UI";
import { money } from "../shared/api";
import { Diagnoses } from "../clinical/Diagnoses";
import { diagnosisText } from "../clinical/diagnosis";
import { Document } from "../clinical/Document";
import { personOptions, Identify } from "./Forms";
import { Facts, stamp } from "./Ledger";

const fields = {
  diagnoses: "Diagnoses",
  procedures: "Procedures",
  course: "Hospital course",
  investigations: "Investigations",
  condition: "Condition at discharge",
  reconciliation: "Medication reconciliation",
  prescription: "Take-home prescription & directions",
  destination: "Destination",
  instructions: "Patient instructions",
  followUp: "Follow-up details",
  contact: "Contact and return instructions",
  references: "Referenced documents",
};
function Owners({ r, home }) {
  const options = personOptions(home.teams[r.ward], "doctor");
  return (
    <div className="grid">
      <Field
        name="owner"
        label="Result reviewer"
        defaultValue={r.reviewers?.owner || r.doctor}
        options={options}
      />
      <Field
        name="backup"
        label="Backup clinician"
        defaultValue={r.reviewers?.backup}
        options={options}
      />
    </div>
  );
}
export default function Discharge({ r, home, census, save }) {
  const [view, show] = useState(false),
    [disposition, set] = useState(r.plan?.disposition || "Home");
  const [coded, code] = useState(r.plan?.coded || []);
  const me = home.staff.id,
    attending = r.doctor === me,
    open = r.status === "Admitted",
    bed = census.beds.find((x) => x.id === r.bed),
    reviewer = r.reviewers && Object.values(r.reviewers).includes(me);
  return (
    <section className="stack">
      <strong>{r.care.stage}</strong>
      <div className="wardBox">
        <p>
          Bed {money(r.preview.amount)} · Pharmacy {money(r.care.pharmacy)}
        </p>
        <b>{money(r.preview.amount + r.care.pharmacy)} stay subtotal</b>
        <small>
          Before diagnostic charges, deposits and account adjustments. Final
          charges go to Billing at departure.
        </small>
      </div>
      {Object.values(r.meds || {}).map((m) => (
        <small key={m.id}>
          {m.medicine} · {m.state}{" "}
          {m.remaining > 0 &&
            " · Return or reconcile " + m.remaining + " units"}
        </small>
      ))}
      {r.care.tests.map((x) => (
        <small key={x.id}>
          {x.name} · {x.review}
        </small>
      ))}
      {r.reviewers && (
        <p>
          Review by {stamp(r.due)} · {r.teamNames[r.reviewers.owner]} · Backup{" "}
          {r.teamNames[r.reviewers.backup]}
        </p>
      )}
      {r.plan && !r.summary && (
        <details open>
          <summary>Review planned discharge</summary>
          <Facts
            data={{
              ...r.plan,
              coded: r.plan.coded?.map(diagnosisText).join("; "),
            }}
          />
        </details>
      )}
      {attending && open && !r.summary && !r.transfer && (
        <>
          <details open={!r.plan || r.stage === "Review plan"}>
            <summary>{r.plan ? "Update plan" : "Plan discharge"}</summary>
            <Form
              label="Save plan for review"
              submit={(d) =>
                save("plan", { ...d, coded, due: d.due + ":00+05:30" })
              }
            >
              <Diagnoses
                items={coded}
                update={code}
                reporting={r.care.reporting}
              />
              <Field
                name="disposition"
                label="Disposition"
                value={disposition}
                onChange={(e) => set(e.target.value)}
                options={["Home", "Onward transfer", "Self-discharge", "Death"]}
              />
              <Field
                name="notifications"
                label="Notifications and documentation"
                optional={disposition === "Home"}
                defaultValue={r.plan?.notifications}
              />
              {Object.entries(fields).map(([name, label]) => (
                <Field
                  key={name}
                  name={name}
                  label={label}
                  defaultValue={r.plan?.[name]}
                  maxLength={1000}
                  optional={[
                    "references",
                    "prescription",
                    "procedures",
                  ].includes(name)}
                  multi
                />
              ))}
              {!!r.care.appointments.length && (
                <Field
                  name="appointment"
                  optional
                  label="Link a scheduled follow-up"
                  defaultValue={r.plan?.appointment?.id || ""}
                  options={[
                    { value: "", label: "No linked booking" },
                    ...r.care.appointments.map((a) => ({
                      value: a.id,
                      label: a.day + " · " + a.time + " · " + a.visit,
                    })),
                  ]}
                />
              )}
              <Owners r={r} home={home} />
              <Field
                name="due"
                type="datetime-local"
                label="Review due · IST"
                defaultValue={r.due?.slice(0, 16)}
              />
            </Form>
          </details>
          {r.stage === "Discharge planned" && (
            <Form
              label="Sign clinical discharge"
              submit={() => save("sign-discharge", {})}
            />
          )}
        </>
      )}
      {r.summary && (
        <>
          <Button onClick={() => show(true)}>
            View or print signed summary
          </Button>
          {view && <Document doc={r.care.document} close={() => show(false)} />}
          <small>
            {r.released ? "Shared with patient only" : "Private · not released"}
          </small>
          {attending && r.plan.disposition !== "Death" && (
            <Form
              label={
                r.released
                  ? "Withdraw portal access"
                  : "Release to patient portal"
              }
              submit={(d) =>
                save(r.released ? "withdraw-summary" : "release-summary", {
                  document: r.summary,
                  ...d,
                })
              }
            >
              <Field name="recipient" label="Recipient / delivery record" />
            </Form>
          )}
          {open && attending && !r.released && (
            <details>
              <summary>Revise discharge</summary>
              <Form label="Start new version" submit={(d) => save("revise", d)}>
                <Field name="reason" label="Reason" />
              </Form>
            </details>
          )}
          {open && (attending || me === r.nurse) && (
            <details>
              <summary>Record actual departure</summary>
              <Form
                label="Confirm departure & send charges to billing"
                submit={(d) =>
                  save("depart", {
                    ...d,
                    patient: r.patient.id,
                    sourceVersion: bed?.version,
                  })
                }
              >
                <Identify />
                <p>
                  Ends occupancy now and sends the bed for cleaning. Payment can
                  follow separately.
                </p>
              </Form>
            </details>
          )}
          {(attending ||
            reviewer ||
            (home.manager && home.staff.role !== "Nurse")) && (
            <details>
              <summary>Reassign review</summary>
              <Form
                label="Update responsibility"
                submit={(d) => save("reassign-review", d)}
              >
                <Owners r={r} home={home} />
              </Form>
            </details>
          )}
          {!open && reviewer && !r.followed && (
            <Form
              label="Complete follow-up"
              submit={(d) => save("follow-up-stay", d)}
            >
              <Field label="Contact and outcome" name="contact" multi />
            </Form>
          )}
          {r.followed && <Facts data={r.followed} />}
          {!!Object.keys(r.pendingResults || {}).length && (
            <p>
              Outstanding results · open Tests to track review and record
              patient contact.
            </p>
          )}
        </>
      )}
    </section>
  );
}
