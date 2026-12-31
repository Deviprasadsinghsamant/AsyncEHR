import { useState } from "react";
import { Button, Field, Form, Check } from "../../shared/UI";
import { clock } from "../../shared/api";
import { download } from "./Compare";

export function Lab({ request }) {
  const [lab, set] = useState(null),
    [busy, lock] = useState(false),
    [error, fail] = useState(""),
    [message, edit] = useState("");
  const state = lab?.state;
  const ended = ["Abandoned", "Closed"].includes(state);
  async function run(action, d = {}) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      const r = await request("lab-" + action, {
        ...d,
        revision: lab?.revision || 0,
      });
      set(r);
      edit("");
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  async function upload(e) {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    edit("");
    if (file.size > 4096)
      return fail("Choose a synthetic JSON response under 4 KB.");
    try {
      edit(await file.text());
    } catch {
      fail("The file could not be read.");
    }
  }
  function receive() {
    try {
      return run("receive", { message: JSON.parse(message) });
    } catch {
      fail("Check the JSON response.");
    }
  }
  return (
    <section className="card stack">
      <div className="pilotRow">
        <h2>Partner lab rehearsal</h2>
        <Button disabled={busy} onClick={() => run("read")}>
          {lab ? "Reload run" : "Load run"}
        </Button>
      </div>
      <small>
        File exchange for a synthetic order. No network delivery or chart
        writes. Use only the supplied fictional identifiers and values.
      </small>
      {lab && (
        <fieldset disabled={busy} className="stack">
          {state && (
            <>
              <div className="pilotRow">
                <strong>
                  {lab.partner} · {state}
                </strong>
                <span className="pilotBadge">
                  {lab.checks.length} / 6 checks
                </span>
              </div>
              <progress max={6} value={lab.checks.length} />
              <small>
                Attempts {lab.attempts} · Unique replies {lab.received.length}
              </small>
              {state === "Closed" && (
                <p className="notice">
                  {lab.partnerReference
                    ? "Partner evidence recorded · " + lab.partnerReference
                    : "Local rehearsal only"}
                </p>
              )}
              {!ended && (
                <>
                  <p>
                    Queue a simulated outage, retry the same order, then
                    exchange the order and example replies with your partner.
                  </p>
                  <div className="pilotRow">
                    {state === "Ready" && (
                      <Button primary onClick={() => run("outage")}>
                        Simulate outage
                      </Button>
                    )}
                    {["Queued", "Sent"].includes(state) && (
                      <Button primary onClick={() => run("send")}>
                        {state === "Queued"
                          ? "Retry queued order"
                          : "Retry same order"}
                      </Button>
                    )}
                    {!["Queued", "Ready"].includes(state) && (
                      <Button
                        onClick={() =>
                          download(
                            "synthetic-order.json",
                            JSON.stringify(lab.packet, null, 2),
                            "application/json",
                          )
                        }
                      >
                        Download order
                      </Button>
                    )}
                    <Button
                      onClick={() =>
                        download(
                          "sample-replies.json",
                          JSON.stringify(lab.samples, null, 2),
                          "application/json",
                        )
                      }
                    >
                      Sample replies
                    </Button>
                  </div>
                  {lab.missing.length > 0 && (
                    <small>Still to verify · {lab.missing.join(" · ")}</small>
                  )}
                  {!["Ready", "Queued"].includes(state) && (
                    <>
                      <h3>Reconcile a reply</h3>
                      <small>
                        Load one partner JSON file or choose an example below,
                        in order. The second result tests duplicate handling.
                      </small>
                      <div className="pilotControls">
                        {[
                          "Mismatch",
                          "Acknowledgement",
                          "Result",
                          "Duplicate result",
                          "Amendment",
                        ].map((title, i) => (
                          <Button
                            key={title}
                            onClick={() =>
                              edit(JSON.stringify(lab.samples[i], null, 2))
                            }
                          >
                            {i + 1} · {title}
                          </Button>
                        ))}
                      </div>
                      <Field
                        type="file"
                        accept=".json,application/json"
                        label="Synthetic response"
                        optional
                        onChange={upload}
                      />
                      <Field
                        multi
                        label="Reply JSON"
                        rows={7}
                        maxLength={4096}
                        value={message}
                        onChange={(e) => edit(e.target.value)}
                      />
                      <Button disabled={!message} primary onClick={receive}>
                        Check response
                      </Button>
                    </>
                  )}
                  {!lab.missing.length && (
                    <Form
                      label="Complete reconciliation"
                      submit={(d) =>
                        run("close", {
                          reviewed: d.reviewed === "on",
                          evidence: d.evidence,
                        })
                      }
                    >
                      <p>RESULT-01 · SAMPLE-A → RESULT-02 · SAMPLE-B</p>
                      <Check name="reviewed">
                        I reviewed the amendment, duplicate and outage recovery.
                      </Check>
                      <Field
                        label="Partner acceptance reference · optional"
                        name="evidence"
                        optional
                        maxLength={48}
                      />
                      <small>Leave blank for a local exercise.</small>
                    </Form>
                  )}
                </>
              )}
              <h3>Recent events</h3>
              <div aria-live="polite">
                {lab.events.map((e, i) => (
                  <div className="pilotRow" key={i}>
                    <span>{e.result}</span>
                    <small>{clock(e.at)} IST</small>
                  </div>
                ))}
              </div>
              {!ended && (
                <Button
                  onClick={() => {
                    if (
                      confirm(
                        "Abandon this rehearsal? Its history will be retained.",
                      )
                    )
                      run("abandon");
                  }}
                >
                  Abandon run
                </Button>
              )}
            </>
          )}
          {(!state || ended) && (
            <Form
              label="Prepare synthetic order"
              submit={(d) => run("begin", d)}
            >
              <Field
                label="Partner code"
                name="partner"
                placeholder="LAB-01"
                minLength={2}
                maxLength={48}
              />
            </Form>
          )}
        </fieldset>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </section>
  );
}
