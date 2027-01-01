import { useState } from "react";
import { Button, Check, Field, Form } from "../shared/UI";
import { portal } from "../shared/api";
import { Transactions } from "../billing/Billing";
import { Document } from "./Document";
import { suppliedNotice } from "./PrescriptionSheet";
import { RecordHistory } from "./RecordHistory";
export function Timeline({ p, doctor, read, write, safe, today }) {
  const [doc, show] = useState(),
    [message, set] = useState(""),
    [warning, warn] = useState("");
  async function submit(action, data) {
    const result = await write(action, { ...data, id: doc.id });
    show(null);
    warn(result?.supplied ? suppliedNotice : "");
  }
  return (
    <div className={doctor ? "columns" : "stack"}>
      {warning && (
        <p className="error wholeRow" role="alert">
          {warning}
        </p>
      )}
      <section className="card stack">
        <RecordHistory {...{ p, doctor, read, write }} onOpen={show} />
      </section>
      {doctor && (
        <div className="stack">
          <details className="card">
            <summary>Record a consent decision</summary>
            <Form
              label="Record decision"
              submit={async (d, f, t) => {
                await write("consent", { ...d, confirmed: true });
                t.reset();
              }}
            >
              <Field
                name="scope"
                label="Procedure or purpose"
                maxLength={200}
              />
              <Field
                name="decision"
                label="Decision"
                options={["Given", "Declined", "Withdrawn"]}
              />
              <Field
                name="evidence"
                label="Who decided, discussion and evidence"
                multi
                maxLength={1000}
              />
              <Check>
                I verified the decision. Recording it here does not change
                portal or sharing permissions.
              </Check>
            </Form>
          </details>
          <Form
            className="card stack"
            label="Set reminder"
            submit={async (d, f, t) => {
              await write("recall", d);
              t.reset();
              set("Reminder added to inbox.");
            }}
          >
            <h2>Follow-up</h2>
            <Field name="due" type="date" min={today} />
            <Field name="text" label="Reminder" multi />
            {message && <small>{message}</small>}
          </Form>
          <Form
            className="card stack"
            label="Attach image"
            submit={async (d, f, t) => {
              if (d.file.size > 530000)
                throw Error("Choose an image under 530 KB.");
              const image = await new Promise((resolve, reject) => {
                const r = new FileReader();
                r.onload = () => resolve(r.result.split(",")[1]);
                r.onerror = () => reject(Error("Cannot read file"));
                r.readAsDataURL(d.file);
              });
              await write("image", { caption: d.caption, image });
              t.reset();
            }}
          >
            <h2>Clinical image</h2>
            <Field
              name="file"
              label="JPEG or PNG · 530 KB"
              type="file"
              accept="image/png,image/jpeg"
            />
            <Field name="caption" />
          </Form>
        </div>
      )}
      {doc && (
        <Document doc={doc} close={() => show(null)}>
          {!portal && (
            <>
              {!doc.accountSite &&
                [
                  "Summary",
                  "Quote",
                  "Invoice",
                  "Receipt",
                  "Credit",
                  "Refund",
                  "Prescription",
                  "Image",
                  "Addendum",
                ].includes(doc.kind) && (
                  <Form
                    label={
                      doc.released
                        ? "Withdraw from portal"
                        : "Share with portal"
                    }
                    submit={() => submit("release", { release: !doc.released })}
                  >
                    <Check name="verify">
                      I verified this document and the authorised recipients.
                    </Check>
                  </Form>
                )}
              {doc.accountSite ? (
                <small>Use the billing desk for this account.</small>
              ) : (
                <Transactions {...{ doc, doctor, submit }} />
              )}
              {doctor &&
                doc.status === "Issued" &&
                ["Visit", "Prescription", "Summary", "Image"].includes(
                  doc.kind,
                ) && (
                  <Form
                    label={
                      doc.kind === "Prescription"
                        ? "Cancel prescription"
                        : "Add correction"
                    }
                    submit={(d) => submit("correct", d)}
                  >
                    <Field
                      name="reason"
                      label="Correction or cancellation reason"
                      multi
                    />
                  </Form>
                )}
            </>
          )}
        </Document>
      )}
    </div>
  );
}
