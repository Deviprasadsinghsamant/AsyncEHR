import { useState } from "react";
import { Button, Check, Field, Form, Empty } from "../shared/UI";
import { money, paise, clock } from "../shared/api";
import { teeth } from "../clinical/teeth";
const Price = ({ name, label, ...props }) => (
  <Field
    name={name}
    label={label + " (₹)"}
    type="number"
    min="0"
    step="0.01"
    {...props}
  />
);
export function Quote({ catalog, today, write, change }) {
  const [lines, set] = useState([]);
  const items = catalog?.procedures.filter((x) => x.active) || [];
  if (!items.length)
    return (
      <Empty>
        Add a procedure and fee in the clinic catalogue to start an estimate.
      </Empty>
    );
  return (
    <div className="grid">
      <Form
        className="card stack"
        label="Add line"
        submit={(d) => {
          const item = items.find((x) => x.id === d.id);
          const discount = paise(d.discount),
            total = item.price * Number(d.qty) - discount;
          if (total < 0) throw Error("Discount exceeds the fee.");
          set([
            ...lines,
            {
              id: item.id,
              price: item.price,
              qty: +d.qty,
              site: +d.site,
              discount,
              name: item.name,
              total,
            },
          ]);
        }}
      >
        <h2>Treatment estimate</h2>
        <Field
          name="id"
          label="Procedure"
          options={items.map((i) => ({
            value: i.id,
            label: i.name + " · " + money(i.price),
          }))}
        />
        <Field
          name="site"
          label="Treatment site"
          options={[
            { value: 0, label: "Whole mouth" },
            ...teeth.map((t) => ({
              value: t.id,
              label: t.id + " · " + t.label,
            })),
          ]}
        />
        <Field
          name="qty"
          label="Quantity"
          defaultValue="1"
          min="1"
          max="100"
          type="number"
        />
        <Price name="discount" label="Line discount" defaultValue="0" />
      </Form>
      <Form
        className="card stack"
        label="Issue quotation"
        submit={async (d) => {
          await write("quote", { ...d, lines });
          change("Timeline");
        }}
      >
        {lines.map((x, i) => (
          <div className="line" key={i}>
            <span className="grow">
              {x.name} · {x.site || "Mouth"} × {x.qty} · {money(x.total)}
            </span>
            <Button onClick={() => set(lines.filter((_, n) => i !== n))}>
              Remove
            </Button>
          </div>
        ))}
        <h2>Total {money(lines.reduce((n, x) => n + x.total, 0))}</h2>
        <Field name="expires" label="Valid through" type="date" min={today} />
        <Field name="terms" optional multi />
      </Form>
    </div>
  );
}
export function Transactions({ doc, doctor, submit }) {
  const { kind, content, accepted, billed } = doc;
  if (kind === "Quote")
    return ["accept", doctor && "invoice"].filter(Boolean).map((action) => {
      const accept = action === "accept";
      const choices = content.lines
        .map((x, i) => ({ ...x, i }))
        .filter((x) =>
          accept
            ? !accepted.includes(x.i)
            : accepted.includes(x.i) && !billed.includes(x.i),
        );
      return choices.length ? (
        <Form
          key={action}
          className="report stack"
          label={accept ? "Record acceptance" : "Record treatment & invoice"}
          submit={(d, f) =>
            submit(action, {
              selected: f.getAll("selected").map(Number),
              evidence: d.evidence,
            })
          }
        >
          {choices.map((x) => (
            <Check name="selected" key={x.i} value={x.i} required={false}>
              {x.name} · {x.site || "Mouth"} · {money(x.total)}
            </Check>
          ))}
          <Field
            name="evidence"
            label={
              accept ? "Acceptance details" : "Work performed & consent details"
            }
            multi
          />
        </Form>
      ) : null;
    });
  const invoice = kind === "Invoice",
    limit = invoice ? doc.balance : content.amount - doc.refunded;
  if ((invoice || (kind === "Receipt" && doctor)) && limit > 0)
    return (
      <section className="stack report">
        <strong>
          {invoice ? "Balance" : "Refundable"} · {money(limit)}
        </strong>
        {invoice && (
          <Form
            label="Issue receipt"
            submit={(d) =>
              submit("pay", { ...d, amount: paise(d.amount), confirmed: true })
            }
          >
            <Price label="Payment" name="amount" min="0.01" max={limit / 100} />
            <Field
              name="method"
              options={["Cash", "UPI", "Card", "Transfer"]}
            />
            <Field
              name="reference"
              label="Reference (required except cash)"
              optional
            />
            <Check name="confirmed">Payment received and verified</Check>
          </Form>
        )}
        {doctor && (
          <Form
            label={invoice ? "Issue credit" : "Record refund"}
            submit={(d) =>
              submit(invoice ? "credit" : "refund", {
                ...d,
                amount: paise(d.amount),
              })
            }
          >
            <Price
              name="amount"
              label={invoice ? "Credit" : "Refund"}
              min="0.01"
              max={limit / 100}
            />
            <Field name="reason" />
            <Check name="confirm">Authorised and verified</Check>
          </Form>
        )}
      </section>
    );
}
export function Ledger({
  report: r,
  day,
  select,
  doctor,
  today,
  write,
  safe,
  open,
}) {
  return (
    <div className="grid">
      <section className="stack card">
        <Field
          type="date"
          label="Business date"
          value={day}
          max={today}
          onChange={(e) => select(e.target.value)}
        />
        <h2>Net collected · {money(r.captured - r.refunded)}</h2>
        {["billed", "captured", "refunded", "credits", "cash"].map((k) => (
          <header key={k}>
            <strong>{k}</strong>
            {money(r[k])}
          </header>
        ))}
        {r.entries.map((x) => (
          <div className="line" key={x.id}>
            <span className="grow">
              {clock(x.time)} · {x.kind} · {money(x.amount)}
            </span>
            <Button onClick={safe(() => open(x.patient, "Timeline"))}>
              Chart
            </Button>
          </div>
        ))}
      </section>
      {r.close ? (
        <section className="card stack">
          <h2>Day closed</h2>
          {["opening", "counted", "expected", "variance"].map((k) => (
            <p key={k}>
              {k} · {money(r.close[k])}
            </p>
          ))}
          <p>{r.close.reason}</p>
        </section>
      ) : (
        doctor && (
          <Form
            className="card stack"
            label="Close business day"
            submit={(d) =>
              write("close-day", {
                day,
                count: r.entries.length,
                opening: paise(d.opening),
                counted: paise(d.counted),
                reason: d.reason,
              })
            }
          >
            <h2>Cash reconciliation</h2>
            <Price name="opening" label="Opening float" />
            <Price name="counted" label="Cash counted" />
            <Field name="reason" label="Reason for any difference" optional />
            <Check name="confirmed">No further postings for this day</Check>
          </Form>
        )
      )}
    </div>
  );
}
