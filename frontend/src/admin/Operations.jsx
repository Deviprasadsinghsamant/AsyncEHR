import { useState, useRef } from "react";
import { api, uuid, money } from "../shared/api";
import { Button, Form, Field } from "../shared/UI";
import { ClinicRequests } from "./Support";
import { InvoiceDialog } from "./Invoice";
import "./operations.css";

function Evidence({ label = "Evidence reference" }) {
  return (
    <Field
      name="reference"
      label={label}
      pattern={"[A-Za-z0-9][A-Za-z0-9._\\/\\-]{2,47}"}
      maxLength={48}
      placeholder="e.g. OPS-145"
      autoComplete="off"
    />
  );
}
function rupees(text) {
  if (!/^\d{1,7}(\.\d{1,2})?$/.test(text))
    throw Error("Enter an amount with up to two decimals.");
  return Math.round(Number(text) * 100);
}
function Review({ state, save }) {
  return (
    <section className="card stack">
      <h2>Launch & access review</h2>
      <small>
        Record completed checks with their evidence. A check does not grant
        access, change clinic permissions or run a backup.
      </small>
      {state.steps.map((step) => {
        const check = state.checks[step];
        return (
          <details className="opsCheck" key={step + check?.at}>
            <summary>
              {check?.complete ? "✓ " : ""}
              {step}
            </summary>
            <Form
              label={check?.complete ? "Reopen check" : "Mark verified"}
              submit={(d) =>
                save("check", { ...d, step, complete: !check?.complete })
              }
            >
              {check && (
                <small>
                  Last change · {check.at.slice(0, 10)} · {check.reference}
                </small>
              )}
              <Evidence />
            </Form>
          </details>
        );
      })}
    </section>
  );
}
function Tickets({ state, save }) {
  const ranks = [...state.severities].reverse();
  const open = Object.values(state.open).sort(
    (a, b) => ranks.indexOf(a.severity) - ranks.indexOf(b.severity),
  );
  return (
    <section className="card stack">
      <h2>Internal incident register</h2>
      <small>
        Clinics cannot see these entries. For urgent incidents, contact the
        responsible lead directly. This register does not send alerts.
      </small>
      {open.map((item) => (
        <details className="opsCheck" key={item.id + item.owner}>
          <summary>
            {item.severity} · {item.category} · {item.reference}
          </summary>
          <Form
            label="Record action"
            submit={({ action, reference }) =>
              save(action, { id: item.id, reference })
            }
          >
            <small>
              Assigned to {item.owner} · opened {item.at.slice(0, 10)}
            </small>
            <Field
              name="action"
              label="Action"
              options={[
                { value: "", label: "Choose action" },
                { value: "take", label: "Take ownership" },
                { value: "resolve", label: "Resolve my ticket" },
              ]}
            />
            <Evidence label="Handover or resolution reference" />
          </Form>
        </details>
      ))}
      <Form label="Open ticket" submit={(d) => save("open", d)}>
        <div className="opsColumns">
          <Field name="category" label="Category" options={state.categories} />
          <Field name="severity" label="Priority" options={state.severities} />
        </div>
        <Evidence label="Support ticket reference" />
      </Form>
      {!!state.closed.length && (
        <details>
          <summary>Recently resolved · {state.closed.length}</summary>
          {state.closed.map((t) => (
            <p key={t.id}>
              {t.closedAt.slice(0, 10)} · {t.reference} · {t.resolution} ·{" "}
              {t.owner}
            </p>
          ))}
        </details>
      )}
    </section>
  );
}
function PartyFields({ value = {}, states = {} }) {
  return (
    <>
      <Field
        name="name"
        label="Legal or trading name"
        maxLength={120}
        defaultValue={value.name}
      />
      <Field
        multi
        name="address"
        label="Address with PIN code"
        maxLength={300}
        rows={3}
        defaultValue={value.address}
      />
      <div className="opsColumns">
        <Field
          name="state"
          label="State"
          options={[
            { value: "", label: "Choose state" },
            ...Object.entries(states)
              .map(([value, label]) => ({ value, label }))
              .sort((a, b) => a.label.localeCompare(b.label)),
          ]}
          defaultValue={value.state}
        />
        <Field
          optional
          name="gstin"
          label="GSTIN (leave empty if not registered)"
          maxLength={15}
          autoComplete="off"
          defaultValue={value.gstin}
        />
      </div>
    </>
  );
}
function BusinessDetails({ profile, states, save }) {
  const [registered, setRegistered] = useState(Boolean(profile?.gstin));
  return (
    <details className="opsCheck">
      <summary>{profile ? "✓ " : ""}Your business details</summary>
      <Form
        label="Save business details"
        onInput={(e) =>
          e.target.name === "gstin" &&
          setRegistered(Boolean(e.target.value.trim()))
        }
        submit={(d) =>
          save("profile", {
            ...d,
            rate: Number(d.rate || 0),
            profileRevision: profile?.revision || 0,
          })
        }
      >
        <small>
          Printed on invoices for every clinic. Ask your accountant to confirm
          the tax details before you send the first invoice.
        </small>
        <PartyFields value={profile || {}} states={states} />
        <Field
          name="service"
          label="Service description"
          maxLength={120}
          defaultValue={profile?.service || "AsyncEHR clinic software"}
        />
        {registered && (
          <div className="opsColumns">
            <Field
              name="sac"
              label="Service code (SAC)"
              inputMode="numeric"
              maxLength={8}
              defaultValue={profile?.sac}
            />
            <Field
              name="rate"
              label="GST rate (%)"
              type="number"
              min={0}
              max={40}
              defaultValue={profile?.rate}
            />
          </div>
        )}
        <Field
          optional
          name="upi"
          label="UPI ID for payments (adds a payment QR code)"
          maxLength={100}
          autoComplete="off"
          defaultValue={profile?.upi}
        />
      </Form>
    </details>
  );
}
function Billing({ state, clinic, month, today, save }) {
  const [printing, print] = useState(false);
  const bill = state.invoice;
  const { profile, customer } = state;
  return (
    <section className="card stack">
      <h2>Subscription ledger</h2>
      <small>
        Record invoices and payments in INR. Payments go straight to you, so
        confirm each one from your bank or UPI app. This does not change clinic
        access.
      </small>
      <BusinessDetails {...{ profile, save }} states={state.states} />
      <details className="opsCheck">
        <summary>{customer ? "✓ " : ""}Billing details for this clinic</summary>
        <Form label="Save billing details" submit={(d) => save("customer", d)}>
          <PartyFields value={customer} states={state.states} />
        </Form>
      </details>
      {bill && (
        <div className="opsCheck">
          <strong>
            {bill.number} · {bill.status}
          </strong>
          <p>
            {clinic.name} · {month} · {money(bill.amount)}
          </p>
          <small>
            Due {bill.due} · {bill.reference}{" "}
            {bill.payment &&
              " · Paid " + bill.paidAt.slice(0, 10) + " · " + bill.payment}
          </small>
          {bill.seller && bill.buyer ? (
            <Button onClick={() => print(true)}>View invoice</Button>
          ) : (
            <small>
              This record has no business or billing details, so it cannot be
              printed. Void it and record it again after adding them.
            </small>
          )}
          {printing && (
            <InvoiceDialog
              bill={bill}
              month={month}
              close={() => print(false)}
            />
          )}
        </div>
      )}
      {!bill || bill.status === "Void" ? (
        <Form
          label="Record subscription invoice"
          submit={(d) => save("issue", { ...d, amount: rupees(d.amount) })}
        >
          <div className="opsColumns">
            <Field
              label={
                profile?.gstin ? "Price before GST (₹)" : "Invoice total (₹)"
              }
              name="amount"
              inputMode="decimal"
            />
            <Field type="date" label="Payment due" name="due" min={today} />
          </div>
          {profile?.gstin && (
            <small>GST at {profile.rate}% is added to this price.</small>
          )}
          {!(profile && customer) && (
            <small>
              Add your business details and this clinic’s billing details first
              if you need a printable invoice.
            </small>
          )}
          <Evidence label="Invoice reference" />
        </Form>
      ) : (
        <>
          {bill.status === "Outstanding" && (
            <Form
              label="Confirm received payment"
              submit={(d) =>
                save("payment", { id: bill.id, ...d, amount: rupees(d.amount) })
              }
            >
              <Field
                name="amount"
                label="Full amount received (₹)"
                inputMode="decimal"
              />
              <Evidence label="Transaction reference" />
            </Form>
          )}
          <details>
            <summary>Correct a posting</summary>
            <Form
              label={
                bill.status === "Paid"
                  ? "Reverse payment record"
                  : "Void invoice"
              }
              submit={(d) => {
                if (
                  confirm("Correct this record? This does not transfer money.")
                )
                  return save(bill.status === "Paid" ? "reverse" : "void", {
                    ...d,
                    id: bill.id,
                  });
              }}
            >
              <Evidence label="Correction reference" />
            </Form>
          </details>
        </>
      )}
    </section>
  );
}
export function Operations({ clinic, today, back, changed }) {
  const [month, change] = useState(today.slice(0, 7)),
    [state, set] = useState(),
    [busy, lock] = useState(false),
    [error, fail] = useState(""),
    [panel, select] = useState("Onboarding");
  const pending = useRef();
  const base = { clinic: clinic.id, month };
  async function load() {
    lock(true);
    fail("");
    try {
      set(await api("admin", { ...base, action: "ops-read" }));
    } catch (e) {
      set(null);
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  async function save(action, data) {
    const request = {
      ...base,
      action: "ops-" + action,
      data,
      revision: state.revision,
    };
    const sig = JSON.stringify(request);
    if (pending.current?.sig !== sig) pending.current = { sig, id: uuid() };
    lock(true);
    try {
      await api("admin", { ...request, request_id: pending.current.id });
      pending.current = null;
      await load();
    } finally {
      lock(false);
    }
  }
  return (
    <section className="orgOps stack">
      <div className="opsRow">
        <div>
          <small>{clinic.name}</small>
          <h1>Operations</h1>
        </div>
        <Button onClick={back}>Back to clinics</Button>
      </div>
      <div className="card stack">
        <div className="opsRow">
          <Field
            type="month"
            label="Subscription month"
            value={month}
            disabled={busy}
            onChange={(e) => {
              set(null);
              change(e.target.value);
            }}
          />
          <Button primary disabled={!month || busy} onClick={load}>
            {busy ? "Working…" : state ? "Refresh" : "Fetch operations"}
          </Button>
        </div>
        <small>
          Checks and tickets cover this clinic across all months. Enter internal
          reference codes only. Keep patient details, credentials and payment
          account information out of this register.
        </small>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {state && (
          <>
            <div className="opsMetrics">
              <div>
                <strong>
                  {state.steps.filter((s) => state.checks[s]?.complete).length}/
                  {state.steps.length}
                </strong>{" "}
                Checks verified
              </div>
              <div>
                <strong>{Object.keys(state.open).length}</strong> Open tickets
              </div>
              <div>
                <strong>{state.invoice?.status || "No invoice"}</strong> {month}
              </div>
            </div>
            <small role="status">
              Last updated ·{" "}
              {new Date(state.asOf).toLocaleString("en-IN", {
                timeZone: "Asia/Kolkata",
              })}{" "}
              IST
            </small>
          </>
        )}
      </div>
      {state && (
        <div inert={busy} className="stack">
          <div className="opsTabs">
            {["Onboarding", "Support", "Subscriptions"].map((tab) => (
              <Button
                key={tab}
                aria-pressed={panel === tab}
                primary={panel === tab}
                onClick={() => select(tab)}
              >
                {tab}
              </Button>
            ))}
          </div>
          <div key={state.revision}>
            {panel === "Onboarding" ? (
              <Review {...{ state, save }} />
            ) : panel === "Support" ? (
              <>
                <ClinicRequests {...{ clinic, changed }} />
                <Tickets {...{ state, save }} />
              </>
            ) : (
              <Billing {...{ state, save, clinic, today, month }} />
            )}
          </div>
        </div>
      )}
    </section>
  );
}
