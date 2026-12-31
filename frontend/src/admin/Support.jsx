import { useEffect, useRef, useState } from "react";
import { api, dateText, uuid } from "../shared/api";
import { Button, Empty, Field, Form } from "../shared/UI";
import { Solve, Thread } from "../shared/Support";

export function ClinicRequests({ clinic, changed }) {
  const [data, set] = useState(),
    [error, fail] = useState("");
  const pending = useRef();
  async function load() {
    fail("");
    try {
      set(await api("admin", { action: "support-read", clinic: clinic.id }));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load();
  }, [clinic.id]);
  async function save(action, fields) {
    const key = JSON.stringify([action, fields]);
    if (pending.current?.key !== key) pending.current = { key, id: uuid() };
    set(
      await api("admin", {
        ...fields,
        action: "support-" + action,
        clinic: clinic.id,
        request_id: pending.current.id,
      }),
    );
    pending.current = null;
    changed?.();
  }
  return (
    <section className="card stack">
      <h2>Requests from the clinic</h2>
      {error && (
        <div className="error" role="alert">
          {error} <Button onClick={load}>Try again</Button>
        </div>
      )}
      {!data && !error && <p role="status">Loading requests…</p>}
      {data && !data.open.length && <Empty>No open requests.</Empty>}
      {data?.open.map((item) => (
        <details className="opsCheck" key={item.id} open={item.urgent}>
          <summary>
            {item.urgent ? "Urgent · " : ""}
            {item.category} · {item.name}, {item.role} ·{" "}
            {item.messages.at(-1).support ? "Answered" : "Waiting"}
          </summary>
          <div className="stack">
            <Thread item={item} />
            <Form
              key={item.messages.length}
              label="Send answer"
              submit={(d) => save("answer", { id: item.id, ...d })}
            >
              <Field
                multi
                name="text"
                label="Answer to the clinic"
                maxLength={data.limit}
                rows={3}
              />
            </Form>
            <Solve run={() => save("close", { id: item.id })} />
          </div>
        </details>
      ))}
      {!!data?.closed.length && (
        <details>
          <summary>Solved · {data.closed.length}</summary>
          {data.closed.map((item) => (
            <details className="opsCheck" key={item.id}>
              <summary>
                {dateText(item.closedAt)} · {item.category} · {item.closedBy}
              </summary>
              <Thread item={item} />
            </details>
          ))}
        </details>
      )}
    </section>
  );
}
