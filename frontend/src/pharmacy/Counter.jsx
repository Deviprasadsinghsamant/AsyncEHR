import { useEffect, useRef, useState } from "react";
import { rupees } from "../operations/client";
import { errorBox } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal, Tabs } from "../shared/UI";
import { clock, dateText, demographics } from "../shared/api";
import {
  count,
  allot,
  findItems,
  lineAmounts,
  matches,
  OPEN,
  parseScan,
  payable,
  quantity,
  sellable,
  unitsLeft,
} from "./bill";
import { ask, exact, until } from "./client";
import { BillSheet, PrintDialog } from "./Sheets";

const modes = {
  clinic: "Clinic prescription",
  outside: "Outside prescription",
  none: "No prescription",
};
export const methods = ["Cash", "UPI", "Card", "Transfer"];

export function Till({ desk, post, refresh }) {
  const [counting, open] = useState(false);
  const { till } = desk;
  if (!till)
    return (
      <section className="card stack">
        <h2>Open your till</h2>
        <p>Count the cash in the drawer before the first sale.</p>
        <Form
          label="Open till"
          submit={async (d) => {
            await post("open-till", { ...d, opening: rupees(d.opening) });
            await refresh();
          }}
        >
          <div className="grid">
            <Field
              name="till"
              label="Till name"
              maxLength={40}
              defaultValue="Pharmacy"
            />
            <Field
              name="opening"
              label="Cash in the drawer (₹)"
              inputMode="decimal"
            />
          </div>
        </Form>
      </section>
    );
  const old = till.day !== desk.today;
  return (
    <div className={old ? "notice stack" : "tillBar"}>
      <span>
        {old ? (
          <b>
            This till is from {dateText(till.day)}. Count and close it before
            selling today.
          </b>
        ) : (
          <>
            Your till, <b>{till.till}</b>, is open.
          </>
        )}
      </span>
      <Button onClick={() => open(true)}>Count and close</Button>
      {counting && (
        <Modal title="Count and close the till" close={() => open(false)}>
          <Form
            label="Close till"
            submit={async (d) => {
              await post("close-till", {
                version: till.version,
                counted: rupees(d.counted),
                reason: d.reason,
              });
              open(false);
              await refresh();
            }}
          >
            <p>Count the cash in the drawer, including the opening cash.</p>
            <Field
              name="counted"
              label="Cash counted (₹)"
              inputMode="decimal"
            />
            <Field
              name="reason"
              label="Reason, if it does not match"
              maxLength={300}
              optional
            />
          </Form>
        </Modal>
      )}
    </div>
  );
}

function Waiting({ desk, open, refresh }) {
  const rows = desk.waiting.filter((x) =>
    ["Waiting", "Part given"].includes(x.state),
  );
  return (
    <section className="card stack">
      <header>
        <h2>Prescriptions today</h2>
        <Button icon="refresh" onClick={refresh}>
          Refresh
        </Button>
      </header>
      {!rows.length && <Empty>No prescriptions are waiting.</Empty>}
      {rows.map((x) => (
        <article className="task" key={x.id}>
          <div>
            <b>
              {x.name} · {x.suffix}
            </b>
            <small>
              {clock(x.at)} · {x.doctor} · {count(x.count, "medicine")}
              {x.state !== "Waiting" && " · " + x.state}
            </small>
          </div>
          <Button
            primary={x.state === "Waiting"}
            aria-label={"Fill prescription for " + x.name}
            onClick={() => open(x.patient, x.id)}
          >
            Fill
          </Button>
        </article>
      ))}
    </section>
  );
}

function FindPatient({ facility, choose }) {
  const [found, set] = useState();
  return (
    <section className="card stack">
      <h2>Earlier prescription</h2>
      <Form
        label="Find patient"
        submit={async (d) =>
          set((await ask("search", { facility, phone: d.phone })).items)
        }
      >
        <Field name="phone" type="tel" label="Mobile number" maxLength={24} />
      </Form>
      {found?.length === 0 && <Empty>No patient has this number.</Empty>}
      {found?.map((x) => (
        <article className="task" key={x.id}>
          <div>
            <b>{x.name}</b>
            <small>{demographics(x)}</small>
          </div>
          <Button onClick={() => choose(x.id)}>Prescriptions</Button>
        </article>
      ))}
    </section>
  );
}

export function FindMedicine({
  items,
  today,
  add,
  label = "Add a medicine",
  ...props
}) {
  const [q, type] = useState("");
  const rows = findItems(items, q);
  const pick = (x) => {
    type("");
    add(x, parseScan(q));
  };
  return (
    <div className="medicineFind">
      <Field
        name="find"
        type="search"
        label={label}
        placeholder="Name, ingredient or barcode"
        autoComplete="off"
        optional
        {...props}
        value={q}
        onChange={(e) => type(e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== "Enter") return;
          e.preventDefault();
          if (rows.length) pick(rows[0]);
        }}
      />
      {q.trim() && (
        <ul>
          {rows.map((x) => (
            <li key={x.id}>
              <button type="button" onClick={() => pick(x)}>
                <b>{x.name}</b>
                <small>
                  {[
                    x.maker,
                    count(unitsLeft(x, today), x.unit) + " left",
                    x.rack && "Rack " + x.rack,
                    x.schedule !== OPEN && x.schedule,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </button>
            </li>
          ))}
          {!rows.length && <li>No medicine found.</li>}
        </ul>
      )}
    </div>
  );
}

function Line({ row, item, today, change, remove, asked }) {
  const units = Number(row.units) || 0;
  const { lines, short } = allot(item, units, today, row.batch);
  const options = sellable(item, today);
  const linked = !asked || item.medicine === asked.medicine.id;
  return (
    <div className="cartLine">
      <div className="cartName">
        <b>{item.name}</b>
        <small>
          {[
            item.maker,
            item.rack && "Rack " + item.rack,
            item.schedule !== OPEN && item.schedule,
          ]
            .filter(Boolean)
            .join(" · ")}
        </small>
      </div>
      <Field
        name={"units-" + row.key}
        autoFocus
        label={"Quantity · " + item.unit}
        type="number"
        min={1}
        max={10000}
        step={item.loose ? 1 : item.size}
        value={row.units}
        onChange={(e) => change({ units: e.target.value })}
      />
      <Field
        name={"batch-" + row.key}
        label="Batch"
        optional
        value={row.batch}
        onChange={(e) => change({ batch: e.target.value })}
        options={[
          { value: "", label: "Earliest expiry first" },
          ...options.map((b) => ({
            value: b.id,
            label: `${b.lot} · ${until(b.expiry)} · ${b.units} left`,
          })),
        ]}
      />
      <Button aria-label={"Remove " + item.name} onClick={remove}>
        Remove
      </Button>
      <div className="cartNotes">
        {!options.length && <p className="danger">Out of stock.</p>}
        {lines.map((l) => (
          <p key={l.batch.id}>
            Take <b>{count(l.units, item.unit)}</b> from batch{" "}
            <b>{l.batch.lot}</b>, expiry {until(l.batch.expiry)}
          </p>
        ))}
        {options.length > 0 && short > 0 && (
          <p className="danger">
            {item.loose
              ? `${short} more than the stock. Give what is left and mark the rest as later.`
              : `Sold in full packs of ${item.size}. Change the quantity.`}
          </p>
        )}
        {asked && (
          <Check
            name={"more-" + row.key}
            required={false}
            checked={row.more}
            onChange={(e) => change({ more: e.target.checked })}
          >
            The rest will be given later
          </Check>
        )}
        {!linked && (
          <Field
            name={"agreed-" + row.key}
            label={`Not linked to ${asked.medicine.name}. Doctor who agreed to the change`}
            maxLength={120}
            value={row.agreed}
            onChange={(e) => change({ agreed: e.target.value })}
          />
        )}
      </div>
    </div>
  );
}

const describe = (x) =>
  [
    x.quantity && "Quantity " + x.quantity,
    x.dose && "Dose " + x.dose,
    x.route,
    x.timing,
    x.duration,
    x.directions,
  ]
    .filter(Boolean)
    .join(" · ");

function Prescription({ rx, items, today, add, cart, skip }) {
  return (
    <div className="stack">
      <p>
        <b>{rx.doctor}</b> · {dateText(rx.at)}
        {rx.state !== "Waiting" && " · " + rx.state}
      </p>
      {Date.parse(today) - Date.parse(rx.at) > 30 * 86400000 && (
        <p className="notice">
          This prescription is more than 30 days old. Check with the doctor
          before giving it.
        </p>
      )}
      {rx.lines.map((x, n) => {
        const options = matches(items, x.medicine, today).slice(0, 4);
        const added = cart.some((r) => r.rx === n);
        return (
          <div className="rxLine" key={n}>
            <div>
              <b>
                {n + 1}. {x.medicine.name}
              </b>
              <small>{describe(x)}</small>
              {x.given && (
                <small>
                  <b>
                    {x.given.done ? "Given" : "Part given"}:{" "}
                    {count(x.given.units, x.given.unit)}
                  </b>
                </small>
              )}
            </div>
            <div className="chips">
              {options.map((item) => (
                <Button
                  key={item.id}
                  aria-label={"Add " + item.name + " from " + item.maker}
                  primary={!added && item === options[0] && !x.given?.done}
                  onClick={() => add(item, n, quantity(x.quantity))}
                >
                  {item.name} · {unitsLeft(item, today)} left
                </Button>
              ))}
              {!options.length && (
                <small>
                  Not found in stock. Use the search below, then choose this
                  line.
                </small>
              )}
            </div>
          </div>
        );
      })}
      {skip && (
        <div>
          <Button onClick={skip}>
            {rx.state === "Waiting" ? "Not buying here" : "Nothing more needed"}
          </Button>
        </div>
      )}
    </div>
  );
}

function Sale({ desk, items, post, start, leave, sold }) {
  const { today, settings, facility } = desk;
  const [mode, setMode] = useState(start.mode),
    [cart, set] = useState([]),
    [percent, setPercent] = useState("0"),
    [method, setMethod] = useState("Cash"),
    [given, setGiven] = useState(""),
    [chosen, choose] = useState(start.rx);
  const next = useRef(0);
  const byId = new Map(items.map((x) => [x.id, x]));
  const rx = start.found?.prescriptions.find((x) => x.id === chosen);
  const person = start.found?.person;
  const edit = (key, d) =>
    set((c) => c.map((r) => (r.key === key ? { ...r, ...d } : r)));
  function add(item, line = null, units = "") {
    set((c) => [
      ...c,
      {
        key: next.current++,
        item: item.id,
        units: String(units || (item.loose ? "" : item.size)),
        batch: "",
        rx: line,
        loose: line === null,
        more: false,
        agreed: "",
      },
    ]);
  }
  const off = Number(percent) || 0;
  const registered = settings.tax === "Regular";
  const lines = [];
  let problem = cart.length ? "" : "Add a medicine to start the bill.";
  const seen = new Set();
  for (const r of cart) {
    const item = byId.get(r.item),
      units = Number(r.units) || 0,
      got = allot(item, units, today, r.batch);
    if (seen.has(item.id))
      problem ||= `${item.name} is on the bill twice. Change its quantity instead.`;
    seen.add(item.id);
    if (!units) problem ||= `Enter a quantity for ${item.name}.`;
    else if (got.short) problem ||= `Check the quantity of ${item.name}.`;
    for (const l of got.lines)
      lines.push({
        item: item.id,
        batch: l.batch.id,
        units: l.units,
        line: r.rx,
        more: r.more,
        agreed: r.agreed,
        ...lineAmounts(
          l.batch.mrp,
          l.batch.size,
          l.units,
          off,
          item.tax,
          registered,
        ),
      });
    if (item.schedule !== OPEN && mode === "none")
      problem ||= `${item.name} needs a prescription.`;
    if (item.schedule !== OPEN && mode === "clinic" && r.rx === null)
      problem ||= `Choose the prescription line for ${item.name}.`;
  }
  const sum = (k) => lines.reduce((n, x) => n + x[k], 0);
  const total = sum("net"),
    amount = payable(total);
  const strict = cart.some((r) => byId.get(r.item).schedule !== OPEN);
  const again =
    mode === "clinic" && cart.some((r) => rx?.lines[r.rx]?.given?.done);
  const change = /^\d+(\.\d{1,2})?$/.test(given) ? rupees(given) - amount : -1;
  return (
    <section className="card stack">
      <header>
        <h2>{person ? person.name : "New bill"}</h2>
        <Button onClick={leave}>Cancel this bill</Button>
      </header>
      {person && (
        <p>
          Chart {person.suffix} ·{" "}
          {person.allergies ? (
            <b className="danger">Allergies: {person.allergies}</b>
          ) : (
            "No allergies recorded. Ask the patient."
          )}
        </p>
      )}
      {!start.found && (
        <Tabs
          choices={[modes.none, modes.outside]}
          value={modes[mode]}
          change={(v) =>
            setMode(Object.keys(modes).find((k) => modes[k] === v))
          }
        />
      )}
      {start.found && start.found.prescriptions.length > 1 && (
        <Field
          name="prescription"
          label="Prescription"
          value={chosen}
          onChange={(e) => {
            choose(e.target.value);
            set([]);
          }}
          options={start.found.prescriptions.map((x) => ({
            value: x.id,
            label: `${dateText(x.at)} · ${x.doctor} · ${x.status === "Issued" ? x.state : x.status}`,
          }))}
        />
      )}
      {start.found && !rx && (
        <Empty>No prescription from the last six months.</Empty>
      )}
      {rx && rx.status !== "Issued" && (
        <p className="error" role="alert">
          The doctor cancelled this prescription. Do not give these medicines.
        </p>
      )}
      {rx?.status === "Issued" && (
        <Prescription
          {...{ rx, items, today, add, cart }}
          skip={
            ["Waiting", "Part given"].includes(rx.state)
              ? async () => {
                  if (!confirm("Take this prescription off the waiting list?"))
                    return;
                  await post("skip", {
                    patient: person.id,
                    prescription: rx.id,
                  });
                  leave();
                }
              : null
          }
        />
      )}
      {(mode !== "clinic" || rx?.status === "Issued") && (
        <Form
          className="stack"
          label={
            cart.length > 0 &&
            (amount ? "Save bill · " + exact(amount) : "Save bill")
          }
          submit={async (d) => {
            if (problem) throw Error(problem);
            const result = await post("sell", {
              ...d,
              basis: mode,
              patient: person?.id || "",
              prescription: rx?.id || "",
              lines: lines.map(
                ({ item, batch, units, line, more, agreed }) => ({
                  item,
                  batch,
                  units,
                  line,
                  more,
                  agreed,
                }),
              ),
              discount: off,
              method,
              confirmed: d.confirmed === "on",
              total: amount,
            });
            await sold(result);
          }}
        >
          <FindMedicine
            {...{ items, today }}
            autoFocus={!start.found}
            add={(x) => add(x)}
            label={cart.length ? "Add another medicine" : "Add a medicine"}
          />
          {cart.map((r) => (
            <div key={r.key}>
              <Line
                row={r}
                item={byId.get(r.item)}
                asked={r.rx === null ? null : rx?.lines[r.rx]}
                {...{ today }}
                change={(d) => edit(r.key, d)}
                remove={() => set((c) => c.filter((x) => x.key !== r.key))}
              />
              {mode === "clinic" && r.loose && (
                <Field
                  name={"line-" + r.key}
                  label="For prescription line"
                  value={r.rx ?? ""}
                  onChange={(e) =>
                    edit(r.key, {
                      rx: e.target.value === "" ? null : Number(e.target.value),
                    })
                  }
                  options={[
                    { value: "", label: "Not on the prescription" },
                    ...rx.lines.map((x, n) => ({
                      value: n,
                      label: `${n + 1}. ${x.medicine.name}`,
                    })),
                  ]}
                  optional
                />
              )}
            </div>
          ))}
          {cart.length > 0 && (
            <>
              <div className="grid">
                {!person && (
                  <>
                    <Field
                      name="name"
                      label={
                        mode === "none"
                          ? "Patient’s name · optional"
                          : "Patient’s name"
                      }
                      maxLength={120}
                      optional={mode === "none"}
                    />
                    <Field
                      name="phone"
                      type="tel"
                      label="Mobile number · optional"
                      maxLength={24}
                      optional
                    />
                  </>
                )}
                <Field
                  name="address"
                  label={
                    strict
                      ? "Patient’s address, for the register"
                      : "Patient’s address · optional"
                  }
                  defaultValue={person?.address}
                  maxLength={200}
                  optional={!strict}
                />
                {mode === "outside" && (
                  <>
                    <Field
                      name="doctor"
                      label="Doctor’s name"
                      maxLength={120}
                    />
                    <Field
                      name="doctorAddress"
                      label="Doctor’s address"
                      maxLength={200}
                    />
                    <Field
                      name="doctorNumber"
                      label="Doctor’s registration · optional"
                      maxLength={60}
                      optional
                    />
                    <Field
                      name="written"
                      type="date"
                      label="Date on the prescription"
                      max={today}
                    />
                  </>
                )}
              </div>
              {again && (
                <Field
                  name="repeat"
                  label="Already given. What did the doctor write about repeats?"
                  maxLength={200}
                />
              )}
              <dl className="billTotals">
                <div>
                  <dt>Price</dt>
                  <dd>{exact(sum("gross"))}</dd>
                </div>
                {off > 0 && (
                  <div>
                    <dt>Discount {off}%</dt>
                    <dd>−{exact(sum("discount"))}</dd>
                  </div>
                )}
                {total !== amount && (
                  <div>
                    <dt>Rounded down</dt>
                    <dd>−{exact(total - amount)}</dd>
                  </div>
                )}
                <div className="due">
                  <dt>To pay</dt>
                  <dd>{exact(amount)}</dd>
                </div>
              </dl>
              <div className="grid">
                {settings.discount > 0 && (
                  <Field
                    name="percent"
                    type="number"
                    min={0}
                    max={settings.discount}
                    label={`Discount % · up to ${settings.discount}`}
                    value={percent}
                    onChange={(e) => setPercent(e.target.value)}
                  />
                )}
                {amount > 0 && (
                  <Field
                    name="method"
                    label="Paid by"
                    options={methods}
                    value={method}
                    onChange={(e) => setMethod(e.target.value)}
                  />
                )}
                {amount > 0 &&
                  (method === "Cash" ? (
                    <div>
                      <Field
                        name="cash"
                        label="Cash received (₹) · optional"
                        inputMode="decimal"
                        optional
                        value={given}
                        onChange={(e) => setGiven(e.target.value)}
                      />
                      {change >= 0 && (
                        <small role="status">
                          Give back <b>{exact(change)}</b>
                        </small>
                      )}
                    </div>
                  ) : (
                    <Field
                      name="reference"
                      label="Payment reference"
                      maxLength={100}
                    />
                  ))}
              </div>
              {amount > 0 && (
                <Check name="confirmed" key={method}>
                  {exact(amount)} has been received
                </Check>
              )}
            </>
          )}
        </Form>
      )}
    </section>
  );
}

export function Counter({ desk, items, post, refresh }) {
  const { facility } = desk;
  const [start, begin] = useState(),
    [bill, show] = useState(),
    [error, fail] = useState("");
  const top = useRef();
  useEffect(() => {
    if (start) top.current?.scrollIntoView({ block: "start" });
  }, [start]);
  async function open(patient, prescription = "") {
    fail("");
    try {
      const found = await ask("prescriptions", {
        facility,
        patient,
        prescription,
      });
      begin({
        mode: "clinic",
        found,
        rx: prescription || found.prescriptions[0]?.id || "",
      });
    } catch (e) {
      fail(e.message);
    }
  }
  const ready =
    desk.enabled && desk.till && desk.till.day === desk.today && items;
  return (
    <div className="stack" ref={top}>
      {errorBox(error)}
      {!desk.enabled && (
        <p className="notice">
          New sales are paused for this clinic. You can still take returns and
          close your till.
        </p>
      )}
      {!start && <Till {...{ desk, post, refresh }} />}
      {ready && start && (
        <Sale
          key={(start.rx || "") + start.mode}
          {...{ desk, items, post, start }}
          leave={() => {
            begin();
            refresh();
          }}
          sold={async (r) => {
            begin();
            await refresh();
            show(await ask("sale", { facility, id: r.id }));
          }}
        />
      )}
      {ready && !start && (
        <>
          <div className="row">
            <Button
              primary
              icon="plus"
              onClick={() => begin({ mode: "none", rx: "" })}
            >
              New bill
            </Button>
          </div>
          <Waiting {...{ desk, open, refresh }} />
          <FindPatient {...{ facility }} choose={open} />
        </>
      )}
      {bill && (
        <PrintDialog title={bill.number} close={() => show()}>
          <BillSheet bill={bill} />
        </PrintDialog>
      )}
    </div>
  );
}
