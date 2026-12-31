import { useEffect, useState, useRef } from "react";
import { Field, Button, Check, Form } from "../shared/UI";
import { clock, dateText, demographics } from "../shared/api";
import { Details, Document } from "../clinical/Document";
import { Pages, errorBox } from "./Parts";
import { choices } from "./client";
import { sides } from "./OrderFields";
import { LabExchange } from "../interop/Exchange";
import { BookTest } from "./BookTest";

const labels = {
  accept: "Accept order",
  decline: "Decline",
  cancel: "Cancel order",
  collect: "Collect specimen",
  receive: "Receive specimen",
  reject: "Reject specimen",
  schedule: "Book scan",
  unschedule: "Free scan slot",
  perform: "Confirm performed",
  report: "Draft report",
  verify: "Verify & finalise",
  return: "Return for changes",
  correct: "Correct report",
  acknowledge: "Acknowledge",
  "follow-up": "Record action",
  release: "Release to patient",
  withdraw: "Withdraw release",
  cover: "Assign cover",
  "offer-cover": "Offer handover",
  "accept-cover": "Accept handover",
  "decline-cover": "Decline handover",
  "cancel-cover": "Cancel handover",
  "complete-follow-up": "Complete follow-up",
  contact: "Log direct contact",
  "request-file": "Request upload",
  "link-file": "Link reviewed file",
  "review-file": "Review upload",
  takeover: "Take over work",
  "offer-again": "Offer the test again",
  booked: "Time booked",
  moved: "Time changed",
  freed: "Booking cancelled",
  missed: "Missed",
  refused: "Patient refused",
  later: "Patient will decide later",
  arrived: "Arrived",
  safety: "Safety answers",
  cleared: "Cleared for test",
};
function Command({ action, row, today, submit }) {
  const lab = row.category === "Laboratory",
    [count, more] = useState(0),
    [outcome, setOutcome] = useState("");
  const input = (name, label, optional = false, maxLength = 100) => (
    <Field {...{ name, label, optional, maxLength }} />
  );
  const uploadOptions = (row.uploads || [])
    .filter((x) =>
      action === "review-file"
        ? x.status === "Submitted"
        : x.status === "Reviewed",
    )
    .map((x) => ({ value: x.id, label: x.label + " · " + dateText(x.at) }));
  return (
    <Form
      className="spec stack"
      label={labels[action]}
      submit={(d) => {
        const payload = { ...d };
        if (d.minutes) payload.minutes = Number(d.minutes);
        if (d.urgent) payload.urgent = true;
        if (count)
          payload.observations = Array.from({ length: count }, (_, i) => ({
            name: d["measure" + i],
            value: d["value" + i],
            unit: d["unit" + i],
            reference: d["reference" + i],
          }));
        return submit(action, payload);
      }}
    >
      <h3>{labels[action]}</h3>
      {action === "accept" && input("queue", "Performing station or queue")}
      {["collect", "receive", "perform"].includes(action) && (
        <>
          <small>
            Confirm two patient identifiers. Enter the last six characters of
            the matched chart.
          </small>
          {input("identity", "Chart suffix", false, 6)}
        </>
      )}
      {lab &&
        ["collect", "receive", "reject", "perform"].includes(action) &&
        input("accession", "Specimen accession", false, 80)}
      {action === "schedule" && (
        <>
          <Field
            name="start"
            label="Start · IST"
            type="datetime-local"
            min={today + "T00:00"}
          />
          <div className="grid">
            <Field
              name="minutes"
              label="Duration · minutes"
              type="number"
              min="1"
              max="480"
              defaultValue="30"
            />
            {input("resource", "Scanner ID", false, 60)}
            {input("modality", "Modality", false, 60)}
            <Field
              name="site"
              label="Anatomical site"
              defaultValue={row.site}
              maxLength={100}
            />
            <Field
              name="side"
              label="Side"
              defaultValue={row.side}
              options={sides}
            />
          </div>
        </>
      )}
      {action === "perform" && !lab && input("study", "External study ID")}
      {action === "perform" && row.booking?.room && !lab && (
        <div className="grid">
          <Field
            name="site"
            label="Body part scanned"
            defaultValue={row.booking.site}
            maxLength={100}
          />
          <Field
            name="side"
            label="Side"
            defaultValue={row.booking.side}
            options={sides}
          />
        </div>
      )}
      {["report", "correct"].includes(action) && (
        <>
          {row.service?.template && (
            <p>Reporting guide · {row.service.template}</p>
          )}
          <Field
            multi
            name="narrative"
            label="Report narrative"
            maxLength={4000}
          />
          {Array.from({ length: count }, (_, i) => (
            <div className="grid" key={i}>
              {input("measure" + i, "Observation", false, 80)}
              {input("value" + i, "Value", false, 120)}
              {input("unit" + i, "Unit", false, 40)}
              {input("reference" + i, "Reference · if supplied", true, 150)}
            </div>
          ))}
          <div className="row">
            <Button
              icon="plus"
              disabled={count >= 30}
              onClick={() => more(count + 1)}
            >
              Observation
            </Button>
            {count > 0 && (
              <Button onClick={() => more(count - 1)}>Remove last</Button>
            )}
          </div>
        </>
      )}
      {["report", "correct", "verify"].includes(action) && (
        <Check name="urgent" required={false}>
          Urgent finding · contact the responsible clinician now
        </Check>
      )}
      {["cover", "offer-cover"].includes(action) && (
        <>
          <Field
            name="cover"
            label="Covering clinician"
            options={choices(row.covers).filter(
              (x) =>
                x.value !==
                (action === "offer-cover" ? row.selfId : row.requester),
            )}
          />
          <Field
            name="through"
            type="date"
            label="Through date · IST"
            min={today}
          />
        </>
      )}
      {action === "follow-up" && (
        <>
          <Field
            name="outcome"
            label="Review outcome"
            value={outcome}
            onChange={(e) => setOutcome(e.target.value)}
            options={[
              { value: "", label: "Select outcome" },
              "Discussed",
              "Further action",
              "No follow-up",
            ]}
          />
          {outcome === "Further action" && (
            <Field
              name="followDue"
              type="date"
              label="Follow up by · IST"
              min={today}
            />
          )}
          <Field
            name="followUp"
            multi
            label="Private clinical action or follow-up plan"
            maxLength={1000}
          />
          {row.status === "Final" && (
            <Field
              name="patientStep"
              multi
              label="Patient next step · visible when released (optional)"
              optional
              maxLength={500}
            />
          )}
        </>
      )}
      {[
        "cancel",
        "decline",
        "reject",
        "unschedule",
        "return",
        "correct",
        "cover",
        "takeover",
        "offer-cover",
        "decline-cover",
        "cancel-cover",
        "complete-follow-up",
        "contact",
      ].includes(action) && (
        <Field
          name="reason"
          label={
            action === "contact"
              ? "Whom you contacted, how and outcome"
              : "Reason"
          }
          multi
          maxLength={500}
        />
      )}
      {action === "request-file" && (
        <>
          <Field name="due" type="date" label="Upload by" min={today} />
          {input("instructions", "Patient instructions", true, 500)}
        </>
      )}
      {["link-file", "review-file"].includes(action) && (
        <Field
          name="upload"
          label="Patient-supplied file"
          options={uploadOptions}
        />
      )}
      {action === "review-file" && (
        <>
          <Field
            name="decision"
            label="Review outcome"
            options={["Reviewed", "Rejected"]}
          />
          {input("reply", "Reply to patient", false, 200)}
        </>
      )}
      {action === "release" && (
        <small>
          Share the verified report with authorised portal recipients.{" "}
          {row.patientStep && "Next step · " + row.patientStep}
        </small>
      )}
    </Form>
  );
}

export function Diagnostics({ initial, query, post, staff, today, busy }) {
  const [list, set] = useState(),
    [order, view] = useState(),
    [error, fail] = useState(""),
    [action, select] = useState(""),
    [doc, show] = useState(),
    [receipt, setReceipt] = useState(null),
    [booking, book] = useState(false),
    [filter, search] = useState("");
  const seq = useRef(0);
  async function load(id, page = -1) {
    const n = ++seq.current;
    fail("");
    try {
      const data = await query(id ? "order" : "orders", { id, page });
      if (n !== seq.current) return;
      select("");
      if (id) view(data);
      else {
        view(null);
        set(data);
      }
      window.scrollTo(0, 0);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load(initial?.kind === "order" ? initial.id : undefined);
  }, [initial]);
  function line(r) {
    return (
      <article className="task" key={r.id}>
        <div>
          <b>
            {r.label} · {r.name}
          </b>
          <small className="status">
            {r.status} · {r.review} {r.partnerState && " · " + r.partnerState}{" "}
            {r.needsCover && " · Assign cover"}
          </small>
          <small>
            {r.priority} · {r.requestedBy} · {dateText(r.updated)}{" "}
            {clock(r.updated)}
          </small>
        </div>
        <Button primary={r.urgent} disabled={busy} onClick={() => load(r.id)}>
          Open
        </Button>
      </article>
    );
  }
  const rows = list?.items.filter((x) =>
    [x.label, x.name, x.status, x.review, x.requestedBy, x.partnerState]
      .join(" ")
      .toLowerCase()
      .includes(filter.toLowerCase()),
  );
  const r = order;
  return (
    <>
      {errorBox(error)}
      {r ? (
        <>
          <header className="row">
            <Button
              icon="back"
              disabled={busy}
              onClick={() => load("", list?.page)}
            >
              Worklist
            </Button>
            <Button disabled={busy} icon="refresh" onClick={() => load(r.id)}>
              Refresh
            </Button>
          </header>
          <section className={"card stack " + (r.urgent ? "attention" : "")}>
            <header>
              <div>
                <small>
                  {r.destination} · {r.category} · {r.priority}
                </small>
                <h2>{r.name}</h2>
              </div>
              <b>
                {r.status} · {r.review}
              </b>
            </header>
            <div className="spec">
              <strong>
                {r.label} · Chart {r.patient.slice(-6).toUpperCase()}
              </strong>
              <small>
                {demographics(r.patientHeader)} · Phone ending{" "}
                {r.patientHeader.ending}
              </small>
              <small>
                Ordered by {r.requestedBy} · {dateText(r.ordered)}{" "}
                {clock(r.ordered)}
              </small>
              {r.handover && (
                <p className="notice">
                  Handover pending · {r.handover.by} to {r.handover.name}{" "}
                  through {r.handover.through}. Responsibility stays with the
                  current reviewer until accepted.
                </p>
              )}
              {(r.uploadDue ||
                (["Pending", "Acknowledged", "Awaiting verification"].includes(
                  r.review,
                ) &&
                  r.reviewDue)) && (
                <small>
                  Review by {dateText(r.uploadDue || r.reviewDue)} ·{" "}
                  {clock(r.uploadDue || r.reviewDue)} IST
                </small>
              )}
              {r.chase && (
                <p>
                  Follow up by {r.chase}
                  {r.versions.length > 1 && r.review !== "Action recorded"
                    ? " · Previous follow-up remains open. Review the corrected report and explicitly complete the outstanding action."
                    : ""}
                </p>
              )}
              {r.coverName && (
                <small>
                  Cover · {r.coverName} through {r.through}
                </small>
              )}
              {r.operatorName && (
                <small>
                  {r.operatorName} · {r.queue}
                </small>
              )}
            </div>
            {r.needsCover && (
              <div className="notice">
                No available reviewer. Contact the clinical team now and assign
                a covering clinician.
              </div>
            )}
            {(r.urgent || r.priority === "Urgent") && (
              <div role="alert" className="notice">
                Urgent · use direct clinical contact and confirm handoff.{" "}
                {r.contact?.details}
              </div>
            )}
            <div>
              {[
                r.site,
                r.side !== "Unspecified" && r.side,
                r.instructions,
                r.service?.requirements,
              ]
                .filter(Boolean)
                .join(" · ")}
            </div>
            {r.repeat && <p>Repeat test · {r.repeat}</p>}
            {r.precaution && (
              <p className="notice">Safety note · {r.precaution}</p>
            )}
            {r.refused && (
              <p className="notice">
                Patient refused this test · {r.refused.reason} · {r.refused.by}.
                Cancel the order or offer it again.
              </p>
            )}
            {r.safetyHold && (
              <p className="notice">
                A doctor must clear the safety answers before this test.
              </p>
            )}
            {r.booking && (
              <small>
                {r.booking.arrived && "Arrived · "}
                {r.booking.modality} · {r.booking.resource} ·{" "}
                {r.booking.start.replace("T", " ")} IST · {r.booking.site} ·{" "}
                {r.booking.side}
              </small>
            )}
            {r.samples.map((s) => (
              <div key={s.accession} className="spec">
                {s.accession} ·{" "}
                {s.rejected
                  ? "Rejected · " + s.reason
                  : s.received
                    ? "Received"
                    : "Collected"}
                <small>
                  {s.by} · {dateText(s.collected)} {clock(s.collected)}{" "}
                  {s.replaces && " · Replaces " + s.replaces}
                </small>
              </div>
            ))}
            {r.study && <small>Study · {r.study}</small>}
            {receipt?.id === r.id && receipt.revision === r.revision && (
              <p className="notice" role="status">
                {receipt.duplicate
                  ? "Identical reply already received. No clinical changes."
                  : "Partner action recorded."}
              </p>
            )}
            <LabExchange
              key={r.id + r.revision}
              {...{ r, busy, today }}
              refresh={async () =>
                (await query("order", { id: r.id })).dispatch
              }
              submit={async (a, d) => {
                const result = await post(a, {
                  ...d,
                  id: r.id,
                  revision: r.revision,
                  patient: r.patient,
                });
                setReceipt(result);
                await load(r.id);
              }}
            />
            {r.returned && <p>Returned · {r.returned}</p>}
            {r.status === "Preliminary" && (
              <div className="spec">
                <h3>Preliminary · {r.preliminary.authoredBy}</h3>
                <Details data={r.preliminary} />
              </div>
            )}
            {r.reports
              ?.slice()
              .reverse()
              .map((doc, i) => (
                <div className="spec" key={doc.id}>
                  <header>
                    <b>
                      Version {doc.content.version} · {doc.status} ·{" "}
                      {doc.released ? "Shared" : "Internal"}
                    </b>
                    <Button onClick={() => show(doc)}>View</Button>
                  </header>
                  {i === 0 && <Details data={doc.content} />}
                </div>
              ))}
            {r.uploads?.map((x) => (
              <div key={x.id} className="line">
                <div className="grow">
                  Patient supplied · {x.status}
                  <small>
                    Due {x.due} · {x.reply}
                  </small>
                </div>
                {x.document && (
                  <Button
                    onClick={async () => {
                      try {
                        show(await query("upload", { id: r.id, upload: x.id }));
                      } catch (e) {
                        fail(e.message);
                      }
                    }}
                  >
                    View upload
                  </Button>
                )}
              </div>
            ))}
            {r.actionHistory?.map((x) => (
              <p key={x.at}>
                v{x.version} · {x.by} · {x.outcome} {x.action}
                {x.patientStep && (
                  <small>Patient next step · {x.patientStep}</small>
                )}
              </p>
            ))}
            <div className="chips">
              {r.rooms &&
                ["Ordered", "Accepted", "Scheduled"].includes(r.status) &&
                !r.refused && (
                  <Button
                    icon="calendar"
                    disabled={busy}
                    onClick={() => book(true)}
                  >
                    {r.booking ? "Booking" : "Book a time"}
                  </Button>
                )}
              {r.actions
                .filter((a) => !a.startsWith("partner-"))
                .filter(
                  (a) => !r.rooms || !["schedule", "unschedule"].includes(a),
                )
                .filter(
                  (a) =>
                    (a !== "link-file" && a !== "review-file") ||
                    r.uploads?.some(
                      (x) =>
                        x.status ===
                        (a === "link-file" ? "Reviewed" : "Submitted"),
                    ),
                )
                .map((a) => (
                  <Button
                    disabled={busy}
                    key={a}
                    primary={a === action}
                    onClick={() => select(a === action ? "" : a)}
                  >
                    {labels[a]}
                  </Button>
                ))}
            </div>
            {action && (
              <Command
                key={r.id + action + r.revision}
                {...{ action, row: r, today }}
                submit={async (a, d) => {
                  await post(a, {
                    ...d,
                    id: r.id,
                    revision: r.revision,
                    patient: r.patient,
                  });
                  await load(a === "decline-cover" ? "" : r.id);
                }}
              />
            )}
            <details>
              <summary>Order history</summary>
              {r.events
                .slice()
                .reverse()
                .map((e, i) => (
                  <p key={i}>
                    {dateText(e.at)} {clock(e.at)} · {e.by} ·{" "}
                    {labels[e.action] || e.action} {e.reason}
                  </p>
                ))}
            </details>
          </section>
        </>
      ) : (
        <>
          {list?.critical.length > 0 && (
            <section className="card stack attention">
              <h2>Urgent follow-up</h2>
              {list.critical.map(line)}
            </section>
          )}
          <section className="card stack">
            <header>
              <h2>Worklist</h2>
              <Button icon="refresh" onClick={() => load()}>
                Refresh
              </Button>
            </header>
            {list?.items.some((x) => x.partnerState) && (
              <div className="bridge stack">
                <strong>Partner reconciliation · this page</strong>
                <div className="bridgeActions">
                  {[
                    ...new Set(
                      list.items.map((x) => x.partnerState).filter(Boolean),
                    ),
                  ].map((state) => (
                    <Button
                      key={state}
                      primary={filter === state}
                      onClick={() => search(filter === state ? "" : state)}
                    >
                      {state} ·{" "}
                      {
                        list.items.filter((x) => x.partnerState === state)
                          .length
                      }
                    </Button>
                  ))}
                </div>
              </div>
            )}
            <Field
              name="filter"
              label="Filter this page"
              placeholder="Patient, service or status"
              value={filter}
              optional
              onChange={(e) => search(e.target.value)}
            />
            {rows?.map(line)}
            {rows?.length === 0 && (
              <small>No matching orders on this page.</small>
            )}
            <Pages list={list} load={(page) => load("", page)} />
          </section>
        </>
      )}
      {doc && <Document doc={doc} close={() => show(null)} />}
      {booking && r && (
        <BookTest
          facility={r.facility}
          id={r.id}
          urgentDesk
          close={() => book(false)}
          done={() => load(r.id)}
        />
      )}
    </>
  );
}
