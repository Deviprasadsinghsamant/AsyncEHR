import { IssuedSheet } from "../operations/IssuedSheet";
import { Modal, Button } from "../shared/UI";
import { PrescriptionSheet } from "./PrescriptionSheet";
import { BillSheet, CreditSheet } from "../pharmacy/Sheets";
import { diagnosisText } from "./diagnosis";
import { dateText, clock, money, demographics } from "../shared/api";
const hidden = [
  "owner",
  "orderDetails",
  "accountSite",
  "signedForm",
  "profileBase",
  "previousDraft",
  "patientFields",
  "templateRevision",
  "profileResolution",
  "intakeRevision",
  "fromTemplate",
  "insertedTests",
  "revision",
  "entry",
  "actor",
  "task",
  "active",
  "author",
  "digest",
  "pieces",
  "image",
  "mime",
  "receiver",
  "to",
  "referralFrom",
  "procedure",
  "alias",
  "id",
  "at",
  "source",
  "rank",
  "items",
  "pending",
  "reviewedBy",
  "package",
];
const prices = [
  "net",
  "tax",
  "invoiced",
  "allocated",
  "deposit",
  "due",
  "unbilled",
  "returnedToDeposit",
  "depositBalance",
  "tariff",
  "amount",
  "price",
  "total",
  "discount",
  "balance",
];
export function Details({ data, labels = data.signedForm?.fields }) {
  return (
    <dl>
      {Object.entries(data).map(([key, v]) => {
        if (
          v == null ||
          v === "" ||
          hidden.includes(key) ||
          (Array.isArray(v) && !v.length)
        )
          return null;
        return (
          <div key={key}>
            <dt>
              {key === "rx"
                ? "Medicines"
                : labels?.[key] || key.replace(/([A-Z])/g, " $1")}
            </dt>
            <dd>
              {key === "diagnoses" && Array.isArray(v) ? (
                v.map((x, i) => <p key={i}>{diagnosisText(x)}</p>)
              ) : key === "packages" && Array.isArray(v) ? (
                v.map((x) => x.name).join(", ")
              ) : Array.isArray(v) ? (
                v.map((x, i) => (
                  <article className="report" key={i}>
                    {typeof x === "object" ? (
                      <Details data={x} />
                    ) : typeof x === "number" ? (
                      String(x + 1)
                    ) : (
                      String(x)
                    )}
                  </article>
                ))
              ) : typeof v === "object" ? (
                <Details
                  data={
                    key === "specialtyFields" && data.signedForm?.order
                      ? Object.fromEntries(
                          data.signedForm.order.map((k) => [k, v[k]]),
                        )
                      : v
                  }
                  labels={key === "specialtyFields" ? labels : undefined}
                />
              ) : prices.includes(key) && typeof v === "number" ? (
                money(v)
              ) : v === true ? (
                "Yes"
              ) : (
                String(v)
              )}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
const letters = {
  need: "What is needed",
  condition: "Present condition",
  treatment: "Treatment given",
  awaited: "Results still awaited",
  precautions: "Infection or other precautions",
  policeCase: "Police case",
  contactPerson: "Contact",
  doctorRegistration: "Doctor’s registration",
  agreedBy: "Consent given by",
};
export function Document({ doc, close, children }) {
  const issued = ["Result", "Discharge"].includes(doc.kind) || doc.accountSite;
  const printable = ["Summary", "Prescription"].includes(doc.kind);
  const pharmacy = {
    "Pharmacy bill": () => <BillSheet bill={doc.content} />,
    "Pharmacy credit note": () => <CreditSheet note={doc.content} />,
  }[doc.kind];
  return (
    <Modal
      title={doc.kind}
      className={issued || printable || pharmacy ? "rxDialog" : undefined}
      close={close}
    >
      {pharmacy ? (
        pharmacy()
      ) : issued ? (
        <IssuedSheet doc={doc} />
      ) : printable ? (
        <PrescriptionSheet doc={doc} />
      ) : (
        <div className="paper stack">
          <h2>{doc.clinic}</h2>
          <strong>
            {doc.subject.name} · {demographics(doc.subject)}
          </strong>
          <p>
            {doc.author} · {dateText(doc.at)} · {clock(doc.at)} IST
          </p>
          <small>
            {doc.status} · {doc.id}
          </small>

          {doc.content.notes && doc.kind === "Private notes" ? (
            <Details
              data={doc.content.notes}
              labels={Object.fromEntries(
                Object.keys(doc.content.notes).map((k) => [k, k]),
              )}
            />
          ) : (
            <Details
              data={doc.content}
              labels={
                /^(Referral|Transfer) (letter|received)$/.test(doc.kind)
                  ? letters
                  : undefined
              }
            />
          )}
          {doc.content.image && (
            <img
              src={"data:" + doc.content.mime + ";base64," + doc.content.image}
              alt={doc.content.caption}
            />
          )}
          {doc.pages?.map((x, i) => (
            <img
              key={i}
              src={"data:image/jpeg;base64," + x}
              alt={"Rendered report page " + (i + 1)}
            />
          ))}
        </div>
      )}
      <div className="stack noPrint">
        <Button primary onClick={() => window.print()}>
          Print / Save PDF
        </Button>
        {children}
      </div>
    </Modal>
  );
}
