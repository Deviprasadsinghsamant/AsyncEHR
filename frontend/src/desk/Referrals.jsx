import { useState } from "react";
import { api, uuid } from "../shared/api";
import { Button, Form, Field } from "../shared/UI";

export function Referrals({ staff, refresh }) {
  const [items, set] = useState(null),
    [error, fail] = useState("");
  async function load() {
    fail("");
    try {
      set((await api("v2/referrals")).items);
    } catch (e) {
      fail(e.message);
    }
  }
  async function update(row, action, data = {}) {
    try {
      await api("v2/referrals/" + row.id, { request_id: uuid(), action, data });
      await load();
      await refresh();
    } catch (e) {
      fail(e.message);
    }
  }
  return (
    <details
      className="card"
      onToggle={(e) => {
        if (e.currentTarget.open) load();
      }}
    >
      <summary>Referrals & return reports</summary>
      <div className="stack">
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {items?.length === 0 && <small>No open referrals.</small>}
        {items?.map((r) => (
          <article className="stack patientTicket" key={r.id}>
            <strong>
              {r.name} · {r.status}
            </strong>
            <small>
              To {r.recipient} · Due {r.due}
            </small>
            <p>
              {r.reason} · {r.request}
            </p>
            {r.report && <p>Return report · {r.report}</p>}
            {staff.id === r.receiver && r.status === "Pending" && (
              <Button primary onClick={() => update(r, "accept")}>
                Accept & add to queue
              </Button>
            )}
            {staff.id === r.receiver && r.status === "Accepted" && (
              <Form
                submit={(d) => update(r, "return", d)}
                label="Send return report"
              >
                <Field
                  name="report"
                  multi
                  label="Report after signing"
                  maxLength={2000}
                />
              </Form>
            )}
            {staff.id === r.sender && r.status === "Returned" && (
              <Button onClick={() => update(r, "close")}>
                Acknowledge & close
              </Button>
            )}
          </article>
        ))}
      </div>
    </details>
  );
}
