import { useState } from "react";
import { Button, Field, Form, Modal } from "../shared/UI";
import { api, clock, dateText, uuid } from "../shared/api";
import { Document } from "./Document";

export const KIND = "Private notes";

export function OpenPrivate({ item, write, close, done }) {
  return (
    <Modal title="Private notes" close={close}>
      <p>
        {item.author} kept these notes private on {dateText(item.at)}. Ask them
        first. Open the notes yourself only if the patient’s safety depends on
        it.
      </p>
      <Form
        label="Open for today"
        submit={async (d) => {
          await write("private-open", { id: item.id, reason: d.reason });
          await done(item.id);
        }}
      >
        <Field
          name="reason"
          label="Why you need them now"
          multi
          minLength={10}
          maxLength={300}
        />
        <small>
          Your name, the time and this reason are recorded and sent to{" "}
          {item.author}.
        </small>
      </Form>
    </Modal>
  );
}

export function PrivateDocument({ doc, write, close, reload }) {
  const allowed = Object.entries(doc.allowed || {});
  const share = doc.colleagues && write;
  async function change(action, data) {
    await write(action, { id: doc.id, ...data });
    await reload(doc.id);
  }
  return (
    <Document doc={doc} close={close}>
      {share && (
        <section className="stack">
          <h3>Who can open these notes</h3>
          <small>
            Only you, and the people below until the date shown. The patient
            copy never includes them.
          </small>
          {allowed.map(([id, x]) => (
            <Access key={id} name={x.name} grant={x}>
              {() => change("private-stop", { to: id })}
            </Access>
          ))}
          {!!doc.colleagues.length && (
            <details>
              <summary>Allow a colleague</summary>
              <Form
                label="Allow access"
                submit={(d) =>
                  change("private-share", { to: d.to, through: d.through })
                }
              >
                <Field
                  name="to"
                  label="Clinician"
                  options={[
                    { value: "", label: "Choose a clinician" },
                    ...doc.colleagues,
                  ]}
                />
                <Field name="through" type="date" label="Until" />
              </Form>
            </details>
          )}
          {doc.opened?.map((x) => (
            <p className="notice" key={x.at + x.by}>
              {x.name} opened these on {dateText(x.at)}, {clock(x.at)}.{" "}
              {x.reason}
            </p>
          ))}
        </section>
      )}
    </Document>
  );
}

function Access({ name, grant, children: stop }) {
  const [error, fail] = useState("");
  return (
    <div className="line">
      <span className="grow">
        <strong>{name}</strong>
        <small>
          Until {dateText(grant.through)}
          {grant.emergency && " · Opened with a reason"}
        </small>
        {error && <small role="alert">{error}</small>}
      </span>
      <Button
        aria-label={"End access for " + name}
        onClick={() => stop().catch((e) => fail(e.message))}
      >
        End access
      </Button>
    </div>
  );
}

export function PrivateReview({ selected, back }) {
  return (
    <section className="stack">
      <h3>{selected.subject}</h3>
      <p>{selected.detail}</p>
      <p>
        If this was not needed for the patient’s care, speak to them or your
        clinic manager. You can also end their access in the notes.
      </p>
      <Form
        label="Mark as reviewed"
        submit={async () => {
          await api("v2/history", {
            request_id: uuid(),
            action: "private-reviewed",
            data: { key: selected.id },
          });
          back();
        }}
      />
    </section>
  );
}
