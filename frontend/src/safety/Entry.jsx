import { useEffect, useRef, useState } from "react";
import { Button, Field, Form, Modal } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import { PatientFields } from "./Reports";
import { readSafety } from "./client";

const names = {
  inform: "Police informed",
  record: "Add a record",
  identify: "Link the chart",
  injuries: "Update injuries",
  reported: "Report sent",
  "not-needed": "Not needed",
  take: "I will handle this",
  comment: "Add a note",
  close: "Close",
  reopen: "Open again",
};
const past = {
  Opened: "Opened",
  inform: "Police informed",
  record: "Record added",
  identify: "Chart linked",
  injuries: "Injuries updated",
  reported: "Report sent",
  "not-needed": "Marked as not needed",
  confirmed: "Diagnosis now confirmed",
  take: "Taken for review",
  comment: "Note",
  close: "Closed",
  reopen: "Opened again",
};
const now = () => new Date(Date.now() + 19800000).toISOString().slice(0, 16);
const when = (t) => {
  const at = t.length === 16 ? t + ":00+05:30" : t;
  return dateText(at) + ", " + clock(at);
};

function facts(c) {
  return [
    ["Harm", c.harm],
    ["When it happened", c.happened && when(c.happened)],
    ["Where", c.place],
    ["Brought by", c.broughtBy],
    ["Injuries", c.injuries],
    ["What happened", c.kind === "incident" && c.text],
    ["What they said", c.kind === "feedback" && c.text],
    ["How sure", c.certainty],
    ["Diagnosis", c.kind === "disease" && c.text],
    [
      "Sent to",
      c.sent &&
        [c.sent.to, c.sent.reference, when(c.sent.at)]
          .filter(Boolean)
          .join(" · "),
    ],
    ["Rating", c.rating && c.rating + " of 5"],
    ["Phone", c.phone],
    ["Done straight away", c.action],
    ["Reported by", c.reportedBy || c.takenBy],
    [
      "Police",
      c.police &&
        [
          c.police.station,
          c.police.officer,
          c.police.reference,
          when(c.police.at),
        ]
          .filter(Boolean)
          .join(" · "),
    ],
    ["Cause", c.cause],
    ["To prevent it", c.prevention],
    ["Reply to the patient", c.reply],
  ].filter(([, value]) => value);
}

function Step({ action, c, home, facility, submit }) {
  let body;
  if (action === "inform")
    body = (
      <div className="grid">
        <Field name="station" label="Police station" maxLength={120} />
        <Field
          name="officer"
          label="Officer · optional"
          maxLength={120}
          optional
        />
        <Field
          name="reference"
          label="Diary or FIR number · optional"
          maxLength={80}
          optional
        />
        <Field
          name="at"
          label="When · IST"
          type="datetime-local"
          defaultValue={now()}
        />
      </div>
    );
  else if (action === "reported")
    body = (
      <div className="grid">
        <Field
          name="to"
          label="Sent to"
          defaultValue={
            c.category === "Tuberculosis"
              ? "Ni-kshay"
              : "District surveillance office"
          }
          maxLength={120}
        />
        <Field
          name="reference"
          label="Reference number · optional"
          maxLength={80}
          optional
        />
        <Field
          name="at"
          label="When · IST"
          type="datetime-local"
          defaultValue={now()}
        />
      </div>
    );
  else if (action === "record")
    body = (
      <>
        <Field name="what" label="What" options={home.choices.records} />
        <Field name="text" label="Details" multi maxLength={500} />
      </>
    );
  else if (action === "identify")
    body = <PatientFields {...{ home, facility }} />;
  else if (action === "injuries")
    body = (
      <Field
        name="injuries"
        label="Injuries found"
        multi
        maxLength={2000}
        defaultValue={c.injuries}
      />
    );
  else if (action === "comment")
    body = <Field name="text" label="Note" multi maxLength={1000} />;
  else if (action === "close" && c.kind === "incident")
    body = (
      <>
        <Field name="cause" label="Why it happened" multi maxLength={1000} />
        <Field
          name="prevention"
          label="What will prevent it"
          multi
          maxLength={1000}
        />
      </>
    );
  else if (action === "close" && c.kind === "feedback")
    body = (
      <Field
        name="reply"
        label={
          c.fromPortal
            ? "Reply · the patient sees this in their portal"
            : "What you told them"
        }
        multi
        maxLength={1000}
      />
    );
  else
    body = (
      <Field
        name="reason"
        label={
          action === "not-needed"
            ? "Why no report is needed"
            : action === "close" && !c.police
              ? "Why the police were not needed"
              : action === "close"
                ? "How it ended"
                : "Reason"
        }
        multi
        maxLength={500}
      />
    );
  return (
    <Form key={action} label={names[action]} submit={submit}>
      {body}
    </Form>
  );
}

export function Entry({ id, facility, home, post, close, changed }) {
  const [c, set] = useState(),
    [error, fail] = useState(""),
    [action, choose] = useState("");
  const top = useRef();
  async function load() {
    fail("");
    try {
      set(await readSafety("detail", { facility, id }));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);
  async function run(name, data = {}) {
    await post(name, { ...data, id, revision: c.revision });
    choose("");
    await load();
    changed();
    top.current?.closest("dialog")?.scrollTo(0, 0);
  }
  return (
    <Modal
      title={c ? c.number : "Loading"}
      close={close}
      className="letterDialog"
    >
      <div ref={top} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!c && !error && <p role="status">Loading…</p>}
      {c && (
        <div className="stack">
          <header>
            <div>
              <h3>{c.label || c.category}</h3>
              <small>
                {[c.type, c.label && c.category, c.chart && "Chart " + c.chart]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
            </div>
            <b className={c.urgent ? "urgentTag" : ""}>{c.status}</b>
          </header>
          <dl>
            {facts(c).map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd className="lines">{value}</dd>
              </div>
            ))}
          </dl>
          <div className="chips">
            {c.actions.map((a, i) => (
              <Button
                key={a}
                primary={i === 0}
                aria-expanded={a === "take" ? undefined : action === a}
                onClick={async () => {
                  if (a !== "take") return choose(action === a ? "" : a);
                  try {
                    await run(a);
                  } catch (e) {
                    fail(e.message);
                  }
                }}
              >
                {names[a]}
              </Button>
            ))}
          </div>
          {action && (
            <Step
              key={action}
              {...{ action, c, home, facility }}
              submit={(d) => run(action, d)}
            />
          )}
          <details>
            <summary>What happened</summary>
            {c.events
              .slice()
              .reverse()
              .map((e, i) => (
                <p key={i} className="lines">
                  {when(e.at)} · {e.by} · {past[e.action] || e.action}
                  {e.note && " · " + e.note}
                </p>
              ))}
          </details>
        </div>
      )}
    </Modal>
  );
}
