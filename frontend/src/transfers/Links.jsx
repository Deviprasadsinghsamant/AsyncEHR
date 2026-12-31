import { useEffect, useState } from "react";
import { Button, Empty, Field, Form } from "../shared/UI";
import { dateText } from "../shared/api";
import { errorBox } from "../operations/Parts";
import { readTransfers } from "./Transfers";

export function Links({ facility, post }) {
  const [items, set] = useState(),
    [code, show] = useState(),
    [error, fail] = useState("");
  async function load() {
    try {
      set((await readTransfers("links", { facility })).items);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load();
  }, []);
  const safe = (fn) => async () => {
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(e.message);
    }
  };
  return (
    <section className="card stack">
      <h2>Linked hospitals</h2>
      <p>
        Linked hospitals that use AsyncEHR receive your letters directly and
        answer here. They never see your charts, staff or other patients.
      </p>
      {errorBox(error)}
      {items?.length === 0 && <Empty>No linked hospitals yet.</Empty>}
      {items?.map((x) => (
        <article className="task" key={x.code}>
          <div>
            <b>{x.name}</b>
            <small>
              {x.state === "Active"
                ? "Linked " + dateText(x.since)
                : "Ended " + dateText(x.ended)}
            </small>
          </div>
          {x.state === "Active" && (
            <Button
              onClick={safe(async () => {
                if (!confirm("End the link with " + x.name + "?")) return;
                await post("link-end", { code: x.code });
                await load();
              })}
            >
              End link
            </Button>
          )}
        </article>
      ))}
      <div className="spec stack">
        <h3>Invite a hospital</h3>
        <p>
          Give this code to their manager yourself. It works once, for seven
          days.
        </p>
        {code ? (
          <>
            <output className="linkCode">{code.code}</output>
            <small>Shown once · ends {dateText(code.until)}</small>
          </>
        ) : (
          <Button onClick={safe(async () => show(await post("link-offer")))}>
            Create a code
          </Button>
        )}
      </div>
      <Form
        className="spec stack"
        label="Link hospital"
        submit={async (d, _, form) => {
          await post("link-join", { code: d.code.trim() });
          form.reset();
          await load();
        }}
      >
        <h3>Enter a code from another hospital</h3>
        <Field name="code" label="Code" autoComplete="off" maxLength={80} />
      </Form>
    </section>
  );
}
