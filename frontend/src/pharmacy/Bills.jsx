import { useEffect, useState } from "react";
import { errorBox, Pages } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import { ask, exact } from "./client";
import { count } from "./bill";
import { methods } from "./Counter";
import { BillSheet, CreditSheet, PrintDialog } from "./Sheets";

/** The same sums as the server: each line by share, then the bill's rounding. */
export function refundFor(bill, back) {
  const returned = bill.lines.reduce(
    (n, x, i) =>
      n + Math.floor((x.net * (x.returned + (back[i] || 0))) / x.units),
    0,
  );
  return bill.total
    ? Math.floor((bill.amount * returned) / bill.total) - bill.refunded
    : 0;
}

function Return({ bill, post, done, close, today }) {
  const [back, set] = useState({}),
    [resell, mark] = useState({}),
    [method, setMethod] = useState(bill.method || "Cash");
  const amount = refundFor(bill, back);
  return (
    <Modal title="Take back medicines" close={close} className="letterDialog">
      <Form
        label={"Save return · refund " + exact(amount)}
        submit={async (d) => {
          const lines = bill.lines
            .map((_, line) => ({
              line,
              units: back[line] || 0,
              resell: Boolean(resell[line]),
            }))
            .filter((x) => x.units);
          if (!lines.length) throw Error("Enter how many are coming back.");
          await post("refund", {
            id: bill.id,
            revision: bill.revision,
            lines,
            reason: d.reason,
            method,
            reference: d.reference || "",
            confirmed: d.confirmed === "on",
            total: amount,
          });
          await done();
        }}
      >
        <p>
          Returned medicine is set aside and not sold again, unless the
          pharmacist has checked that the pack is sealed and was stored well.
        </p>
        {bill.lines.map((x, i) => {
          const left = x.units - x.returned;
          if (!left) return null;
          return (
            <div className="rxLine" key={i}>
              <div>
                <b>{x.name}</b>
                <small>
                  Batch {x.lot} · {count(left, x.unit)} can come back
                </small>
              </div>
              <Field
                name={"back-" + i}
                label="Quantity coming back"
                type="number"
                min={0}
                max={left}
                optional
                value={back[i] ?? ""}
                onChange={(e) =>
                  set((b) => ({ ...b, [i]: Number(e.target.value) }))
                }
              />
              {back[i] > 0 && x.expiry >= today && (
                <Check
                  name={"resell-" + i}
                  required={false}
                  checked={Boolean(resell[i])}
                  onChange={(e) =>
                    mark((r) => ({ ...r, [i]: e.target.checked }))
                  }
                >
                  Checked and sealed, put back on sale
                </Check>
              )}
            </div>
          );
        })}
        <Field name="reason" label="Reason" maxLength={300} />
        {amount > 0 && (
          <>
            <Field
              name="method"
              label="Refund by"
              options={methods}
              value={method}
              onChange={(e) => setMethod(e.target.value)}
            />
            {method !== "Cash" && (
              <Field
                name="reference"
                label="Refund reference"
                maxLength={100}
              />
            )}
            <Check name="confirmed" key={method}>
              {exact(amount)} has been given back
            </Check>
          </>
        )}
      </Form>
    </Modal>
  );
}

export function Bills({ desk, post, refresh }) {
  const { facility } = desk;
  const [list, set] = useState(),
    [bill, show] = useState(),
    [note, print] = useState(),
    [returning, take] = useState(false),
    [error, fail] = useState("");
  const load = (page = -1) =>
    ask("sales", { facility, page })
      .then(set)
      .catch((e) => fail(e.message));
  const open = async (d) => {
    fail("");
    try {
      show(await ask("sale", { facility, ...d }));
    } catch (e) {
      fail(e.message);
    }
  };
  useEffect(() => {
    load();
  }, []);
  const seller = desk.rights.includes("counter");
  const left = bill?.lines.some((x) => x.units > x.returned);
  return (
    <section className="card stack">
      <h2>Bills</h2>
      <Form label="Find bill" submit={(d) => open({ number: d.number.trim() })}>
        <Field
          name="number"
          label="Bill number"
          placeholder={desk.settings.prefix + "/26-27/000001"}
          maxLength={16}
        />
      </Form>
      {errorBox(error)}
      {!list && !error && <p role="status">Loading…</p>}
      {list?.items.length === 0 && <Empty>No bills yet.</Empty>}
      {list?.items.map((x) => (
        <article className="task" key={x.id}>
          <div>
            <b>
              {x.number} · {x.name}
            </b>
            <small>
              {[
                dateText(x.at) + ", " + clock(x.at),
                exact(x.amount),
                x.refunded > 0 && exact(x.refunded) + " refunded",
                x.by,
              ]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </div>
          <Button
            aria-label={"Open " + x.number}
            onClick={() => open({ id: x.id })}
          >
            Open
          </Button>
        </article>
      ))}
      <Pages list={list} load={load} />
      {bill && !returning && !note && (
        <PrintDialog
          title={bill.number}
          close={() => show()}
          more={
            <>
              {bill.credits.map((x) => (
                <Button key={x.number} onClick={() => print(x)}>
                  Credit note {x.number} · {exact(x.amount)}
                </Button>
              ))}
              {seller && left && (
                <Button
                  disabled={!desk.till || desk.till.day !== desk.today}
                  onClick={() => take(true)}
                >
                  {desk.till?.day === desk.today
                    ? "Take back medicines"
                    : "Open your till to take back medicines"}
                </Button>
              )}
            </>
          }
        >
          <BillSheet bill={bill} />
        </PrintDialog>
      )}
      {returning && (
        <Return
          {...{ bill, post }}
          today={desk.today}
          close={() => take(false)}
          done={async () => {
            await refresh();
            const fresh = await ask("sale", { facility, id: bill.id });
            show(fresh);
            take(false);
            print(fresh.credits.at(-1));
            load(list?.page ?? -1);
          }}
        />
      )}
      {note && (
        <PrintDialog title={note.number} close={() => print()}>
          <CreditSheet note={note} />
        </PrintDialog>
      )}
    </section>
  );
}
