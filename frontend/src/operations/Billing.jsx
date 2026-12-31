import { SidebarItems } from "../shared/ClinicShell";
import { useState, useEffect, useRef } from "react";
import { Button, Check, Field, Form } from "../shared/UI";
import { clock, dateText, money } from "../shared/api";
import { Document } from "../clinical/Document";
import { Amount, Pages, errorBox } from "./Parts";
import { rupees } from "./client";
import { Reconciliation } from "./Reconciliation";
import { Tariffs } from "./Tariffs";

const totals = {
  invoiced: "Net invoiced",
  allocated: "Allocated",
  deposit: "Credit available",
  due: "Invoice due",
  unbilled: "Unbilled",
  net: "Net received",
};
const actions = {
  receive: "Receive payment",
  invoice: "Create invoice",
  apply: "Apply advance",
  statement: "Issue statement",
  "settle-stay": "Close inpatient account",
  price: "Price or waive",
  credit: "Credit invoice",
  reverse: "Reverse allocation",
  refund: "Refund credit",
};
function Transaction({ action, account: a, submit }) {
  const [mode, set] = useState("Priced");
  const invoices = Object.values(a.invoices)
    .filter((i) =>
      action === "credit"
        ? i.total > i.credits
        : action === "reverse"
          ? i.paid > 0
          : i.balance > 0,
    )
    .map((i) => ({
      value: i.id,
      label:
        i.id.slice(-8) +
        " · " +
        money(i.balance - (i.reserved || 0)) +
        (i.reserved ? " patient · " + money(i.reserved) + " payer" : "") +
        " due · " +
        money(i.paid) +
        " paid",
    }));
  return (
    <Form
      className="spec stack"
      label={actions[action]}
      submit={(d, f) =>
        submit(action, {
          ...d,
          ...(d.amount ? { amount: rupees(d.amount) } : {}),
          ...(d.discount ? { discount: rupees(d.discount) } : { discount: 0 }),
          lines: f.getAll("lineItem"),
          confirmed: !!d.confirmed,
        })
      }
    >
      <h3>{actions[action]}</h3>
      {action === "invoice" &&
        Object.values(a.charges).map((x) => (
          <Check
            key={x.id}
            name="lineItem"
            value={x.id}
            required={false}
            disabled={x.total == null}
          >
            {x.name} · {x.total == null ? "Needs pricing" : money(x.total)} ·{" "}
            {x.status}
          </Check>
        ))}
      {action === "price" && (
        <>
          <Field
            name="line"
            label="Pending service"
            options={Object.values(a.charges).map((x) => ({
              value: x.id,
              label: x.name + " · " + x.status,
            }))}
          />
          <Field
            name="mode"
            label="Billing decision"
            value={mode}
            onChange={(e) => set(e.target.value)}
            options={["Priced", "Included", "Waived", "External"]}
          />
          {mode === "Priced" && (
            <>
              <Amount label="Reviewed fee (₹)" />
              <Amount name="discount" defaultValue="0" label="Discount (₹)" />
            </>
          )}
        </>
      )}
      {["receive", "apply", "credit", "reverse"].includes(action) && (
        <Field
          name="invoice"
          label="Invoice"
          optional={action === "receive"}
          options={
            action === "receive"
              ? [{ value: "", label: "Keep as unapplied deposit" }, ...invoices]
              : invoices
          }
        />
      )}
      {["receive", "apply", "refund", "credit", "reverse"].includes(action) && (
        <Amount min="0.01" />
      )}
      {["receive", "refund"].includes(action) && (
        <>
          <Field
            name="method"
            label="Payment method"
            options={["Cash", "UPI", "Card", "Transfer"]}
          />
          <Field
            name="reference"
            label="Reference · required for electronic payments"
            optional
            maxLength={100}
          />
          <Check name="confirmed">Funds have already changed hands</Check>
        </>
      )}
      {["price", "credit", "reverse", "refund"].includes(action) && (
        <Field name="reason" label="Reason" multi maxLength={300} />
      )}
      {action === "settle-stay" && (
        <Field
          name="stay"
          label="Departed stay"
          options={Object.entries(a.departures || {})
            .filter(([, v]) => v.state === "Open")
            .map(([value, v]) => ({
              value,
              label: dateText(v.at) + " · " + value.slice(-6),
            }))}
        />
      )}
      {action === "statement" && (
        <small>Freeze the current balances for printing or release.</small>
      )}
    </Form>
  );
}
function Shift({ data, supervisor, staff, submit, load, active, select }) {
  const s = data.shift;
  return (
    <section className="card stack">
      <header>
        <h2>
          {s.till} · {s.state}
        </h2>
        <small>
          {s.day} · {s.name}
        </small>
      </header>
      <div className="totals">
        {Object.entries({
          opening: "Opening float",
          cash: "Net cash",
          receipts: "Receipts",
          refunds: "Refunds",
          expected: "Expected",
          counted: "Counted",
          variance: "Difference",
        })
          .filter(([k]) => s[k] != null)
          .map(([k, v]) => (
            <div key={k}>
              <small>{v}</small>
              <b>{money(s[k])}</b>
            </div>
          ))}
      </div>
      {s.reason && <p>Variance explanation · {s.reason}</p>}
      {s.approval && <p>{s.approval}</p>}
      {s.state === "Open" && (
        <>
          {s.operator === staff.id && (
            <Button disabled={active?.id === s.id} onClick={() => select(s)}>
              {active?.id === s.id ? "Using this till" : "Use this till"}
            </Button>
          )}
          <details>
            <summary>Count & close shift</summary>
            <Form
              label="Submit cash count"
              submit={(d) =>
                submit("close", {
                  shift: s.id,
                  version: s.version,
                  counted: rupees(d.counted),
                  reason: d.reason,
                })
              }
            >
              <Amount name="counted" label="Actual cash including float (₹)" />
              <Field
                name="reason"
                label="Reason for difference"
                optional
                maxLength={300}
              />
            </Form>
          </details>
        </>
      )}
      {s.state === "Variance" &&
        supervisor &&
        s.operator !== staff.id &&
        s.countedBy !== staff.id && (
          <Form
            label="Approve variance"
            submit={(d) =>
              submit("approve", { ...d, shift: s.id, version: s.version })
            }
          >
            <Field name="reason" label="Approval note" />
          </Form>
        )}
      <h3>Postings</h3>
      {data.items.map((x) => (
        <article key={x.id} className="line">
          <div className="grow">
            {x.kind} · {x.id.slice(-8)}
            <small>
              {clock(x.time)} · {x.by} · {x.method}
            </small>
          </div>
          <b>{money(x.amount)}</b>
        </article>
      ))}
      <Pages list={data} load={load} />
    </section>
  );
}
export function Billing({ initial, query, post, busy, staff, today }) {
  const supervisor = staff.role === "Finance supervisor";
  const [tab, choose] = useState("Accounts"),
    [data, set] = useState(),
    [error, fail] = useState(""),
    [account, show] = useState(),
    [active, till] = useState(),
    [shift, inspect] = useState(),
    [action, select] = useState(""),
    [doc, display] = useState(),
    [msg, notify] = useState("");
  const seq = useRef(0);
  async function load(name = "Accounts", page = -1, id = "") {
    const n = ++seq.current;
    fail("");
    choose(name);
    select("");
    show(null);
    inspect(null);
    set(null);
    notify("");
    if (name === "Reconciliation") return;
    try {
      const result = await query(
        id
          ? name === "Accounts"
            ? "account"
            : "till"
          : name === "Tariffs"
            ? "settings"
            : name.toLowerCase(),
        { page, id, patient: id },
      );
      if (n !== seq.current) return;
      if (id) {
        if (name === "Accounts") show(result);
        else inspect(result);
      } else set(result);
      window.scrollTo(0, 0);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    if (initial?.kind === "account") load("Accounts", -1, initial.id);
    else if (initial?.kind === "shift") load("Shifts", -1, initial.id);
    else if (initial?.kind === "tariff" && supervisor) load("Tariffs");
    else load();
  }, [initial]);
  async function manage(action, d) {
    const r = await post(action, d);
    if (action === "open") {
      till({ id: r.id, till: d.till });
      await load("Shifts", -1, r.id);
    } else {
      if (active?.id === r.id) till(null);
      await load("Shifts", -1, r.id);
    }
  }
  async function submit(action, d) {
    const r = await post(action, {
      ...d,
      shift: active?.id,
      patient: account.id,
      version: account.version,
    });
    await load("Accounts", -1, account.id);
    notify(actions[action] + " · recorded");
    if (action !== "price") await openDoc(r.id);
  }
  async function openDoc(id) {
    try {
      display(await query("document", { id, patient: account.id }));
    } catch (e) {
      fail(e.message);
    }
  }
  return (
    <>
      <SidebarItems
        title="Finance"
        items={[
          "Accounts",
          "Shifts",
          "Reconciliation",
          ...(supervisor ? ["Tariffs"] : []),
        ].map((x, i) => [
          x,
          ["wallet", "clock", "bars", "rupee"][i],
          () => load(x),
          x === tab,
          busy,
        ])}
      />
      {tab === "Reconciliation" && (
        <Reconciliation
          {...{ query, post, today, supervisor }}
          open={(id) => load("Accounts", -1, id)}
        />
      )}
      {errorBox(error)}
      {msg && <small role="status">{msg}</small>}
      {tab === "Tariffs" && data && (
        <Tariffs
          data={data}
          submit={async (action, d) => {
            await post(action, d);
            await load("Tariffs");
          }}
        />
      )}
      {tab === "Shifts" && data && (
        <>
          <details className="card">
            <summary>Open a cash shift</summary>
            <Form
              label="Open till"
              submit={(d) =>
                manage("open", { till: d.till, opening: rupees(d.opening) })
              }
            >
              <Field name="till" label="Till name or ID" maxLength={40} />
              <Amount
                name="opening"
                label="Opening float (₹)"
                defaultValue="0"
              />
            </Form>
          </details>
          <section className="card stack">
            <h2>Shifts</h2>
            {data.items
              .filter((x) => x.operator === staff.id || supervisor)
              .map((x) => (
                <article className="task" key={x.id}>
                  <div>
                    <b>
                      {x.till} · {x.state}
                    </b>
                    <small>
                      {x.name} · {x.day}
                    </small>
                  </div>
                  <Button onClick={() => load("Shifts", -1, x.id)}>Open</Button>
                </article>
              ))}
            <Pages list={data} load={(page) => load("Shifts", page)} />
          </section>
        </>
      )}
      {shift && (
        <Shift
          data={shift}
          {...{ supervisor, staff, active }}
          load={(page) => load("Shifts", page, shift.shift.id)}
          submit={manage}
          select={(s) => {
            till(s);
            load();
          }}
        />
      )}
      {tab === "Accounts" && (
        <div className="row">
          <small className="grow">
            {active
              ? "Current till · " + active.till
              : "Open or select your shift to make postings."}
          </small>
          <Button onClick={() => load("Shifts")}>Shifts</Button>
        </div>
      )}
      {tab === "Accounts" && data && (
        <section className="card stack">
          <header>
            <h2>Patient accounts</h2>
            <Button icon="refresh" onClick={() => load()}>
              Refresh
            </Button>
          </header>
          <Form
            label="Find patient"
            submit={async (d) => {
              const n = ++seq.current;
              const res = await query("search", d);
              if (seq.current === n) set(res);
            }}
          >
            <Field
              type="tel"
              name="phone"
              label="Patient mobile · including first-time deposits"
            />
          </Form>
          {data.items.length === 0 && (
            <small>No accounts here. Find a registered patient by phone.</small>
          )}
          {data.items.map((x) => (
            <article key={x.id} className="task">
              <div>
                <b>{x.name}</b>
                <small>
                  Chart {x.id.slice(-6).toUpperCase()} ·{" "}
                  {x.dob || x.ending || ""}
                </small>
                {x.due != null && (
                  <small>
                    Due {money(x.due)} · Unbilled {money(x.unbilled)} · Credit{" "}
                    {money(x.deposit)}
                  </small>
                )}
                {!!x.needsPricing && (
                  <strong className="danger">
                    Needs pricing · {x.needsPricing}
                  </strong>
                )}
              </div>
              <Button onClick={() => load("Accounts", -1, x.id)}>Open</Button>
            </article>
          ))}
          <Pages list={data} load={(page) => load("Accounts", page)} />
        </section>
      )}
      {account && (
        <section className="stack card">
          <header>
            <div>
              <h2>{account.name}</h2>
              <small>
                Chart {account.id.slice(-6).toUpperCase()} · Phone ending{" "}
                {account.ending}
              </small>
            </div>
            <Button onClick={() => load()}>Accounts</Button>
          </header>
          <div className="totals">
            {Object.entries(totals).map(([k, v]) => (
              <div key={k}>
                <small>{v}</small>
                <b>{money(account.totals[k])}</b>
              </div>
            ))}
          </div>
          {Object.values(account.invoices)
            .filter((i) => i.reserved)
            .map((i) => (
              <p key={i.id}>
                Invoice {i.id.slice(-8)} · Patient{" "}
                {money(i.balance - i.reserved)} · Payer reserved{" "}
                {money(i.reserved)}
              </p>
            ))}
          {Object.values(account.charges).map((x) => (
            <article className="line" key={x.id}>
              <div className="grow">
                <b>{x.name}</b>
                <small>
                  {x.status} · {dateText(x.performed)} · {x.department}
                </small>
              </div>
              <strong>
                {x.total == null ? "Needs pricing" : money(x.total)}
              </strong>
            </article>
          ))}
          {active && (
            <div className="chips">
              {Object.entries(actions)
                .filter(
                  ([k]) =>
                    (k === "settle-stay"
                      ? supervisor &&
                        Object.values(account.departures || {}).some(
                          (v) => v.state === "Open",
                        )
                      : supervisor) ||
                    ["invoice", "receive", "apply", "statement"].includes(k),
                )
                .map(([k, v]) => (
                  <Button
                    key={k}
                    primary={action === k}
                    disabled={busy}
                    onClick={() => select(k)}
                  >
                    {v}
                  </Button>
                ))}
            </div>
          )}
          {action && (
            <Transaction
              {...{ action, account, submit }}
              key={action + account.version}
            />
          )}
          <h3>Invoices & documents</h3>
          {account.documents.map((x) => (
            <article className="task" key={x.id}>
              <div>
                <b>
                  {x.kind} · {x.id.slice(-8)}
                </b>
                <small>
                  {dateText(x.at)} · {x.released ? "Shared" : "Internal"}{" "}
                  {x.balance != null ? " · Due " + money(x.balance) : ""}
                </small>
              </div>
              <Button onClick={() => openDoc(x.id)}>View</Button>
            </article>
          ))}
        </section>
      )}
      {doc && (
        <Document doc={doc} close={() => display(null)}>
          {doc.kind !== "Pricing" && (
            <Form
              label={
                doc.released ? "Withdraw from portal" : "Share with patient"
              }
              submit={async () => {
                await post("share", {
                  id: doc.id,
                  patient: account.id,
                  release: !doc.released,
                });
                display(null);
                await load("Accounts", -1, account.id);
              }}
            />
          )}
        </Document>
      )}
    </>
  );
}
