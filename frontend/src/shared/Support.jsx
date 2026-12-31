import { useEffect, useRef, useState } from "react";
import { Button, Empty, Field, Form, Modal } from "./UI";
import { api, clock, dateText, uuid } from "./api";
import "./support.css";

const planning = "Plan or billing";

export function planMessage(plan) {
  if (!plan) return "";
  const until = dateText(plan.through);
  if (plan.state === "closed") return "This clinic’s plan is closed.";
  if (plan.state === "restricted")
    return "Your plan has ended. New patients and visits are paused. Existing records stay open.";
  if (plan.state === "trial")
    return plan.days > 0
      ? `Your trial ends on ${until}.`
      : "Your trial ends today.";
  if (plan.days < 0)
    return `Your plan ended on ${until}. New patients and visits pause after ${dateText(plan.pauses)}.`;
  if (plan.state === "past_due")
    return `A payment is due. Your plan runs until ${until}.`;
  return `Your plan runs until ${until}.`;
}

export function PlanNotice({ plan, open }) {
  if (!plan) return null;
  return (
    <div className="notice row" role="status">
      <span className="grow">{planMessage(plan)}</span>
      <Button onClick={() => open(planning)}>
        {plan.state === "trial"
          ? "Continue after trial"
          : "Ask about your plan"}
      </Button>
    </div>
  );
}

export function Solve({ run }) {
  const [busy, lock] = useState(false),
    [error, fail] = useState("");
  return (
    <div className="stack">
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      <Button
        disabled={busy}
        onClick={async () => {
          lock(true);
          fail("");
          try {
            await run();
          } catch (e) {
            fail(e.message);
            lock(false);
          }
        }}
      >
        Mark as solved
      </Button>
    </div>
  );
}

export function Thread({ item }) {
  return (
    <ol className="supportThread">
      {item.messages.map((m) => (
        <li key={m.id} className={m.support ? "fromSupport" : ""}>
          <small>
            {m.name} · {dateText(m.at)}, {clock(m.at)}
          </small>
          <p>{m.text}</p>
        </li>
      ))}
    </ol>
  );
}

export function SupportPanel({ close, topic }) {
  const [data, set] = useState(),
    [error, fail] = useState(""),
    [sent, confirmSent] = useState(false);
  const pending = useRef();
  async function load() {
    fail("");
    try {
      set(await api("v2/support"));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);
  // A retry after a lost connection must not send the same message twice.
  async function send(action, fields) {
    const key = JSON.stringify([action, fields]);
    if (pending.current?.key !== key) pending.current = { key, id: uuid() };
    set(
      await api("v2/support", {
        ...fields,
        action,
        request_id: pending.current.id,
      }),
    );
    pending.current = null;
    confirmSent(action !== "close");
  }
  return (
    <Modal title="Help & support" close={close}>
      <div className="stack supportPanel">
        {error && (
          <div className="error" role="alert">
            {error} <Button onClick={load}>Try again</Button>
          </div>
        )}
        {!data && !error && <p role="status">Loading your requests…</p>}
        {data && (
          <>
            {data.plan && <p>{planMessage(data.plan)}</p>}
            {sent && (
              <p className="notice" role="status">
                Sent. The reply will appear here.
              </p>
            )}
            {data.open.map((item) => (
              <details key={item.id} className="supportItem">
                <summary>
                  {item.category}
                  <small>
                    {item.messages.at(-1).support
                      ? "Answered"
                      : "Waiting for a reply"}
                    {" · "}
                    {item.name}
                  </small>
                </summary>
                <Thread item={item} />
                <Form
                  key={item.messages.length}
                  label="Send reply"
                  submit={(d) => send("reply", { id: item.id, ...d })}
                >
                  <Field
                    multi
                    name="text"
                    label="Your reply"
                    maxLength={data.limit}
                    rows={3}
                  />
                </Form>
                <Solve run={() => send("close", { id: item.id })} />
              </details>
            ))}
            <Form
              key={data.open.length + data.closed.length}
              label="Send request"
              submit={({ urgent, ...d }) =>
                send("ask", { ...d, urgent: Boolean(urgent) })
              }
            >
              <h3>New request</h3>
              <Field
                name="category"
                label="What is this about?"
                options={data.categories}
                defaultValue={topic || data.categories[0]}
              />
              <Field
                multi
                name="text"
                label="What happened, and on which screen?"
                maxLength={data.limit}
                rows={4}
              />
              <small>
                Leave out patient names, phone numbers and medical details.
              </small>
              <label className="check">
                <input type="checkbox" name="urgent" />
                This is stopping us from seeing patients
              </label>
              <small>
                Requests are not watched around the clock. If care is affected,
                also call your support contact and follow your clinic’s paper
                backup steps.
              </small>
            </Form>
            {data.closed.length > 0 && (
              <details className="supportItem">
                <summary>Solved · {data.closed.length}</summary>
                {data.closed.map((item) => (
                  <section key={item.id}>
                    <strong>{item.category}</strong>
                    <Thread item={item} />
                  </section>
                ))}
              </details>
            )}
            {!data.open.length && !data.closed.length && (
              <Empty>No requests yet.</Empty>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
