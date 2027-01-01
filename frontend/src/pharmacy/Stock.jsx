import { useMemo, useState } from "react";
import { rupees } from "../operations/client";
import { errorBox } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal, Tabs } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import {
  count,
  expiring,
  findItems,
  OPEN,
  parseMedicines,
  parseScan,
  sellable,
  toOrder,
  unitsLeft,
} from "./bill";
import { ask, exact, until } from "./client";
import { DeliveryForm } from "./Delivery";

const reasons = [
  "Expired",
  "Damaged",
  "Recalled",
  "Returned by a patient",
  "Other",
];
const schedules = [OPEN, "Schedule H", "Schedule H1"];

function ItemForm({ x = {}, known, label, submit }) {
  const [linked, link] = useState(x.medicine || ""),
    [scan, type] = useState(x.barcode || "");
  const choose = (e) => {
    link(e.target.value);
    const m = known?.find((r) => r.id === e.target.value);
    const form = e.target.form;
    if (!m || x.name) return;
    for (const [name, value] of [
      [
        "name",
        [m.name, m.name.includes(m.strength) ? "" : m.strength]
          .filter(Boolean)
          .join(" "),
      ],
      ["ingredient", m.ingredient],
    ])
      if (!form.elements[name].value) form.elements[name].value = value || "";
  };
  return (
    <Form
      label={label}
      submit={(d) =>
        submit({
          ...d,
          medicine: linked,
          barcode: parseScan(scan).code || scan,
          size: Number(d.size),
          rate: Number(d.rate),
          reorder: Number(d.reorder),
          target: Number(d.target),
          loose: d.loose === "on",
        })
      }
    >
      {known && (
        <Field
          name="medicine"
          label="Same as this medicine on the clinic’s list"
          optional
          value={linked}
          onChange={choose}
          options={[
            { value: "", label: "Not linked" },
            ...known.map((m) => ({
              value: m.id,
              label: [
                m.name,
                m.name.includes(m.strength) ? "" : m.strength,
                m.form,
              ]
                .filter(Boolean)
                .join(" · "),
            })),
          ]}
        />
      )}
      <small>
        Linking lets the counter match this to what doctors prescribe here.
      </small>
      <div className="grid">
        <Field
          name="name"
          label="Name, strength and form"
          maxLength={120}
          defaultValue={x.name}
        />
        <Field
          name="maker"
          label="Maker"
          maxLength={120}
          defaultValue={x.maker}
        />
        <Field
          name="ingredient"
          label="Ingredient · optional"
          maxLength={200}
          optional
          defaultValue={x.ingredient}
        />
        <Field
          name="schedule"
          label="Prescription rule, from the pack"
          options={[{ value: "", label: "Choose" }, ...schedules]}
          defaultValue={x.schedule || ""}
        />
        <Field
          name="unit"
          label="One unit is a"
          placeholder="tablet, bottle, tube"
          maxLength={20}
          defaultValue={x.unit}
        />
        <Field
          name="size"
          type="number"
          min={1}
          max={1000}
          label="Units in a pack"
          defaultValue={x.size}
        />
        <Field
          name="rate"
          type="number"
          min={0}
          max={40}
          label="GST %"
          defaultValue={x.tax}
        />
        <Field
          name="hsn"
          label="HSN code · optional"
          inputMode="numeric"
          maxLength={8}
          optional
          defaultValue={x.hsn}
        />
        <Field
          name="reorder"
          type="number"
          min={0}
          label="Order again at (units)"
          defaultValue={x.reorder}
        />
        <Field
          name="target"
          type="number"
          min={0}
          label="Stock up to (units)"
          defaultValue={x.target}
        />
        <Field
          name="barcode"
          label="Barcode · optional"
          optional
          autoComplete="off"
          value={scan}
          onChange={(e) => type(e.target.value)}
        />
        <Field
          name="rack"
          label="Rack · optional"
          maxLength={30}
          optional
          defaultValue={x.rack}
        />
      </div>
      <Check name="loose" required={false} defaultChecked={x.loose ?? true}>
        Packs can be opened to sell fewer units
      </Check>
      <small>
        Schedule X medicines need a bound register and a locked cupboard. They
        are not sold from this screen.
      </small>
    </Form>
  );
}

const batchSteps = {
  aside: "Set aside",
  count: "Correct the count",
  reprice: "Change MRP",
  restore: "Put back on sale",
  destroy: "Record destruction",
};

function BatchStep({ x, b, step, post, back }) {
  const [reason, choose] = useState(b.expired ? "Expired" : reasons[1]);
  const where = { item: x.id, batch: b.id };
  const send = {
    aside: (d) =>
      post("aside", {
        reason,
        note: d.note,
        rows: [{ ...where, units: Number(d.units) }],
      }),
    count: (d) =>
      post("count", {
        ...where,
        expected: b.units,
        counted: Number(d.units),
        reason: d.reason,
      }),
    reprice: (d) =>
      post("reprice", { ...where, mrp: rupees(d.mrp), reason: d.reason }),
    restore: (d) =>
      post("restore", { ...where, units: Number(d.units), reason: d.reason }),
    destroy: (d) =>
      post("destroy", { ...where, units: Number(d.units), reason: d.reason }),
  };
  const most = ["restore", "destroy"].includes(step) ? b.aside : b.units;
  return (
    <Form
      label={batchSteps[step]}
      submit={async (d) => {
        await send[step](d);
        back();
      }}
    >
      <b>
        {batchSteps[step]} · batch {b.lot}
      </b>
      {step === "reprice" ? (
        <Field
          name="mrp"
          label={`New MRP for ${b.size > 1 ? "a pack of " + b.size : "one " + x.unit} (₹)`}
          inputMode="decimal"
        />
      ) : (
        <Field
          name="units"
          type="number"
          min={step === "count" ? 0 : 1}
          max={step === "count" ? undefined : most}
          label={
            step === "count"
              ? `Counted on the shelf · the app shows ${b.units}`
              : `How many, of ${count(most, x.unit)}`
          }
          defaultValue={
            step === "count" || (step === "aside" && !b.expired) ? "" : most
          }
        />
      )}
      {step === "aside" && (
        <>
          <Field
            name="why"
            label="Reason"
            options={reasons}
            value={reason}
            onChange={(e) => choose(e.target.value)}
          />
          <Field
            name="note"
            label={reason === "Other" ? "Details" : "Details · optional"}
            maxLength={300}
            optional={reason !== "Other"}
          />
          <small>
            Keep it away from sale stock, in a box marked “Not for sale”.
          </small>
        </>
      )}
      {step !== "aside" && (
        <Field
          name="reason"
          label={step === "destroy" ? "How, and who witnessed it" : "Reason"}
          maxLength={300}
        />
      )}
      <Button onClick={back}>Back</Button>
    </Form>
  );
}

const moveText = (m, unit) =>
  m.kind === "MRP changed"
    ? `${exact(m.before)} to ${exact(m.mrp)}`
    : [
        m.units && `${m.units > 0 ? "+" : ""}${m.units} for sale`,
        m.aside && `${m.aside > 0 ? "+" : ""}${m.aside} set aside`,
      ]
        .filter(Boolean)
        .join(", ") + ` · ${count(m.left, unit)} left`;

export function History({ facility, item, lot, close }) {
  const [data, set] = useState(),
    [error, fail] = useState("");
  const load = (d) =>
    ask("trace", { facility, item: d.item, lot: d.lot })
      .then(set)
      .catch((e) => fail(e.message));
  useState(() => {
    load({ item, lot });
  });
  const people = data?.moves?.filter((m) => m.kind === "Sold") || [];
  return (
    <Modal title={"Batch " + lot} close={close} className="letterDialog">
      {errorBox(error)}
      {!data && !error && <p role="status">Loading…</p>}
      {data && !data.found && (
        <Empty>
          This pharmacy never had batch {data.lot} of {data.name}.
        </Empty>
      )}
      {data?.found && (
        <div className="stack">
          <p>
            <b>{data.name}</b> · {data.maker} · expiry {until(data.expiry)}
            <br />
            {count(data.units, data.unit)} for sale, {data.aside} set aside
          </p>
          <h3>
            Given to{" "}
            {count(people.length, "person").replace("persons", "people")}
          </h3>
          {people.map((m, i) => (
            <p key={i}>
              <b>{m.who}</b>
              {m.phone && " · " + m.phone}
              <small>
                {count(-m.units, data.unit)} · {dateText(m.at)} · {m.ref}
              </small>
            </p>
          ))}
          <details>
            <summary>Every change</summary>
            {data.moves.map((m, i) => (
              <p key={i}>
                {m.kind} · {moveText(m, data.unit)}
                <small>
                  {[
                    dateText(m.at) + ", " + clock(m.at),
                    m.by,
                    m.supplier,
                    m.ref,
                    m.reason,
                    m.note,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </p>
            ))}
          </details>
        </div>
      )}
    </Modal>
  );
}

function Detail({ x, desk, known, post, close }) {
  const [step, choose] = useState(),
    [lot, trace] = useState(""),
    [editing, edit] = useState(false);
  const seller = desk.rights.includes("counter");
  const rows = Object.values(x.batches).sort((a, b) =>
    a.expiry.localeCompare(b.expiry),
  );
  if (lot)
    return (
      <History
        facility={desk.facility}
        item={x.id}
        lot={lot}
        close={() => trace("")}
      />
    );
  return (
    <Modal title={x.name} close={close} className="letterDialog">
      {editing ? (
        <ItemForm
          x={x}
          known={known}
          label="Save changes"
          submit={async (d) => {
            await post("amend", { ...d, id: x.id, version: x.version });
            edit(false);
          }}
        />
      ) : step ? (
        <BatchStep
          {...{ x, post }}
          {...step}
          key={step.step + step.b.id}
          back={() => choose()}
        />
      ) : (
        <div className="stack">
          <p>
            {[
              x.maker,
              x.ingredient,
              x.schedule,
              x.rack && "Rack " + x.rack,
              x.size > 1 && `${x.size} in a pack`,
              "GST " + x.tax + "%",
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <p>
            <b>{count(unitsLeft(x, desk.today), x.unit)}</b> for sale
            {x.ordered > 0 && ` · ${x.ordered} on order`}
          </p>
          {!rows.length && <Empty>No stock.</Empty>}
          {rows.map((b) => {
            const expired = b.expiry < desk.today;
            const steps = [
              ...(b.units ? ["aside", "count", "reprice"] : []),
              ...(b.aside && !expired ? ["restore"] : []),
              ...(b.aside ? ["destroy"] : []),
            ];
            return (
              <div className="batch" key={b.id}>
                <b>
                  Batch {b.lot} · {expired ? "Expired" : "Expiry"}{" "}
                  {until(b.expiry)}
                </b>
                <p>
                  {b.units} for sale
                  {b.aside > 0 && `, ${b.aside} set aside`} · MRP {exact(b.mrp)}
                  {b.size > 1 && ` for ${b.size}`}
                </p>
                <div className="chips">
                  {seller &&
                    steps.map((k) => (
                      <Button
                        key={k}
                        aria-label={batchSteps[k] + ", batch " + b.lot}
                        onClick={() =>
                          choose({ step: k, b: { ...b, expired } })
                        }
                      >
                        {batchSteps[k]}
                      </Button>
                    ))}
                  <Button
                    aria-label={"History of batch " + b.lot}
                    onClick={() => trace(b.lot)}
                  >
                    History
                  </Button>
                </div>
              </div>
            );
          })}
          {seller && (
            <div className="row">
              <Button icon="edit" onClick={() => edit(true)}>
                Change details
              </Button>
              {x.active && !rows.length && (
                <Button
                  onClick={async () => {
                    if (!confirm(`Remove ${x.name} from the list?`)) return;
                    await post("amend", {
                      id: x.id,
                      version: x.version,
                      active: false,
                    });
                    close();
                  }}
                >
                  Remove from the list
                </Button>
              )}
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}

export function Stock({ desk, items, post }) {
  const { facility, today } = desk;
  const [filter, show] = useState("All"),
    [q, type] = useState(""),
    [selected, select] = useState(null),
    [form, open] = useState(""),
    [known, know] = useState(),
    [text, paste] = useState(""),
    [lot, trace] = useState(),
    [size, more] = useState(50),
    [error, fail] = useState("");
  const seller = desk.rights.includes("counter");
  const soon = useMemo(() => expiring(items, today), [items, today]);
  const expired = soon.filter((r) => r.expired);
  const groups = useMemo(() => {
    const ids = (rows) => new Set(rows.map((r) => r.item.id));
    return {
      Low: ids(toOrder(items, today)),
      "Expiring in 90 days": ids(soon.filter((r) => !r.expired)),
      Expired: ids(expired),
      "Set aside": new Set(
        items
          .filter((x) => Object.values(x.batches).some((b) => b.aside))
          .map((x) => x.id),
      ),
    };
  }, [items, today]);
  const names = [
    "All",
    ...Object.keys(groups).filter((k) => groups[k].size || k === filter),
  ];
  const rows = (
    q.trim()
      ? findItems(items, q, 200)
      : items
          .filter((x) => x.active)
          .sort((a, b) => a.name.localeCompare(b.name))
  ).filter((x) => filter === "All" || groups[filter].has(x.id));
  async function start(name) {
    fail("");
    try {
      if (["add", "detail"].includes(name) && !known && seller)
        know((await ask("medicines", { facility })).items);
      open(name);
    } catch (e) {
      fail(e.message);
    }
  }
  const lines = parseMedicines(text);
  return (
    <div className="stack">
      {errorBox(error)}
      {expired.length > 0 && (
        <div className="notice stack" role="status">
          <b>
            {expired.length} expired{" "}
            {expired.length === 1 ? "batch is" : "batches are"} still on the
            sale shelf.
          </b>
          <p>
            {expired.map((r) => `${r.item.name}, ${r.batch.lot}`).join("; ")}
          </p>
          {seller && (
            <div>
              <Button
                onClick={async () => {
                  if (!confirm("Set aside all expired stock?")) return;
                  try {
                    await post("aside", {
                      reason: "Expired",
                      note: "",
                      rows: expired.slice(0, 40).map((r) => ({
                        item: r.item.id,
                        batch: r.batch.id,
                        units: r.batch.units,
                      })),
                    });
                  } catch (e) {
                    fail(e.message);
                  }
                }}
              >
                Set aside expired stock
              </Button>
            </div>
          )}
        </div>
      )}
      <section className="card stack">
        <header>
          <h2>Medicines · {items.filter((x) => x.active).length}</h2>
          <div className="chips">
            {seller && (
              <>
                <Button icon="plus" primary onClick={() => start("add")}>
                  Add a medicine
                </Button>
                <Button icon="plus" onClick={() => start("list")}>
                  Add a list
                </Button>
                {items.length > 0 && (
                  <Button onClick={() => start("opening")}>
                    Opening stock
                  </Button>
                )}
              </>
            )}
            {items.length > 0 && (
              <Button icon="search" onClick={() => start("recall")}>
                Find a batch
              </Button>
            )}
          </div>
        </header>
        <Field
          name="search"
          type="search"
          label="Find by name, ingredient, maker or barcode"
          optional
          value={q}
          onChange={(e) => type(e.target.value)}
        />
        {names.length > 1 && (
          <Tabs choices={names} value={filter} change={show} />
        )}
        {!rows.length && (
          <Empty>
            {items.length ? "No medicines match." : "No medicines added yet."}
          </Empty>
        )}
        {rows.slice(0, size).map((x) => {
          const first = sellable(x, today)[0];
          return (
            <article className="task" key={x.id}>
              <div>
                <b>{x.name}</b>
                <small>
                  {[
                    x.maker,
                    count(unitsLeft(x, today), x.unit) + " left",
                    first && "next expiry " + until(first.expiry),
                    x.ordered > 0 && x.ordered + " on order",
                    x.schedule !== OPEN && x.schedule,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </div>
              <Button
                aria-label={"Open " + x.name}
                onClick={async () => {
                  await start("detail");
                  select(x.id);
                }}
              >
                Open
              </Button>
            </article>
          );
        })}
        {rows.length > size && (
          <Button onClick={() => more(size + 100)}>
            Show more · {rows.length - size}
          </Button>
        )}
      </section>
      {form === "detail" && selected !== null && (
        <Detail
          key={selected}
          x={items.find((r) => r.id === selected)}
          {...{ desk, known, post }}
          close={() => {
            select(null);
            open("");
          }}
        />
      )}
      {form === "add" && (
        <Modal
          title="Add a medicine"
          close={() => open("")}
          className="letterDialog"
        >
          <ItemForm
            known={known}
            label="Add medicine"
            submit={async (d) => {
              await post("add-items", { items: [d] });
              open("");
            }}
          />
        </Modal>
      )}
      {form === "list" && (
        <Modal
          title="Add a list of medicines"
          close={() => open("")}
          className="letterDialog"
        >
          <Form
            label={lines.length ? `Add ${lines.length} medicines` : "Add"}
            submit={async () => {
              await post("add-items", { items: lines });
              paste("");
              open("");
            }}
          >
            <p>
              Copy the rows from a spreadsheet, one medicine per line, with
              these columns in order: name, maker, unit, units in a pack,
              prescription rule (no, H or H1), GST %, and the level at which to
              order again.
            </p>
            <Field
              name="lines"
              label="Medicines"
              multi
              rows={9}
              value={text}
              onChange={(e) => paste(e.target.value)}
              placeholder="Example 500 tablet, Example Labs, tablet, 10, H, 5, 100"
            />
            <small>
              Up to 300 lines at a time. You can link them to the clinic’s own
              list later.
            </small>
          </Form>
        </Modal>
      )}
      {form === "opening" && (
        <Modal
          title="Opening stock"
          close={() => open("")}
          className="deliveryDialog"
        >
          <p>
            Enter what is already on the shelf when you start using this
            pharmacy. Use Buying for deliveries.
          </p>
          <DeliveryForm
            opening
            {...{ desk, items, post }}
            done={() => open("")}
          />
        </Modal>
      )}
      {form === "recall" && (
        <Modal title="Find a batch" close={() => open("")}>
          <Form
            label="Find batch"
            submit={(d) => {
              const x = items.find((r) => String(r.id) === d.item);
              open("");
              trace({ item: x.id, lot: d.lot });
            }}
          >
            <p>
              Use this after a recall notice. It lists everyone who received the
              batch, even after the stock is gone.
            </p>
            <Field
              name="item"
              label="Medicine"
              options={[
                { value: "", label: "Choose" },
                ...[...items]
                  .sort((a, b) => a.name.localeCompare(b.name))
                  .map((x) => ({
                    value: x.id,
                    label: x.name + " · " + x.maker,
                  })),
              ]}
            />
            <Field name="lot" label="Batch number" maxLength={60} />
          </Form>
        </Modal>
      )}
      {lot && <History {...{ facility }} {...lot} close={() => trace()} />}
    </div>
  );
}
