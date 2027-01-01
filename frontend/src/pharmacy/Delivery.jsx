import { useRef, useState } from "react";
import { rupees } from "../operations/client";
import { Button, Check, Field, Form } from "../shared/UI";
import { dateText } from "../shared/api";
import { FindMedicine } from "./Counter";
import { latestBatch } from "./bill";
import { exact } from "./client";

const money = (v) => {
  try {
    return rupees(v);
  } catch {
    return 0;
  }
};
const plain = (paise) => (paise ? String(paise / 100) : "");

/** Price without GST, and the GST on it, as the server works them out. */
export const withTax = (packs, cost, rate) => {
  const net = packs * cost;
  return net + Math.floor((net * rate + 50) / 100);
};

function Line({ r, x, change, remove, opening }) {
  const field = (name, label, more) => (
    <Field
      name={name + "-" + r.key}
      label={label}
      value={r[name]}
      onChange={(e) => change({ [name]: e.target.value })}
      {...more}
    />
  );
  const number = { type: "number", inputMode: "numeric" };
  const pack = Number(r.size) > 1 ? `pack of ${r.size}` : x.unit;
  return (
    <fieldset className="deliveryLine">
      <legend>{x.name}</legend>
      <small>{x.maker}</small>
      <div className="lineFields">
        {field("lot", "Batch number", { maxLength: 60 })}
        {field("expiry", "Expiry month", {
          type: "month",
          placeholder: "2028-03",
        })}
        {field("packs", opening ? "Packs on the shelf" : "Packs billed", {
          ...number,
          min: 1,
          max: 10000,
        })}
        {!opening &&
          field("free", "Free packs", {
            ...number,
            min: 0,
            max: 10000,
            optional: true,
          })}
        {field("size", `Units in a pack (${x.unit})`, {
          ...number,
          min: 1,
          max: 1000,
        })}
        {field("cost", `Price of one ${pack}, before GST (₹)`, {
          inputMode: "decimal",
        })}
        {field("rate", "GST %", { ...number, min: 0, max: 40 })}
        {field("mrp", `MRP of one ${pack} (₹)`, { inputMode: "decimal" })}
      </div>
      <div className="lineEnd">
        <span>
          {exact(withTax(Number(r.packs) || 0, money(r.cost), Number(r.rate)))}
        </span>
        <Button aria-label={"Remove " + x.name} onClick={remove}>
          Remove
        </Button>
      </div>
    </fieldset>
  );
}

export function DeliveryForm({
  desk,
  items,
  post,
  done,
  opening = false,
  suppliers = [],
  order,
}) {
  const next = useRef(0);
  const row = (x, more = {}) => ({
    key: next.current++,
    item: x.id,
    lot: "",
    expiry: "",
    packs: "",
    free: "",
    size: String(x.size),
    cost: plain(x.cost),
    rate: String(x.tax),
    mrp: plain(latestBatch(x)?.mrp),
    ...more,
  });
  const byId = new Map(items.map((x) => [x.id, x]));
  const [lines, set] = useState(() =>
      (order?.lines || [])
        .filter((w) => w.packs > w.got)
        .map((w) =>
          row(byId.get(w.item), {
            packs: String(w.packs - w.got),
            cost: plain(w.cost),
            rate: String(w.rate),
          }),
        ),
    ),
    [total, type] = useState("");
  const expected = lines.reduce(
    (n, r) =>
      n + withTax(Number(r.packs) || 0, money(r.cost), Number(r.rate) || 0),
    0,
  );
  const gap = total ? Math.abs(money(total) - expected) : 0;
  const soon = new Date(Date.parse(desk.today) + 90 * 86400000)
    .toISOString()
    .slice(0, 7);
  const short = lines.some((r) => r.expiry && r.expiry <= soon);
  return (
    <Form
      label={opening ? "Save opening stock" : "Save delivery"}
      submit={async (d) => {
        if (!lines.length) throw Error("Add at least one medicine.");
        await post("receive", {
          opening,
          order: order?.id || "",
          supplier: d.supplier || "",
          number: d.number || "",
          date: d.date || "",
          total: opening ? 0 : rupees(total),
          note: d.note || "",
          short: d.short === "on",
          lines: lines.map((r) => ({
            item: r.item,
            lot: r.lot,
            expiry: r.expiry,
            packs: Number(r.packs),
            free: Number(r.free) || 0,
            size: Number(r.size),
            cost: rupees(r.cost),
            rate: Number(r.rate),
            mrp: rupees(r.mrp),
          })),
        });
        await done();
      }}
    >
      {!opening && (
        <div className="grid">
          <Field
            name="supplier"
            label="Supplier"
            defaultValue={order?.supplier || ""}
            options={[
              ...(order ? [] : [{ value: "", label: "Choose" }]),
              ...suppliers
                .filter((s) =>
                  order ? s.id === order.supplier : s.active !== false,
                )
                .map((s) => ({ value: s.id, label: s.name })),
            ]}
          />
          <Field name="number" label="Supplier’s bill number" maxLength={40} />
          <Field
            name="date"
            type="date"
            label="Bill date"
            max={desk.today}
            defaultValue={desk.today}
          />
          <Field
            name="total"
            label="Total on the bill (₹)"
            inputMode="decimal"
            value={total}
            onChange={(e) => type(e.target.value)}
          />
        </div>
      )}
      {lines.map((r) => (
        <Line
          key={r.key}
          x={byId.get(r.item)}
          {...{ r, opening }}
          change={(d) =>
            set((all) => all.map((x) => (x.key === r.key ? { ...x, ...d } : x)))
          }
          remove={() => set((all) => all.filter((x) => x.key !== r.key))}
        />
      ))}
      <FindMedicine
        {...{ items }}
        today={desk.today}
        label="Add a medicine, or scan its pack"
        add={(x, scan) =>
          set((all) => [
            ...all,
            row(x, { lot: scan.lot || "", expiry: scan.expiry || "" }),
          ])
        }
      />
      {lines.length > 0 && (
        <p>
          These lines come to <b>{exact(expected)}</b>
          {!opening && total && gap > 100 && (
            <span className="danger">
              {" "}
              and the bill says {exact(money(total))}. Check the lines, or write
              why below.
            </span>
          )}
        </p>
      )}
      {!opening && (
        <Field
          name="note"
          label="Note · optional"
          maxLength={300}
          optional={gap <= 100}
        />
      )}
      {short && (
        <Check name="short">
          Some of this expires by{" "}
          {dateText(
            new Date(Date.parse(desk.today) + 90 * 86400000).toISOString(),
          )}
          . I still accept it.
        </Check>
      )}
    </Form>
  );
}
