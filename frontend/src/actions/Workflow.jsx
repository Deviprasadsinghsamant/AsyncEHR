import { useState, useEffect, useRef } from "react";
import { Button, Form, Field } from "../shared/UI";
import { api, uuid } from "../shared/api";

const labels = {
  claim: "Take request",
  takeover: "Take over overdue request",
  offer: "Offer handover",
  accept: "Accept handover",
  decline: "Decline",
  "cancel-offer": "Withdraw offer",
  acknowledge: "Acknowledge",
  close: "Resolve and reply",
  recover: "Record recovery",
  availability: "Save availability",
  policy: "Save deadlines",
};

function Command({ action, base, done, children, label }) {
  const receipt = useRef();
  return (
    <Form
      className="workflowForm"
      key={action}
      label={label || labels[action]}
      submit={async (fields) => {
        const data = { ...base, ...fields };
        if (action === "policy")
          for (const key of ["urgent", "routine"])
            data[key] = Number(data[key]);
        const signature = JSON.stringify([action, data]);
        if (receipt.current?.signature !== signature)
          receipt.current = { signature, id: uuid() };
        await api("v2/actions", {
          request_id: receipt.current.id,
          action,
          data,
        });
        done();
      }}
    >
      {children}
    </Form>
  );
}

export function RequestPanel({ selected, back, today }) {
  const [request, set] = useState(),
    [error, fail] = useState(""),
    [action, choose] = useState("");
  const delivery = selected.kind === "delivery";
  useEffect(() => {
    let active = true;
    api(
      "v2/actions/" + (delivery ? "delivery/" : "request/") + selected.id,
    ).then(
      (r) => {
        if (active) {
          set(r);
          choose(r.actions?.[0] || "");
        }
      },
      (e) => active && fail(e.message),
    );
    return () => {
      active = false;
    };
  }, [selected.id, delivery]);
  if (error)
    return (
      <div role="alert" className="error">
        {error}
      </div>
    );
  if (!request) return <small role="status">Checking assignment…</small>;
  if (delivery)
    return (
      <Command action="recover" base={{ id: selected.id }} done={back}>
        <small>{request.recipient}</small>
        <strong>{selected.subject}</strong>
        <p>
          {selected.detail}. Check the recipient through clinic records before
          contacting them. This records the fallback only. Clinical work stays
          open.
        </p>
        <Field
          name="reason"
          multi
          maxLength={500}
          label="Contact method, time and outcome"
        />
      </Command>
    );
  const r = request;
  return (
    <section className="workCase">
      <div className="workPanel">
        <strong>
          {r.kind}
          {r.name ? " · " + r.name : ""}
        </strong>
        <small>
          {r.chart && "Chart ending " + r.chart + " · "}
          {r.owner} · Due {r.due} · {r.state}
        </small>
        {r.text && <p>{r.text}</p>}
        {r.reply && <small>Last reply · {r.reply}</small>}
        {r.handover && (
          <small>
            Offered to {r.recipient} · {r.note}
          </small>
        )}
      </div>
      {!r.actions.length ? (
        <p>
          Arrange active coverage with the facility manager. Only the assigned
          team can handle this request.
        </p>
      ) : (
        <>
          {r.actions.length > 1 && (
            <Field
              label="Next action"
              options={r.actions.map((value) => ({
                value,
                label:
                  r.kind === "Recall" && value === "close"
                    ? "Complete follow-up"
                    : labels[value],
              }))}
              value={action}
              onChange={(e) => choose(e.target.value)}
            />
          )}
          <Command
            action={action}
            key={action}
            label={
              r.kind === "Recall" && action === "close"
                ? "Complete follow-up"
                : undefined
            }
            done={back}
            base={{ id: r.id, revision: r.revision }}
          >
            {action === "offer" && (
              <>
                <Field
                  name="to"
                  label="Covering colleague"
                  options={Object.entries(r.choices).map(([value, label]) => ({
                    value,
                    label,
                  }))}
                />
                <Field
                  name="through"
                  type="date"
                  min={today}
                  defaultValue={today}
                  label="Accept by (IST)"
                />
                <small>
                  You remain responsible until your colleague accepts.
                </small>
              </>
            )}
            {["offer", "decline", "cancel-offer", "takeover"].includes(
              action,
            ) && (
              <Field
                name="reason"
                label="Reason for the team"
                multi
                maxLength={300}
              />
            )}
            {["close", "acknowledge"].includes(action) && (
              <>
                <small>
                  {r.kind === "Recall"
                    ? "Document the follow-up outcome. This note stays with the care team."
                    : "Replies do not change bookings or prescriptions. Complete the requested action in its workspace before closing."}
                </small>
                <Field
                  name="reply"
                  label={
                    r.kind === "Recall"
                      ? "Follow-up note"
                      : "Reply visible to the requester"
                  }
                  maxLength={500}
                  multi
                />
              </>
            )}
            {["accept", "claim"].includes(action) && (
              <small>
                Take responsibility for this request. Open it again to reply.
              </small>
            )}
          </Command>
        </>
      )}
    </section>
  );
}

function Policy({ settings, done }) {
  const [site, select] = useState(Object.keys(settings.policies)[0]);
  const current = settings.policies[site];
  return (
    <details className="workPanel">
      <summary>Result review deadlines</summary>
      <Field
        label="Facility"
        value={site}
        options={Object.entries(settings.policies).map(([value, s]) => ({
          value,
          label: s.name,
        }))}
        onChange={(e) => select(e.target.value)}
      />
      <Command
        action="policy"
        key={site}
        base={{ facility: site, revision: settings.revision }}
        done={done}
      >
        <small>
          Use the clinical lead’s agreed times. New reviews only. Zero means
          immediate review. Urgent contact stays immediate.
        </small>
        <div className="workPair">
          <Field
            label="Urgent · minutes"
            name="urgent"
            type="number"
            min="0"
            max="1440"
            defaultValue={current.urgent ?? 0}
          />
          <Field
            label="Routine · minutes"
            name="routine"
            type="number"
            min="1"
            max="10080"
            defaultValue={current.routine ?? 1440}
          />
        </div>
      </Command>
    </details>
  );
}

export function Shift({ data, rows, filter, done }) {
  const settings = data.workflow;
  const [away, mark] = useState(Boolean(settings?.away));
  const counts = Object.entries(
    rows.reduce((map, row) => {
      map[row.group] = (map[row.group] || 0) + 1;
      return map;
    }, {}),
  );
  const exceptions = [
    ["late", "Overdue"],
    ["unassigned", "No owner"],
    ["handover", "Handover"],
    ["escalated", "Escalated"],
  ];
  return (
    <section className="shiftOverview">
      {data.warnings?.map((message) => (
        <div role="status" className="workCaution" key={message}>
          {message}
        </div>
      ))}
      {settings?.away && (
        <small>Unavailable for requests through {settings.away} IST</small>
      )}
      <details className="workPanel">
        <summary>
          Shift summary · {rows.length} open
          {data.more.length || data.warnings?.length ? " · Partial" : ""}
        </summary>
        <small>
          Current authorised work across loaded pages, including earlier days.
          Refresh before leaving.{" "}
          {data.more.length > 0 &&
            "Load every remaining page to check the shift."}
        </small>
        <div className="shiftCounts">
          {exceptions.map(([status, name]) => (
            <Button
              key={status}
              onClick={() => filter({ status, group: "", text: "" })}
            >
              {name} <b>{rows.filter((x) => x[status]).length}</b>
            </Button>
          ))}
        </div>
        {counts.length > 0 && (
          <div className="shiftTeams">
            {counts.map(([group, count]) => (
              <Button
                key={group}
                onClick={() => filter({ group, status: "all", text: "" })}
              >
                {group} <b>{count}</b>
              </Button>
            ))}
          </div>
        )}
        {settings?.canPause && (
          <details>
            <summary>My request coverage</summary>
            <Command
              action="availability"
              base={{ revision: settings.revision, through: "" }}
              done={done}
            >
              <small>
                Offer active work to a colleague first. Away status returns
                requests to available staff. Arrange diagnostic cover separately
                in Orders and results.
              </small>
              <Field
                label="Availability"
                value={away ? "away" : "here"}
                options={[
                  { value: "here", label: "Available" },
                  { value: "away", label: "Away" },
                ]}
                onChange={(e) => mark(e.target.value === "away")}
              />
              {away && (
                <Field
                  type="date"
                  label="Away through (IST)"
                  name="through"
                  min={data.today}
                  defaultValue={settings.away || data.today}
                />
              )}
            </Command>
          </details>
        )}
        {settings && Object.keys(settings.policies).length > 0 && (
          <Policy settings={settings} done={done} />
        )}
      </details>
    </section>
  );
}
