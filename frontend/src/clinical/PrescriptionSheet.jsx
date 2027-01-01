import { clock, dateText, demographics } from "../shared/api";
import { Icon } from "../shared/Icon";
import "./prescription.css";

function Block({ label, children }) {
  return children ? (
    <section className="rxBlock">
      <h3>{label}</h3>
      {children}
    </section>
  ) : null;
}

/** Shown after a doctor cancels a prescription the pharmacy has already filled. */
export const suppliedNotice =
  "Prescription cancelled. The pharmacy has already given some of these medicines, so call the patient now.";

export function PrescriptionSheet({ doc }) {
  const c = doc.content,
    rx = c.rx || [],
    patient = doc.subject;
  return (
    <article className="prescriptionSheet">
      <header>
        <div>
          <strong>
            <Icon name="clinic" />
            {doc.clinic}
          </strong>
          <p>{doc.author}</p>
          {c.specialty && (
            <small>
              {c.facility} · {c.specialty} · Form v{c.formRevision}
            </small>
          )}
          {c.registration && (
            <small>
              {c.registration === "DEMO ONLY"
                ? "DEMO ONLY · Not for dispensing"
                : "Registration " + c.registration}
            </small>
          )}
        </div>
        <div>
          <h2>
            {doc.kind === "Prescription"
              ? "Prescription"
              : "Consultation summary"}
          </h2>
          <p>
            {dateText(doc.at)} · {clock(doc.at)} IST
          </p>
          <small>Ref. {doc.id.slice(-10).toUpperCase()}</small>
        </div>
      </header>
      <div className="rxPerson">
        <div>
          <small>Patient</small>
          <strong>{patient.name}</strong>
        </div>
        <div>
          <small>{demographics(patient)}</small>Chart{" "}
          {patient.id.slice(-8).toUpperCase()}
        </div>
        <b>{doc.status}</b>
      </div>
      {(doc.status === "Cancelled" || doc.status === "Amended") && (
        <p className="rxCancelled">
          {doc.status} · Check the correction in the patient record before use.
        </p>
      )}
      <div className="rxFacts">
        {[
          ["Chief complaint", c.complaint],
          ["Clinical assessment", c.assessment],
          ["Examination", c.exam],
          ["Treatment plan", c.plan],
        ].map(
          ([label, text]) =>
            text && (
              <Block key={label} label={label}>
                <p>{text}</p>
              </Block>
            ),
        )}
      </div>
      {c.teeth?.length > 0 && (
        <Block label="Dental findings">
          {c.teeth.map((f, i) => (
            <p key={i}>
              <b>
                FDI {f.tooth} · {f.surface}
              </b>{" "}
              — {f.finding}
              {f.note && " · " + f.note}
            </p>
          ))}
        </Block>
      )}
      {c.treatmentPlan && (
        <Block label="Planned care">
          <p>{c.treatmentPlan}</p>
          {c.plannedProcedures?.length > 0 && (
            <p>{c.plannedProcedures.join(" · ")}</p>
          )}
          {c.plannedSittings?.map((s, i) => (
            <p key={i}>
              {i + 1}. {s.label}
              {s.gap > 0 && " · " + s.gap + " days later"}
            </p>
          ))}
        </Block>
      )}
      {rx.length > 0 && (
        <section className="rxOrders">
          <h3>℞ &nbsp; Medicines</h3>
          {rx.map(({ medicine: m, ...line }, i) => (
            <div className="rxMedicine" key={i}>
              <div>
                <strong>
                  {i + 1}. {m.name}
                </strong>
                <small>
                  {[m.ingredient, m.strength, m.form]
                    .filter(
                      (x) =>
                        x && !m.name.toLowerCase().includes(x.toLowerCase()),
                    )
                    .join(" · ")}
                </small>
              </div>
              {line.quantity && <b>Qty. {line.quantity}</b>}
              <p>
                {[
                  line.dose && "Dose " + line.dose,
                  line.route,
                  line.timing,
                  line.duration,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              {line.directions && <p>{line.directions}</p>}
            </div>
          ))}
        </section>
      )}
      {c.tests?.length > 0 && (
        <Block label="Investigations & imaging">
          <ol>
            {c.tests.map((name, i) => (
              <li key={i}>{name}</li>
            ))}
          </ol>
        </Block>
      )}
      {c.instructions && (
        <Block label="Next steps · अगले कदम">
          {c.instructions.goal && <p>Goal · {c.instructions.goal}</p>}
          {c.instructions.goalHi && (
            <p lang="hi">लक्ष्य · {c.instructions.goalHi}</p>
          )}
          {c.instructions.nextStep && <p>{c.instructions.nextStep}</p>}
          {c.instructions.nextStepHi && (
            <p lang="hi">{c.instructions.nextStepHi}</p>
          )}
          {c.instructions.reviewDate && (
            <p>
              Suggested review · अगली समीक्षा ·{" "}
              {dateText(c.instructions.reviewDate)}
            </p>
          )}
        </Block>
      )}
      {c.advice && (
        <Block label="Patient advice">
          <p>{c.advice}</p>
        </Block>
      )}
      {(c.followUp || c.nextAppointment) && (
        <Block label="Follow-up">
          {c.followUp && <p>{c.followUp}</p>}
          {c.nextAppointment && (
            <p>
              Booked at signing · {dateText(c.nextAppointment.slice(0, 10))} ·{" "}
              {clock(c.nextAppointment.slice(-5))} IST
            </p>
          )}
        </Block>
      )}
      <footer>
        <div>
          <small>Document reference</small>
          {doc.id}
        </div>
        <div>
          <strong>{doc.author}</strong>
          <small>Signed in the clinic record</small>
        </div>
      </footer>
    </article>
  );
}
