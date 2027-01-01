import { diagnosisText } from "../clinical/diagnosis";
import { dateText, clock, demographics, money } from "../shared/api";

function Line({ label, value }) {
  if (value === undefined || value === "") return null;
  return (
    <div className="issuedLine">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
function Result({ content: c }) {
  return (
    <>
      <div className="spec">
        <h3>{c.service}</h3>
        <small>
          {c.category} · Performed {dateText(c.performed)} {clock(c.performed)}{" "}
          IST
        </small>
        {c.accession && <Line label="Accession" value={c.accession} />}
        {c.study && (
          <>
            <Line label="Study" value={c.study} />
            <p>
              {c.modality} · {c.site} · {c.side}
            </p>
          </>
        )}
      </div>
      {c.urgent && (
        <p className="notice">Marked urgent by the reporting team</p>
      )}
      {c.reason && <p>Correction · {c.reason}</p>}
      {c.observations.map((x, i) => (
        <div key={i} className="issuedItem">
          <Line label={x.name} value={x.value + " " + x.unit} />
          {x.reference && <small>Reference · {x.reference}</small>}
        </div>
      ))}
      <section>
        <h3>Findings</h3>
        <p style={{ whiteSpace: "pre-wrap" }}>{c.narrative}</p>
      </section>
      <small>
        Reported by {c.authoredBy} · {dateText(c.authoredAt)}{" "}
        {clock(c.authoredAt)} IST
      </small>
      <strong>Verified by {c.verifiedBy}</strong>
    </>
  );
}
function Financial({ content: c }) {
  return (
    <>
      <small>
        {c.facility} · {c.till} · INR {c.payer && " · " + c.payer}
      </small>
      {c.invoice && <Line label="Invoice" value={c.invoice.slice(-8)} />}
      {c.method && <Line label="Method" value={c.method} />}
      {c.reference && <Line label="Reference" value={c.reference} />}
      {(c.lines || c.pendingServices || (c.line ? [c.line] : [])).map((l) => (
        <div className="issuedItem" key={l.id}>
          <Line label={l.name} value={money(l.total)} />
          <small>
            {dateText(l.performed)} · {l.department} · {l.qty} ×{" "}
            {money(l.price)}{" "}
            {l.discount > 0 && " · Discount " + money(l.discount)}{" "}
            {l.status !== "Pending" && " · " + l.status}
          </small>
        </div>
      ))}
      {Object.entries({
        total: "Invoice total",
        amount: "Amount",
        invoiced: "Invoiced after credits",
        allocated: "Allocated",
        due: "Invoice due",
        balance: "Invoice balance at issue",
        unbilled: "Unbilled services",
        returnedToDeposit: "Returned to deposit",
        depositBalance: "Available deposit",
        net: "Net money received",
      }).map(
        ([k, label]) =>
          c[k] != null && <Line key={k} label={label} value={money(c[k])} />,
      )}
      {c.reason && <p>{c.reason}</p>}
      <small>Balances reflect the time of issue.</small>
    </>
  );
}
function DischargeSheet({ c }) {
  const date = (t) => dateText(t) + " · " + clock(t) + " IST";
  return (
    <div className="stack">
      <Line label="Admitted" value={date(c.admitted)} />
      <Line label="Clinical discharge" value={date(c.clinicalDischarge)} />
      <Line label="Disposition" value={c.disposition + " · " + c.destination} />
      {[
        ["Diagnoses", c.diagnoses],
        ["Diagnosis codes", c.coded?.map(diagnosisText).join("\n")],
        ["Procedures", c.procedures],
        ["Hospital course", c.course],
        ["Investigations", c.investigations],
        ["Condition at discharge", c.condition],
        ["Medication reconciliation", c.reconciliation],
        ["Take-home prescription", c.prescription],
        ["Instructions", c.instructions],
        ["Pending results", c.pendingTests?.join(", ")],
        ["Follow-up", c.followUp],
        [
          "Booked visit",
          c.appointment &&
            c.appointment.day +
              " · " +
              c.appointment.time +
              " IST · " +
              c.appointment.visit,
        ],
        ["Review due", date(c.followUpTime)],
        ["Contact", c.contact],
        ["References", c.references],
        ["Amendment", c.amendment],
      ].map(([label, value]) =>
        value ? (
          <section key={label}>
            <h3>{label}</h3>
            <p style={{ whiteSpace: "pre-wrap" }}>{value}</p>
          </section>
        ) : null,
      )}
      <b>Signed by {c.attending}</b>
    </div>
  );
}
export function IssuedSheet({ doc }) {
  const c = doc.content;
  return (
    <article className="prescriptionSheet issuedSheet">
      <header>
        <div>
          <strong>{doc.clinic}</strong>
          <p>
            {dateText(doc.at)} · {clock(doc.at)} IST
          </p>
        </div>
        <div>
          <h2>
            {doc.kind === "Result"
              ? "Diagnostic report · v" + c.version
              : doc.kind === "Discharge"
                ? "Discharge summary · v" + c.version
                : doc.kind}
          </h2>
          <small>Ref. {doc.id.slice(-8)}</small>
        </div>
      </header>
      <div className="rxPerson">
        <div>
          <strong>{doc.subject.name}</strong>
          <small>
            {demographics(doc.subject)} · Chart{" "}
            {doc.subject.id.slice(-6).toUpperCase()}
          </small>
        </div>
        <b>{doc.status}</b>
      </div>
      {doc.status === "Superseded" && (
        <p className="error">
          Superseded document. Contact the care team for the current report.
        </p>
      )}
      {doc.kind === "Discharge" ? (
        <DischargeSheet c={c} />
      ) : doc.kind === "Result" ? (
        <Result content={c} />
      ) : (
        <>
          <Financial content={c} />
          <strong>Issued by {doc.author}</strong>
        </>
      )}
    </article>
  );
}
