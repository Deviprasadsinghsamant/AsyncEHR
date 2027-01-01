import { useEffect, useRef, useState } from "react";
import { rupees } from "../operations/client";
import { errorBox, Pages } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { dateText } from "../shared/api";
import { count, toOrder } from "./bill";
import { ask, exact, until } from "./client";
import { FindMedicine } from "./Counter";
import { DeliveryForm, withTax } from "./Delivery";
import { OrderSheet, PrintDialog } from "./Sheets";

const WAITING = "Waiting for approval";
const open = ["Approved", "Part received"];
const payBy = ["Cash", "UPI", "Card", "Transfer", "Cheque"];
const plain = (paise) => (paise ? String(paise / 100) : "");

function SupplierForm({ s = {}, post, done }) {
  return (
    <Form
      label="Save supplier"
      submit={async (d) => {
        await post("supplier", {
          ...d,
          id: s.id || "",
          version: s.version,
          days: Number(d.days),
          active: d.inactive !== "on",
        });
        await done();
      }}
    >
      <div className="grid">
        <Field name="name" label="Name" maxLength={120} defaultValue={s.name} />
        <Field
          name="phone"
          type="tel"
          label="Phone · optional"
          maxLength={24}
          optional
          defaultValue={s.phone}
        />
        <Field
          name="licence"
          label="Drug licence number"
          maxLength={120}
          defaultValue={s.licence}
        />
        <Field
          name="gstin"
          label="GSTIN · optional"
          maxLength={15}
          optional
          defaultValue={s.gstin}
        />
        <Field
          name="days"
          type="number"
          min={0}
          max={365}
          label="Days to pay a bill"
          defaultValue={s.days ?? 30}
        />
      </div>
      <Field
        name="address"
        label="Address"
        multi
        rows={2}
        maxLength={300}
        defaultValue={s.address}
      />
      {s.id && (
        <Check
          name="inactive"
          required={false}
          defaultChecked={s.active === false}
        >
          No longer used
        </Check>
      )}
    </Form>
  );
}

function OrderForm({ desk, items, suppliers, post, done }) {
  const next = useRef(0);
  const row = (x, packs = "") => ({
    key: next.current++,
    item: x.id,
    packs: String(packs),
    cost: plain(x.cost),
  });
  const [lines, set] = useState(() =>
    toOrder(items, desk.today)
      .slice(0, 40)
      .map((r) => row(r.item, r.packs)),
  );
  const byId = new Map(items.map((x) => [x.id, x]));
  const edit = (key, d) =>
    set((all) => all.map((r) => (r.key === key ? { ...r, ...d } : r)));
  const sum = lines.reduce((n, r) => {
    const cost = /^\d+(\.\d{1,2})?$/.test(r.cost) ? rupees(r.cost) : 0;
    return n + withTax(Number(r.packs) || 0, cost, byId.get(r.item).tax);
  }, 0);
  const { approve } = desk.settings;
  return (
    <Form
      label="Save order"
      submit={async (d) => {
        if (!lines.length) throw Error("Add at least one medicine.");
        await post("order", {
          supplier: d.supplier,
          note: d.note,
          lines: lines.map((r) => ({
            item: r.item,
            packs: Number(r.packs),
            cost: rupees(r.cost),
          })),
        });
        await done();
      }}
    >
      <Field
        name="supplier"
        label="Supplier"
        options={[
          { value: "", label: "Choose" },
          ...suppliers
            .filter((s) => s.active)
            .map((s) => ({ value: s.id, label: s.name })),
        ]}
      />
      {lines.length > 0 && (
        <small>
          Medicines below their order level are listed first. Change or remove
          any of them.
        </small>
      )}
      {lines.map((r) => {
        const x = byId.get(r.item);
        return (
          <fieldset className="deliveryLine" key={r.key}>
            <legend>{x.name}</legend>
            <small>{x.maker}</small>
            <div className="lineFields">
              <Field
                name={"packs-" + r.key}
                label={
                  x.size > 1 ? `Packs of ${x.size}` : `Quantity (${x.unit})`
                }
                type="number"
                min={1}
                max={10000}
                value={r.packs}
                onChange={(e) => edit(r.key, { packs: e.target.value })}
              />
              <Field
                name={"cost-" + r.key}
                label="Price of one, before GST (₹)"
                inputMode="decimal"
                value={r.cost}
                onChange={(e) => edit(r.key, { cost: e.target.value })}
              />
            </div>
            <div className="lineEnd">
              <span />
              <Button
                aria-label={"Remove " + x.name}
                onClick={() => set((all) => all.filter((y) => y !== r))}
              >
                Remove
              </Button>
            </div>
          </fieldset>
        );
      })}
      <FindMedicine
        {...{ items }}
        today={desk.today}
        add={(x) =>
          set((all) =>
            all.some((r) => r.item === x.id) ? all : [...all, row(x)],
          )
        }
      />
      <p>
        Total with GST, about <b>{exact(sum)}</b>.{" "}
        {sum > approve &&
          "A facility manager or finance supervisor must approve it."}
      </p>
      <Field
        name="note"
        label="Note for the supplier · optional"
        maxLength={300}
        optional
      />
    </Form>
  );
}

function Order({ id, desk, me, suppliers, post, receive, changed, close }) {
  const { facility, rights } = desk;
  const [o, set] = useState(),
    [step, go] = useState(""),
    [error, fail] = useState("");
  const load = () =>
    ask("order", { facility, id })
      .then(set)
      .catch((e) => fail(e.message));
  useEffect(() => {
    load();
  }, [id]);
  async function send(action, d) {
    await post(action, { id, revision: o.revision, ...d });
    go("");
    await Promise.all([load(), changed()]);
  }
  if (!o)
    return (
      <Modal title="Purchase order" close={close}>
        {errorBox(error) || <p role="status">Loading…</p>}
      </Modal>
    );
  const active = o.status === WAITING || open.includes(o.status);
  const mayApprove = rights.includes("approve") && o.status === WAITING;
  return (
    <PrintDialog
      title={o.number + " · " + o.status}
      close={close}
      more={
        <>
          {mayApprove &&
            (o.author === me ? (
              <small>Another person must approve this order.</small>
            ) : (
              !step && (
                <div className="chips">
                  <Button
                    primary
                    onClick={async () => {
                      try {
                        await send("decide", { approve: true });
                      } catch (e) {
                        fail(e.message);
                      }
                    }}
                  >
                    Approve order
                  </Button>
                  <Button onClick={() => go("reject")}>Turn down</Button>
                </div>
              )
            ))}
          {rights.includes("counter") && open.includes(o.status) && !step && (
            <Button onClick={() => receive(o)}>Record its delivery</Button>
          )}
          {active && !mayApprove && !step && (
            <Button onClick={() => go("close")}>
              {o.status === "Part received"
                ? "Close, nothing more is coming"
                : "Cancel order"}
            </Button>
          )}
          {step && (
            <Form
              label={step === "reject" ? "Turn down order" : "Close order"}
              submit={(d) =>
                step === "reject"
                  ? send("decide", { approve: false, note: d.note })
                  : send("close-order", { note: d.note })
              }
            >
              <Field name="note" label="Reason" maxLength={300} />
              <Button onClick={() => go("")}>Back</Button>
            </Form>
          )}
          {errorBox(error)}
          <details>
            <summary>History</summary>
            {o.events.map((e, i) => (
              <p key={i}>
                {[e.action, e.by, dateText(e.at), e.note]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            ))}
          </details>
        </>
      }
    >
      <OrderSheet
        order={o}
        shop={desk.settings}
        supplier={suppliers.find((s) => s.id === o.supplier)}
      />
    </PrintDialog>
  );
}

function PayForm({ s, desk, post, done }) {
  const [method, choose] = useState("Transfer");
  return (
    <Form
      label="Record payment"
      submit={async (d) => {
        await post("pay", {
          supplier: s.id,
          version: s.version,
          amount: rupees(d.amount),
          method,
          date: d.date,
          reference: d.reference,
          confirmed: d.confirmed === "on",
        });
        await done();
      }}
    >
      <p>
        Record a payment after you have made it. This app does not send money.
      </p>
      <div className="grid">
        <Field
          name="amount"
          label={`Amount (₹) · up to ${exact(s.owed)}`}
          inputMode="decimal"
        />
        <Field
          name="date"
          type="date"
          label="Date paid"
          max={desk.today}
          defaultValue={desk.today}
        />
        <Field
          name="method"
          label="Paid by"
          options={payBy}
          value={method}
          onChange={(e) => choose(e.target.value)}
        />
        <Field
          name="reference"
          label={
            method === "Cash" ? "Reference · optional" : "Payment reference"
          }
          maxLength={100}
          optional={method === "Cash"}
        />
      </div>
      <Check name="confirmed">This payment has been made</Check>
    </Form>
  );
}

function SendBack({ s, items, post, done }) {
  const rows = items.flatMap((x) =>
    Object.values(x.batches)
      .filter((b) => b.aside)
      .map((b) => ({ x, b })),
  );
  const [units, set] = useState({});
  if (!rows.length)
    return (
      <Empty>
        Nothing is set aside. Set stock aside in Stock first, then send it back
        from here.
      </Empty>
    );
  return (
    <Form
      label="Save return to supplier"
      submit={async (d) => {
        const chosen = rows
          .map(({ x, b }) => ({
            item: x.id,
            batch: b.id,
            units: Number(units[x.id + b.id]) || 0,
          }))
          .filter((r) => r.units);
        if (!chosen.length) throw Error("Enter how many are going back.");
        await post("send-back", {
          supplier: s.id,
          rows: chosen,
          credit: rupees(d.credit),
          note: d.note,
        });
        await done();
      }}
    >
      {rows.map(({ x, b }) => (
        <div className="rxLine" key={x.id + b.id}>
          <div>
            <b>{x.name}</b>
            <small>
              Batch {b.lot} · expiry {until(b.expiry)} ·{" "}
              {count(b.aside, x.unit)} set aside
            </small>
          </div>
          <Field
            name={"back-" + x.id + b.id}
            label="Quantity going back"
            type="number"
            min={0}
            max={b.aside}
            optional
            value={units[x.id + b.id] ?? ""}
            onChange={(e) =>
              set((u) => ({ ...u, [x.id + b.id]: e.target.value }))
            }
          />
        </div>
      ))}
      <Field
        name="credit"
        label="Credit agreed by the supplier (₹)"
        inputMode="decimal"
      />
      <Field name="note" label="Note · optional" maxLength={300} optional />
    </Form>
  );
}

function Supplier({ id, desk, items, post, changed, openReceipt, close }) {
  const { facility, rights } = desk;
  const [data, set] = useState(),
    [step, go] = useState(""),
    [error, fail] = useState("");
  const load = (page = -1) =>
    ask("supplier", { facility, supplier: id, page })
      .then(set)
      .catch((e) => fail(e.message));
  useEffect(() => {
    load();
  }, [id]);
  const done = async () => {
    go("");
    await Promise.all([load(), changed()]);
  };
  const s = data?.supplier;
  const bills = Object.entries(s?.bills || {}).sort((a, b) =>
    a[1].due.localeCompare(b[1].due),
  );
  const forms = {
    pay: () => <PayForm {...{ s, desk, post, done }} />,
    back: () => <SendBack {...{ s, items, post, done }} />,
    edit: () => <SupplierForm {...{ s, post, done }} />,
  };
  return (
    <Modal title={s?.name || "Supplier"} close={close} className="letterDialog">
      {errorBox(error)}
      {!data && !error && <p role="status">Loading…</p>}
      {s && step && (
        <div className="stack">
          <div>
            <Button icon="back" onClick={() => go("")}>
              Back
            </Button>
          </div>
          {forms[step]()}
        </div>
      )}
      {s && !step && (
        <div className="stack">
          <p>
            {[s.address, s.phone, "Drug licence " + s.licence, s.gstin]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <p>
            <b>{exact(s.owed)}</b> to pay
            {s.credit > 0 && ` · ${exact(s.credit)} credit with them`}
          </p>
          <div className="chips">
            {rights.includes("pay") && s.owed > 0 && (
              <Button primary onClick={() => go("pay")}>
                Record a payment
              </Button>
            )}
            {rights.includes("counter") && (
              <Button onClick={() => go("back")}>Send stock back</Button>
            )}
            <Button icon="edit" onClick={() => go("edit")}>
              Change details
            </Button>
          </div>
          {bills.map(([key, b]) => (
            <p key={key}>
              Bill <b>{b.number}</b> · {exact(b.left)} left ·{" "}
              {b.due < desk.today ? (
                <span className="danger">was due {dateText(b.due)}</span>
              ) : (
                "due " + dateText(b.due)
              )}
            </p>
          ))}
          <h3>Account</h3>
          {!data.items.length && <Empty>No entries yet.</Empty>}
          {data.items.map((x) => (
            <article className="task" key={x.id}>
              <div>
                <b>
                  {x.kind} · {exact(Math.abs(x.amount))}
                </b>
                <small>
                  {[
                    dateText(x.at),
                    x.number,
                    x.method,
                    exact(x.owed) + " to pay after this",
                    x.by,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </div>
              {x.receipt && (
                <Button
                  aria-label={"Open delivery " + x.number}
                  onClick={() => openReceipt(x.receipt)}
                >
                  Open
                </Button>
              )}
            </article>
          ))}
          <Pages list={data} load={load} />
        </div>
      )}
    </Modal>
  );
}

function Receipt({ id, facility, close }) {
  const [r, set] = useState(),
    [error, fail] = useState("");
  useEffect(() => {
    ask("receipt", { facility, id })
      .then(set)
      .catch((e) => fail(e.message));
  }, [id]);
  return (
    <Modal title="Delivery" close={close} className="letterDialog">
      {errorBox(error)}
      {!r && !error && <p role="status">Loading…</p>}
      {r && (
        <div className="stack">
          <p>
            <b>{r.supplierName}</b>
            <small>
              {[
                r.address,
                r.licence && "Drug licence " + r.licence,
                r.number && "Bill " + r.number,
                dateText(r.date),
                r.order && "Order " + r.order,
                "Entered by " + r.by,
              ]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </p>
          <div className="billScroll">
            <table className="plainTable">
              <thead>
                <tr>
                  <th>Medicine</th>
                  <th>Batch</th>
                  <th>Expiry</th>
                  <th>Packs</th>
                  <th>MRP</th>
                  <th>With GST</th>
                </tr>
              </thead>
              <tbody>
                {r.lines.map((x, i) => (
                  <tr key={i}>
                    <td>
                      {x.name}
                      <small>{x.maker}</small>
                    </td>
                    <td>{x.lot}</td>
                    <td>{until(x.expiry)}</td>
                    <td>
                      {x.packs}
                      {x.free > 0 && ` + ${x.free} free`}
                      {x.size > 1 && <small>of {x.size}</small>}
                    </td>
                    <td>{exact(x.mrp)}</td>
                    <td>{exact(x.net + x.tax)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            Bill total <b>{exact(r.total)}</b>
            {r.note && " · " + r.note}
          </p>
        </div>
      )}
    </Modal>
  );
}

const older = {
  orders: { title: "All orders", empty: "No orders yet." },
  receipts: { title: "All deliveries", empty: "No deliveries yet." },
};

function Older({ kind, facility, show, close }) {
  const [list, set] = useState(),
    [error, fail] = useState("");
  const load = (page = -1) =>
    ask(kind, { facility, page })
      .then(set)
      .catch((e) => fail(e.message));
  useEffect(() => {
    load();
  }, [kind]);
  return (
    <Modal title={older[kind].title} close={close} className="letterDialog">
      {errorBox(error)}
      {!list && !error && <p role="status">Loading…</p>}
      {list?.items.length === 0 && <Empty>{older[kind].empty}</Empty>}
      {list?.items.map((x) => (
        <article className="task" key={x.id}>
          <div>
            <b>
              {x.supplierName} · {exact(x.total)}
            </b>
            <small>
              {[x.number, x.status, dateText(x.date || x.at)]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </div>
          <Button
            aria-label={`Open ${x.supplierName} ${x.number}`}
            onClick={() => show(x.id)}
          >
            Open
          </Button>
        </article>
      ))}
      <Pages list={list} load={load} />
    </Modal>
  );
}

export function Buying({ desk, items, me, post, target }) {
  const { facility, rights, enabled } = desk;
  const [data, set] = useState(),
    [dialog, show] = useState(target ? { order: target } : {}),
    [error, fail] = useState("");
  const load = () =>
    ask("buying", { facility })
      .then(set)
      .catch((e) => fail(e.message));
  useEffect(() => {
    load();
  }, []);
  const close = () => show({});
  const done = async () => {
    close();
    await load();
  };
  if (!data)
    return (
      <section className="card">
        {errorBox(error) || <p role="status">Loading…</p>}
      </section>
    );
  const { suppliers, orders } = data;
  const seller = rights.includes("counter");
  const active = suppliers.filter((s) => s.active);
  const total = suppliers.reduce((n, s) => n + s.owed, 0);
  const late = suppliers.reduce(
    (n, s) =>
      n +
      Object.values(s.bills).reduce(
        (m, b) => m + (b.due < desk.today ? b.left : 0),
        0,
      ),
    0,
  );
  return (
    <div className="stack">
      {errorBox(error)}
      <div className="chips">
        {seller && enabled && items.length > 0 && active.length > 0 && (
          <>
            <Button
              primary
              icon="plus"
              onClick={() => show({ form: "receive" })}
            >
              Record a delivery
            </Button>
            <Button icon="plus" onClick={() => show({ form: "order" })}>
              New order
            </Button>
          </>
        )}
        <Button
          icon="plus"
          primary={!suppliers.length}
          onClick={() => show({ form: "supplier" })}
        >
          Add a supplier
        </Button>
      </div>
      <section className="card stack">
        <header>
          <h2>Orders in progress</h2>
          <div className="chips">
            <Button onClick={() => show({ list: "orders" })}>All orders</Button>
            <Button onClick={() => show({ list: "receipts" })}>
              All deliveries
            </Button>
          </div>
        </header>
        {!orders.length && <Empty>No orders in progress.</Empty>}
        {orders.map((o) => (
          <article className="task" key={o.id}>
            <div>
              <b>
                {o.supplierName} · {exact(o.total)}
              </b>
              <small>
                {[o.number, o.status, dateText(o.at), o.by].join(" · ")}
              </small>
            </div>
            <Button
              aria-label={"Open order " + o.number}
              primary={o.status === WAITING && rights.includes("approve")}
              onClick={() => show({ order: o.id })}
            >
              Open
            </Button>
          </article>
        ))}
      </section>
      <section className="card stack">
        <h2>Suppliers</h2>
        {total > 0 && (
          <p>
            <b>{exact(total)}</b> to pay
            {late > 0 && (
              <span className="danger"> · {exact(late)} is overdue</span>
            )}
          </p>
        )}
        {!suppliers.length && (
          <Empty>Add a supplier before the first delivery.</Empty>
        )}
        {suppliers.map((s) => (
          <article className="task" key={s.id}>
            <div>
              <b>{s.name}</b>
              <small>
                {[
                  s.owed ? exact(s.owed) + " to pay" : "Nothing to pay",
                  s.credit > 0 && exact(s.credit) + " credit",
                  !s.active && "No longer used",
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
            </div>
            <Button
              aria-label={"Open " + s.name}
              onClick={() => show({ supplier: s.id })}
            >
              Open
            </Button>
          </article>
        ))}
      </section>
      {dialog.form === "supplier" && (
        <Modal title="Add a supplier" close={close} className="letterDialog">
          <SupplierForm {...{ post, done }} />
        </Modal>
      )}
      {dialog.form === "order" && (
        <Modal title="New order" close={close} className="deliveryDialog">
          <OrderForm {...{ desk, items, suppliers, post, done }} />
        </Modal>
      )}
      {dialog.form === "receive" && (
        <Modal
          title={
            dialog.for ? "Delivery for " + dialog.for.number : "New delivery"
          }
          close={close}
          className="deliveryDialog"
        >
          <DeliveryForm
            order={dialog.for}
            {...{ desk, items, suppliers, post, done }}
          />
        </Modal>
      )}
      {dialog.order && (
        <Order
          id={dialog.order}
          {...{ desk, me, suppliers, post, close }}
          changed={load}
          receive={(o) => show({ form: "receive", for: o })}
        />
      )}
      {dialog.supplier && (
        <Supplier
          id={dialog.supplier}
          {...{ desk, items, post, close }}
          changed={load}
          openReceipt={(receipt) => show({ receipt })}
        />
      )}
      {dialog.receipt && (
        <Receipt id={dialog.receipt} {...{ facility, close }} />
      )}
      {dialog.list && (
        <Older
          kind={dialog.list}
          {...{ facility, close }}
          show={(id) =>
            show(dialog.list === "orders" ? { order: id } : { receipt: id })
          }
        />
      )}
    </div>
  );
}
