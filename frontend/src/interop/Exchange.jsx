import { useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { dateText } from "../shared/api";
import "./exchange.css";

export function PartnerFields({ options, lab = false, today }) {
  return (
    <div className="bridge stack">
      <div className="bridgeGrid">
        <Field
          label="Approved partner"
          name="partner"
          options={[{ value: "", label: "Select a partner" }, ...options]}
        />
        <Field
          label="Agreed patient alias"
          name="subject"
          maxLength={64}
          placeholder="Partner code for this patient"
        />
        <Field
          label="Permission reference"
          name="authority"
          maxLength={64}
          placeholder="Internal reference"
        />
        <Field
          label="Permission valid through"
          name="expires"
          type="date"
          min={today}
        />
        {lab && (
          <Field
            label="Expected result date"
            name="expected"
            type="date"
            min={today}
          />
        )}
      </div>
      <small>
        {options.length
          ? "Verify the same person and alias with the partner. Use a separate alias, never a phone number or chart ID."
          : "Ask your organisation administrator to register an approved partner for this facility."}
      </small>
    </div>
  );
}

export function Packet({ packet, refresh }) {
  const [busy, lock] = useState(false),
    [error, fail] = useState("");
  async function download() {
    if (busy) return;
    lock(true);
    fail("");
    try {
      const current = await refresh();
      if (!current || current.id !== packet.id)
        throw Error("Packet changed or unavailable. Refresh before sharing.");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob([JSON.stringify(current, null, 2)], {
          type: "application/json",
        }),
      );
      a.download = packet.schema + "-" + packet.id + ".json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  return (
    <div className="bridge stack bridgePacket">
      <strong>
        {packet.schema} · {packet.from} → {packet.to}
      </strong>
      <small>Reference {packet.id}</small>
      <details>
        <summary>Inspect outgoing JSON</summary>
        <pre>{JSON.stringify(packet, null, 2)}</pre>
      </details>
      <Button icon="file" onClick={download} disabled={busy}>
        Download packet
      </Button>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <small>
        Transfer only through the approved channel. Downloading does not confirm
        receipt. Revoke access with the recipient separately for copies already
        shared.
      </small>
    </div>
  );
}

export function Reply() {
  const [value, set] = useState(""),
    [error, fail] = useState("");
  async function file(e) {
    const f = e.target.files[0];
    e.target.value = "";
    if (!f) return;
    set("");
    fail("");
    if (f.size > 48000) return fail("Select a JSON file under 48 KB.");
    try {
      const text = await f.text();
      if (text.length > 12000) throw Error();
      JSON.parse(text);
      set(text);
    } catch {
      fail("Use valid JSON up to 12,000 characters.");
    }
  }
  return (
    <div className="bridge stack">
      <Field
        type="file"
        accept=".json,application/json"
        optional
        label="Choose partner JSON"
        onChange={file}
      />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <Field
        multi
        label="Incoming message · upload or paste"
        name="payload"
        value={value}
        rows={6}
        maxLength={12000}
        onChange={(e) => set(e.target.value)}
      />
      <small>
        Verify the sender and the patient alias against the original request
        before continuing.
      </small>
    </div>
  );
}
const names = {
  "partner-prepare": "Prepare lab order",
  "partner-send": "Prepare download",
  "partner-outage": "Log outage",
  "partner-receive": "Receive reply",
  "partner-revoke": "Withdraw permission",
  "partner-renew": "Renew permission",
};
export function LabExchange({ r, submit, busy, today, refresh }) {
  const [action, select] = useState("");
  const link = r.partnerLink;
  const actions = r.actions.filter((a) => a.startsWith("partner-"));
  if (!link && !actions.length) return null;
  return (
    <div className="bridge stack bridgePanel">
      <div>
        <h3>External laboratory</h3>
        {link && (
          <>
            <strong>
              {link.name} · {r.partnerState}
            </strong>
            <small>
              Patient alias {link.subject} · Permission through{" "}
              {dateText(link.expires)}
            </small>
            {r.partnerDue && (
              <small>
                Result due {dateText(r.partnerDue)} · {r.attempts || 0} download
                preparations
              </small>
            )}
            {r.partnerAck && <small>Acknowledgement {r.partnerAck}</small>}
            {r.partnerResult && (
              <small>Verified message {r.partnerResult}</small>
            )}
            {r.outage && <small>Last interruption · {r.outage}</small>}
            {r.status !== "Preliminary" &&
              !link.revoked &&
              !actions.includes("partner-receive") &&
              !actions.includes("partner-send") && (
                <p className="notice">
                  Exchange unavailable. Check the partner status and permission
                  dates.
                </p>
              )}
          </>
        )}
      </div>
      {r.dispatch && <Packet packet={r.dispatch} refresh={refresh} />}
      <div className="bridgeActions">
        {actions.map((a) => (
          <Button
            key={a}
            disabled={busy}
            primary={a === action}
            onClick={() => select(action === a ? "" : a)}
          >
            {a === "partner-send" && r.attempts ? "Retry same order" : names[a]}
          </Button>
        ))}
      </div>
      {action && (
        <Form
          key={action}
          label={names[action]}
          submit={(d) => submit(action, d)}
        >
          {action === "partner-prepare" && (
            <PartnerFields options={r.labPartners} today={today} lab />
          )}
          {action === "partner-receive" && <Reply />}
          {action === "partner-renew" && (
            <>
              <Field
                label="New permission reference"
                name="authority"
                maxLength={64}
              />
              <Field
                name="expires"
                label="Valid through"
                type="date"
                min={today}
              />
            </>
          )}
          {[
            "partner-prepare",
            "partner-receive",
            "partner-send",
            "partner-renew",
          ].includes(action) ? (
            <Field
              label="Confirm last six chart characters"
              name="identity"
              maxLength={6}
              minLength={6}
              autoComplete="off"
            />
          ) : (
            <Field label="Reason" name="reason" maxLength={300} />
          )}
        </Form>
      )}
    </div>
  );
}
