import { takeTarget } from "../actions/target";
import { StaffShell, SidebarItems } from "../shared/ClinicShell";
import { useState, useEffect } from "react";
import { Form, Field, Button } from "../shared/UI";
import { money } from "../shared/api";
import { rupees, useCommands } from "../operations/client";
import { query, selectFirst } from "./Forms";
import { Pages, stamp } from "./Ledger";
import "./wards.css";

function Reconcile({ m, submit }) {
  return (
    <Form
      label="Reconcile units"
      submit={(d) => submit(d.action, { ...d, units: Number(d.units) })}
    >
      <Field
        name="action"
        label="Disposition"
        options={[
          selectFirst,
          { value: "return-stock", label: "Return reusable stock" },
          { value: "waste-dose", label: "Record ward wastage" },
        ]}
      />
      <Field
        name="units"
        label={"Remaining · " + m.remaining + " " + m.unit}
        type="number"
        min={1}
        max={m.remaining}
      />
      <Field name="reason" label="Reason / inspection" maxLength={300} />
    </Form>
  );
}
function Order({ m, data, save }) {
  const submit = (action, d = {}) =>
    save(action, {
      id: m.id,
      ward: m.ward,
      rx: m.rx,
      orderVersion: m.orderVersion,
      version: m.version,
      ...d,
    });
  const options = Object.values(data.batches)
    .filter(
      (b) =>
        b.medicine.toLowerCase() === m.medicine.toLowerCase() &&
        b.unit.toLowerCase() === m.unit.toLowerCase(),
    )
    .sort((a, b) => a.expiry.localeCompare(b.expiry))
    .map((b) => ({
      value: b.id,
      label: b.lot + " · " + (b.onHand - b.reserved) + " free · " + b.expiry,
    }));
  return (
    <section className="wardBox stack">
      <div className="wardLine">
        <strong>
          {m.name} · {m.suffix}
        </strong>
        <small>
          {data.wards[m.ward]} · {m.state}
        </small>
      </div>
      <h2>{m.medicine}</h2>
      <p>
        {m.dose} · {m.route} · {m.units} {m.unit} every {m.interval} h
      </p>
      <p>{m.directions}</p>
      <small>
        Starts {stamp(m.start)} · {m.prescriber} · v{m.orderVersion}
      </small>
      <b>
        {m.total} {m.unit} requested {m.lot && " · Lot " + m.lot}
      </b>
      {m.state === "Ordered" ? (
        <>
          {options.length ? (
            <Form
              label="Verify & reserve"
              submit={(d) =>
                submit("verify-rx", {
                  batch: d.batch,
                  batchVersion: data.batches[d.batch].version,
                })
              }
            >
              <Field
                name="batch"
                label="Matching lot · available · expiry"
                options={[selectFirst, ...options]}
              />
            </Form>
          ) : (
            <p>Receive a matching medicine and unit to reserve stock.</p>
          )}
          <details>
            <summary>Reject order</summary>
            <Form label="Reject" submit={(d) => submit("reject-rx", d)}>
              <Field label="Reason" name="reason" />
            </Form>
          </details>
        </>
      ) : m.state === "Verified" ? (
        <Form label="Confirm dispensing" submit={() => submit("dispense")} />
      ) : m.state === "Dispensed" ? (
        <small>{m.remaining} units with ward</small>
      ) : (
        <Reconcile m={m} submit={submit} />
      )}
    </section>
  );
}
export default function Pharmacy() {
  const [target] = useState(takeTarget);
  const [data, set] = useState(),
    [error, fail] = useState(""),
    [tab, change] = useState("Orders"),
    [history, show] = useState();
  const { post, busy } = useCommands(undefined, "v2/wards");
  async function refresh(page = -1) {
    try {
      fail("");
      if (tab === "History") show(await query("stock-history", { page }));
      else set(await query("pharmacy"));
    } catch (e) {
      set(null);
      show(null);
      fail(e.message);
    }
  }
  useEffect(() => {
    refresh();
  }, [tab]);
  async function save(action, d) {
    await post(action, d);
    if (action === "receive-stock") change("Batches");
    else await refresh();
  }
  return (
    <StaffShell workspace="Pharmacy" data={data}>
      <main className="nursePage wardPage stack">
        <div className="wardLine">
          <div>
            <h1>Pharmacy</h1>
          </div>
          <Button disabled={busy} onClick={() => refresh()}>
            Refresh
          </Button>
        </div>
        <SidebarItems
          title="Inventory"
          items={["Orders", "Batches", "Receive", "History"]
            .filter(
              (x) =>
                x !== "Receive" ||
                data?.capabilities?.["pharmacy.dispense"] !== false,
            )
            .map((x, i) => [
              x,
              ["inbox", "book", "plus", "history"][i],
              () => change(x),
              x === tab,
              busy,
            ])}
        />
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {data?.capabilities?.["pharmacy.dispense"] === false && (
          <small>
            Complete outstanding orders and reconcile stock. New receipts are
            paused.
          </small>
        )}
        {tab === "Receive" &&
          data &&
          data.capabilities?.["pharmacy.dispense"] !== false && (
            <Form
              className="wardBox stack"
              label="Receive stock"
              submit={(d) =>
                save("receive-stock", {
                  ...d,
                  packs: Number(d.packs),
                  size: Number(d.size),
                  price: rupees(d.price),
                })
              }
            >
              <Field
                name="medicine"
                label="Medicine · include strength and form"
              />
              <div className="grid">
                <Field name="lot" label="Batch / lot" />
                <Field name="expiry" type="date" label="Expiry" />
                <Field name="packs" label="Packs" type="number" min={1} />
                <Field
                  name="size"
                  label="Units per pack"
                  type="number"
                  min={1}
                />
                <Field name="unit" label="Base unit" placeholder="tablet" />
                <Field
                  name="price"
                  label="Price per unit (₹)"
                  inputMode="decimal"
                />
              </div>
            </Form>
          )}
        {tab === "Orders" && data && (
          <div className="careGrid">
            {Object.values(data.queue)
              .sort(
                (a, b) =>
                  Number(b.rx === target.id) - Number(a.rx === target.id),
              )
              .map((m) => (
                <Order key={m.rx + m.version} m={m} data={data} save={save} />
              ))}
            {!Object.keys(data.queue).length && (
              <p>No outstanding medication orders.</p>
            )}
          </div>
        )}
        {tab === "Batches" && data && (
          <div className="careGrid">
            {!Object.keys(data.batches).length && (
              <p>Use Receive to add a medicine batch.</p>
            )}
            {Object.values(data.batches).map((b) => (
              <section className="wardBox stack" key={b.id + b.version}>
                <h2>{b.medicine}</h2>
                <strong>
                  {b.lot} · Expires {b.expiry}
                </strong>
                <p>
                  {b.onHand - b.reserved} available · {b.reserved} reserved ·{" "}
                  {b.onHand} on hand
                </p>
                <small>
                  {b.size} per pack · {money(b.price)} per {b.unit}
                </small>
                <details>
                  <summary>Record wastage</summary>
                  <Form
                    label="Confirm wastage"
                    submit={(d) =>
                      save("waste-stock", {
                        ...d,
                        units: Number(d.units),
                        batch: b.id,
                        batchVersion: b.version,
                      })
                    }
                  >
                    <Field
                      name="units"
                      label="Base units"
                      type="number"
                      min={1}
                      max={b.onHand - b.reserved}
                    />
                    <Field name="reason" label="Reason" />
                  </Form>
                </details>
              </section>
            ))}
          </div>
        )}
        {tab === "History" && history && (
          <>
            <Pages {...history} load={refresh} />
            {history.items.map((x) => (
              <section key={x.id} className="wardBox">
                <b>
                  {x.medicine} · {x.lot} · {x.action}
                </b>
                <p>
                  {x.units} {x.unit} · {x.balance} on hand · {x.reserved}{" "}
                  reserved
                </p>
                <small>
                  {x.by} · {stamp(x.at)} · {x.reason}{" "}
                  {x.credit > 0 && money(x.credit) + " returned"}
                </small>
              </section>
            ))}
          </>
        )}
      </main>
    </StaffShell>
  );
}
