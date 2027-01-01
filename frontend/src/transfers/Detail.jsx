import { useEffect, useRef, useState } from "react";
import { Button, Check, Field, Form, Modal } from "../shared/UI";
import { act, clock, dateText, demographics } from "../shared/api";
import { choices } from "../operations/client";
import { Destination, destinationOf } from "./Letters";
import { readTransfers } from "./Transfers";

const names = {
  accept: "Accept patient",
  decline: "Decline",
  arrive: "Patient arrived",
  absent: "Did not arrive",
  reply: "Reply to hospital",
  accepted: "They accepted",
  refused: "They declined",
  leave: "Patient is leaving",
  reached: "Patient reached",
  outcome: "Record their reply",
  review: "Review reply",
  redirect: "Try another hospital",
  close: "Close",
  cancel: "Cancel",
};
const past = {
  Requested: "Requested",
  accept: "Accepted",
  decline: "Declined",
  arrive: "Arrived",
  absent: "Did not arrive",
  reply: "Reply sent",
  accepted: "Other hospital accepted",
  refused: "Other hospital declined",
  leave: "Left",
  reached: "Reached",
  outcome: "Reply recorded",
  review: "Reply reviewed",
  redirect: "Sent to another hospital",
  close: "Closed",
  cancel: "Cancelled",
};
const travel = [
  "Ambulance",
  "Ambulance with a nurse",
  "Ambulance with a doctor",
  "Own vehicle",
];

function Arrival({ c, options, home, submit }) {
  const [people, set] = useState(),
    [person, pick] = useState();
  const known = c.chart || person;
  const place =
    c.place === "Outpatient" ? (
      <Field name="lane" label="Doctor’s queue" options={options.lanes} />
    ) : (
      <p>
        {c.place === "Ward"
          ? `Next, open Ward census and request a bed. Choose “External referral” and enter ${c.number}.`
          : `Next, take the patient to emergency. Use the reference ${c.number}.`}
      </p>
    );
  return (
    <div className="stack">
      {!c.chart && !person && (
        <Form
          label="Find chart"
          submit={async (d) =>
            set((await act("lookup", { phone: d.phone })).people)
          }
        >
          <Field
            name="phone"
            label="Patient mobile number"
            type="tel"
            defaultValue={c.phone}
          />
        </Form>
      )}
      {!person &&
        people?.map((p) => (
          <Button key={p.id} onClick={() => pick(p)}>
            {p.name} · {demographics(p)}
          </Button>
        ))}
      {!person &&
        people &&
        (home.staff.role === "Reception" || home.staff.front) && (
          <Button icon="plus" onClick={() => pick({ fresh: true })}>
            New patient
          </Button>
        )}
      {known && (
        <Form
          label="Mark arrived"
          submit={(d) =>
            submit({
              lane: d.lane,
              ...(person?.fresh
                ? {
                    new: {
                      name: d.name,
                      phone: d.phone,
                      dob: d.dob || "",
                      age: d.age ? Number(d.age) : null,
                    },
                  }
                : { patientId: person?.id, identity: d.identity }),
            })
          }
        >
          {person?.fresh ? (
            <div className="grid">
              <Field
                name="name"
                label="Patient name"
                defaultValue={c.label === "Name not known" ? "" : c.label}
                maxLength={80}
              />
              <Field
                name="phone"
                label="Mobile number"
                type="tel"
                defaultValue={c.phone}
              />
              <Field
                name="dob"
                label="Birth date · optional"
                type="date"
                optional
              />
              <Field
                name="age"
                label="Or age in years"
                type="number"
                min="0"
                max="125"
                optional
              />
            </div>
          ) : (
            <>
              <strong>{person?.name || c.label}</strong>
              <Field
                name="identity"
                label={
                  "Last six characters of the chart number" +
                  (person ? "" : " · " + c.chart)
                }
                maxLength={6}
              />
            </>
          )}
          {place}
        </Form>
      )}
    </div>
  );
}

function Step({ action, c, options, home, submit }) {
  const reason = (label = "Reason") => (
    <Field name="reason" label={label} multi maxLength={500} />
  );
  if (action === "arrive") return <Arrival {...{ c, options, home, submit }} />;
  const body =
    {
      accept: (
        <>
          <Field
            name="place"
            label="Where should the patient come"
            options={[
              { value: "Outpatient", label: "Outpatient clinic" },
              "Emergency",
              { value: "Ward", label: "Ward bed" },
            ]}
          />
          <Field
            name="doctor"
            label="Doctor taking the patient"
            defaultValue={home.staff.id}
            options={choices(options.team)}
          />
          <Field
            name="expected"
            label="Expected · IST · optional"
            type="datetime-local"
            optional
            defaultValue={c.expected}
          />
          <Field
            name="note"
            label="What to bring or do on the way · optional"
            multi
            optional
            maxLength={500}
          />
        </>
      ),
      accepted: (
        <>
          <Field name="name" label="Who accepted" maxLength={120} />
          <Field
            name="expected"
            label="Expected there · IST · optional"
            type="datetime-local"
            optional
          />
          <Field
            name="note"
            label="Their instructions · optional"
            multi
            optional
            maxLength={500}
          />
        </>
      ),
      leave: (
        <>
          {c.status !== "Accepted" && (
            <>
              <p className="notice">
                The other hospital has not accepted yet. Only an emergency may
                leave now.
              </p>
              {reason("Why this cannot wait")}
            </>
          )}
          <Field name="mode" label="Travelling by" options={travel} />
          <Field
            name="escort"
            label="Who is going with the patient · optional"
            maxLength={120}
            optional
          />
          <Field
            name="condition"
            label="Condition on leaving"
            multi
            maxLength={500}
          />
          <Check name="handover">
            The letter, reports and medicines are with the patient
          </Check>
        </>
      ),
      reached: (
        <Field name="name" label="Who took over there" maxLength={120} />
      ),
      reply: (
        <>
          <Field
            name="summary"
            label="What was found and done"
            multi
            maxLength={2000}
          />
          <Field
            name="advice"
            label="Advice for the referring doctor · optional"
            multi
            optional
            maxLength={1000}
          />
          <Check name="share" required={false}>
            Show this reply in the patient’s portal
          </Check>
        </>
      ),
      outcome: (
        <>
          <Field
            name="summary"
            label="What the other hospital reported"
            multi
            maxLength={2000}
          />
          <Field
            name="doctor"
            label="Reported by · optional"
            optional
            maxLength={120}
          />
          <Field name="review" label="Your review" multi maxLength={500} />
        </>
      ),
      review: <Field name="review" label="Your review" multi maxLength={500} />,
      redirect: <Destination options={options} />,
    }[action] || reason();
  return (
    <Form
      key={action}
      label={names[action]}
      submit={(d) =>
        submit({
          ...d,
          ...(action === "redirect" ? destinationOf(d) : {}),
          ...(action === "leave"
            ? {
                travel: {
                  mode: d.mode,
                  escort: d.escort,
                  condition: d.condition,
                },
                handover: d.handover === "on",
              }
            : {}),
          share: d.share === "on",
        })
      }
    >
      {body}
    </Form>
  );
}

export function Detail({
  id,
  facility,
  home,
  options,
  post,
  show,
  close,
  changed,
}) {
  const [c, set] = useState(),
    [error, fail] = useState(""),
    [action, choose] = useState("");
  const top = useRef();
  async function load() {
    fail("");
    try {
      set(await readTransfers("detail", { facility, id }));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load();
  }, [id]);
  async function submit(data) {
    await post(action, { ...data, id, revision: c.revision });
    choose("");
    await load();
    await changed();
    top.current?.closest("dialog")?.scrollTo(0, 0);
  }
  return (
    <Modal
      title={
        c ? (c.direction === "In" ? "Coming here" : "Going out") : "Transfer"
      }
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
              <h3>{c.label}</h3>
              <small>
                {[c.about, c.phone, c.chart && "Chart " + c.chart]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
              <small>
                {c.direction === "In" ? "From " : "To "}
                {c.hospital} · {c.number}
              </small>
              {c.contact && (
                <small>
                  {[c.contact.doctor, c.contact.contact, c.contact.phone]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              )}
            </div>
            <b className={c.urgency === "Routine" ? "" : "urgentTag"}>
              {c.kind} · {c.urgency}
            </b>
          </header>
          <p className="offerLine" role="status">
            {c.attention || c.status}
            {c.expected &&
              c.status === "Accepted" &&
              ` · expected ${dateText(c.expected + ":00+05:30")}, ${clock(
                c.expected + ":00+05:30",
              )}`}
          </p>
          {c.linkEnded && (
            <p className="notice">
              The link with this hospital has ended. Update them by phone.
            </p>
          )}
          {c.answer && (
            <p>
              Their answer ·{" "}
              {[c.answer.doctor, c.answer.place, c.answer.note]
                .filter(Boolean)
                .join(" · ")}
            </p>
          )}
          {c.travel && (
            <p>
              On the way ·{" "}
              {[c.travel.mode, c.travel.escort, c.travel.condition]
                .filter(Boolean)
                .join(" · ")}{" "}
              · left {clock(c.travel.at)}
            </p>
          )}
          <dl>
            {c.police && (
              <div>
                <dt>Police case</dt>
                <dd>{c.police}</dd>
              </div>
            )}
            {Object.entries(c.labels)
              .filter(([k]) => c.letter[k])
              .map(([k, label]) => (
                <div key={k}>
                  <dt>{label}</dt>
                  <dd className="lines">{c.letter[k]}</dd>
                </div>
              ))}
            {c.reply && (
              <div>
                <dt>Reply · {c.reply.doctor}</dt>
                <dd className="lines">
                  {[c.reply.summary, c.reply.advice].filter(Boolean).join("\n")}
                </dd>
              </div>
            )}
          </dl>
          <div className="chips">
            {c.document && (
              <Button
                icon="file"
                onClick={async () => {
                  try {
                    show(await readTransfers("letter", { facility, id }));
                  } catch (e) {
                    fail(e.message);
                  }
                }}
              >
                Print letter
              </Button>
            )}
            {c.actions.map((a, i) => (
              <Button
                key={a}
                primary={i === 0}
                aria-expanded={action === a}
                onClick={() => choose(action === a ? "" : a)}
              >
                {names[a]}
              </Button>
            ))}
          </div>
          {action && (
            <Step key={action} {...{ action, c, options, home, submit }} />
          )}
          <details>
            <summary>What happened</summary>
            {c.events
              .slice()
              .reverse()
              .map((e, i) => (
                <p key={i}>
                  {dateText(e.at)} {clock(e.at)} · {e.by} ·{" "}
                  {past[e.action] || e.action} {e.note && " · " + e.note}
                </p>
              ))}
          </details>
        </div>
      )}
    </Modal>
  );
}
