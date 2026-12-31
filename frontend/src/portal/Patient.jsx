import { Contact } from "./Privacy";
import { useState } from "react";
import { Field, Form, Button, Check, Empty } from "../shared/UI";
import { api, dateText, uuid } from "../shared/api";
import { Document } from "../clinical/Document";

export function Reports({ p, doctor, write, read, safe, today, refresh }) {
  const [doc, show] = useState();
  return (
    <div className="grid cardPair">
      <section className="card stack">
        <h2>Requested reports</h2>
        {!p.reports?.length && (
          <Empty>
            No report requests. Your clinician can request a report.
          </Empty>
        )}
        {p.reports?.map((x) => {
          const pending = x.status === "Requested";
          return (
            <article className="report stack" key={x.id}>
              <header>
                <strong>{x.label}</strong>
                <b>{pending && x.due < today ? "Expired" : x.status}</b>
              </header>
              <small>
                {x.requestedBy} · Due {dateText(x.due)}
              </small>
              <p>{x.instructions}</p>
              {x.reply && <p>{x.reply}</p>}
              {doctor && pending && (
                <Button
                  onClick={safe(
                    () =>
                      confirm("Close this request?") &&
                      write("cancel-report", { id: x.id }),
                  )}
                >
                  Cancel request
                </Button>
              )}
              {doctor && x.document && (
                <Button
                  onClick={safe(async () =>
                    show(await read("document", { id: x.document })),
                  )}
                >
                  View report · {x.pages} pages
                </Button>
              )}
              {doctor && x.status === "Submitted" && (
                <Form
                  label="Send decision"
                  submit={(d) => write("review-report", { ...d, id: x.id })}
                >
                  <Field name="decision" options={["Reviewed", "Rejected"]} />
                  <Field
                    name="reply"
                    label="Message for patient"
                    multi
                    maxLength={500}
                  />
                  <Check name="reviewed">I reviewed the uploaded pages.</Check>
                </Form>
              )}
              {!doctor &&
                pending &&
                p.capabilities?.["patient.upload_requested"] !== false &&
                x.due >= today && (
                  <Form
                    label="Submit report"
                    submit={async (d) => {
                      if (d.file.size > 4194304)
                        throw Error("Maximum file size is 4 MiB.");
                      await api("portal/reports/" + x.id, d.file);
                      await refresh();
                    }}
                  >
                    <Field
                      name="file"
                      label="PDF (1–5 pages), JPEG or PNG · Up to 4 MiB"
                      type="file"
                      accept="application/pdf,image/jpeg,image/png"
                    />
                    <Check name="confirm">
                      I checked the report and consent to share it with the
                      clinic. The clinic keeps converted page images. I will
                      keep the original. This request allows one submission.
                    </Check>
                  </Form>
                )}
            </article>
          );
        })}
        {doc && <Document doc={doc} close={() => show(null)} />}
      </section>
      {doctor && p.capabilities?.["patient.upload_requested"] !== false && (
        <Form
          className="card stack"
          label="Request report"
          submit={async (d, f, t) => {
            await write("request-report", d);
            t.reset();
          }}
        >
          <h2>Request a health document</h2>
          <Field name="label" label="Report name" maxLength={120} />
          <Field name="instructions" multi optional maxLength={500} />
          <Field name="due" type="date" label="Submit by" min={today} />
          <p>
            Only the patient’s own portal account can submit. The request
            expires at the end of the selected day in India.
          </p>
        </Form>
      )}
    </div>
  );
}
export function Access({ p, write, read, safe, today, change = true }) {
  const [invite, set] = useState(),
    [log, show] = useState([]);
  return (
    <div className="grid cardPair">
      <section className="stack card">
        <h2>Portal access</h2>
        <Contact p={p} write={write} issued={set} change={change} />
        {p.grants.map((x) => (
          <div className="line" key={x.id}>
            <div className="grow">
              <strong>
                {x.name} · {x.scope}
              </strong>
              <small>
                {x.account} · Until {dateText(x.expires)}
              </small>
            </div>
            {x.enabled ? (
              <Button
                onClick={safe(
                  () =>
                    confirm("Revoke this login?") &&
                    write("revoke", { id: x.id }),
                )}
              >
                Revoke
              </Button>
            ) : (
              "Revoked"
            )}
          </div>
        ))}
        <Button onClick={safe(async () => show((await read("access")).recent))}>
          View recent access
        </Button>
        {log.map((x, i) => (
          <small key={i}>
            {new Date(x.at).toLocaleString("en-IN", {
              timeZone: "Asia/Kolkata",
            })}{" "}
            · {x.action} · {x.actor.slice(0, 8)}
          </small>
        ))}
      </section>
      {invite ? (
        <section className="card stack">
          <h2>One-time invitation</h2>
          <p>Give these details privately. The code expires in 15 minutes.</p>
          <strong>Access ID · {invite.account}</strong>
          <code>{invite.secret}</code>
          <Button onClick={() => set(null)}>Hide details</Button>
        </section>
      ) : (
        <Form
          className="stack card"
          label="Create invitation"
          submit={async (d) => {
            const secret = uuid().replaceAll("-", "");
            const { account } = await write("grant", {
              ...d,
              secret,
              verified: true,
            });
            set({ account, secret });
          }}
        >
          <h2>Invite to My care</h2>
          <Field name="name" label="Account holder" />
          <Field
            name="scope"
            label="Type of access"
            options={["Patient", "Family", "Scheduling", "Billing"]}
          />
          <Field name="expires" label="Access ends" type="date" min={today} />
          <Field name="evidence" label="Authority or consent recorded" multi />
          <Check name="verified">
            I verified identity and authority for this access.
          </Check>
        </Form>
      )}
    </div>
  );
}
export function Personal({ p, write, staff, tab }) {
  const notes = tab === "Private notes";
  const options = {
    Billing: ["Billing correction"],
    Scheduling: ["New visit", "Reschedule", "Cancel"],
  }[staff.scope] || [
    "New visit",
    "Reschedule",
    "Cancel",
    "Refill",
    "Correction",
    "Billing correction",
    "Shared history",
  ];
  const sites = p.requestSites || [];
  const [type, choose] = useState(options[0]);
  const [site, select] = useState("");
  const facility =
    sites.find((x) => x.id === site) || (sites.length === 1 ? sites[0] : null);
  const services = Object.entries(facility?.services || {});
  return (
    <div className="grid cardPair">
      <Form
        key={tab}
        className="card stack"
        label={notes ? "Save private note" : "Send to clinic"}
        submit={async (d, f, t) => {
          await write(notes ? "personal" : "request", d);
          t.reset();
          choose(options[0]);
          select("");
        }}
      >
        <h2>{notes ? "Personal health notes" : "Contact the clinic"}</h2>
        <p>
          {notes
            ? "Only you can see these notes. Copy any details you want to share into a Shared history request."
            : "For non-urgent requests only. Changes require clinic confirmation."}
        </p>
        {!notes && (
          <>
            <Field
              name="kind"
              label="Request type"
              options={options}
              value={type}
              onChange={(e) => choose(e.target.value)}
            />
            {sites.length > 1 && (
              <Field
                name="facility"
                label="Facility"
                value={site}
                options={[
                  { value: "", label: "Select facility" },
                  ...sites.map((x) => ({ value: x.id, label: x.name })),
                ]}
                onChange={(e) => select(e.target.value)}
              />
            )}
            {sites.length === 1 && (
              <input type="hidden" name="facility" value={facility.id} />
            )}
            {services.length > 0 &&
              ["Correction", "Refill", "Shared history"].includes(type) && (
                <Field
                  key={facility.id}
                  name="service"
                  label="Clinical service"
                  options={[
                    { value: "", label: "Choose a service" },
                    ...services.map(([value, label]) => ({ value, label })),
                  ]}
                />
              )}
            <small>
              {["New visit", "Reschedule", "Cancel"].includes(type)
                ? "Reception · Leave medical details out of your message."
                : type === "Billing correction"
                  ? "Billing · Include the invoice reference only."
                  : "Clinical team · For non-urgent matters."}
            </small>
          </>
        )}
        <Field
          name="text"
          label={notes ? "Note" : "Details"}
          maxLength={2000}
          multi
        />
      </Form>
      <section className="card">
        <h2>{tab}</h2>
        {(notes ? p.personal : p.requests).map((x, i) => (
          <div key={i} className="report stack">
            <small>
              {dateText(x.at)} · {x.kind || "Private"}
            </small>
            <p>{x.text}</p>
            {x.state && <b>{x.state}</b>}
            {x.reply && <p>{x.reply}</p>}
          </div>
        ))}
      </section>
    </div>
  );
}
