import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { Button, Empty, Field } from "../shared/UI";
import { dateText } from "../shared/api";
import { count, csv, unitsLeft } from "./bill";
import { ask, download, exact, until } from "./client";
import { PrintDialog, RegisterSheet } from "./Sheets";

const plain = (paise) => (paise / 100).toFixed(2);

const Total = ({ name, value, note }) => (
  <div>
    <small>{name}</small>
    <b>{value}</b>
    {note && <small>{note}</small>}
  </div>
);

/** Every page of one month's register, oldest first. */
async function register(facility, month) {
  let list = await ask("h1", { facility, month });
  const pages = [list.items];
  while (list.page > 0) {
    list = await ask("h1", { facility, month, page: list.page - 1 });
    pages.push(list.items);
  }
  return pages.flat().sort((a, b) => a.at.localeCompare(b.at));
}

const stockRows = (items, today) => [
  [
    "Medicine",
    "Maker",
    "Batch",
    "Expiry",
    "For sale",
    "Set aside",
    "Unit",
    "MRP of a pack",
    "Units in the pack",
    "Cost of stock",
    "Expired",
  ],
  ...items.flatMap((x) =>
    Object.values(x.batches).map((b) => [
      x.name,
      x.maker,
      b.lot,
      b.expiry,
      b.units,
      b.aside,
      x.unit,
      plain(b.mrp),
      b.size,
      plain(b.value),
      b.expiry < today ? "Yes" : "",
    ]),
  ),
];

const registerRows = (rows) => [
  [
    "Date",
    "Bill",
    "Patient",
    "Address",
    "Doctor",
    "Doctor's address",
    "Medicine",
    "Maker",
    "Batch",
    "Expiry",
    "Quantity",
    "Unit",
  ],
  ...rows.map((x) => [
    x.at.slice(0, 10),
    x.number,
    x.name,
    x.address,
    x.doctor,
    x.doctorAddress,
    x.medicine,
    x.maker,
    x.lot,
    x.expiry,
    x.units,
    x.unit,
  ]),
];

function Month({ t, settings }) {
  const tax = Object.values(t.tax).reduce((n, x) => n + x.tax, 0);
  const taken = t.sales - t.refunded;
  const margin = taken - tax - (t.cost - t.restored);
  const days = Object.entries(t.days).sort((a, b) => a[0] - b[0]);
  return (
    <>
      <div className="totals">
        <Total
          name="Sales"
          value={exact(t.sales)}
          note={count(t.bills, "bill")}
        />
        <Total
          name="Refunds"
          value={exact(t.refunded)}
          note={count(t.refunds, "return")}
        />
        <Total
          name="Margin on sales"
          value={exact(margin)}
          note="Before rent, pay and losses"
        />
        <Total
          name="Bought"
          value={exact(t.bought)}
          note={count(t.deliveries, "delivery")}
        />
        <Total name="Paid to suppliers" value={exact(t.paid)} />
        <Total
          name="Stock lost"
          value={exact(t.lost)}
          note="Destroyed, miscounted or returned for less"
        />
      </div>
      {t.bills > 0 && (
        <div className="reportTables">
          <div className="billScroll">
            <table className="plainTable">
              <caption>Paid by</caption>
              <tbody>
                {Object.entries(t.methods)
                  .sort()
                  .map(([k, v]) => (
                    <tr key={k}>
                      <th scope="row">{k}</th>
                      <td>{exact(v)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          {settings.tax === "Regular" && (
            <div className="billScroll">
              <table className="plainTable">
                <caption>GST on sales, after returns</caption>
                <thead>
                  <tr>
                    <th scope="col">Rate</th>
                    <th scope="col">Taxable value</th>
                    <th scope="col">GST</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(t.tax)
                    .sort((a, b) => a[0] - b[0])
                    .map(([rate, x]) => (
                      <tr key={rate}>
                        <th scope="row">{rate}%</th>
                        <td>{exact(x.taxable)}</td>
                        <td>{exact(x.tax)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
          <details>
            <summary>Day by day</summary>
            <div className="billScroll">
              <table className="plainTable">
                <thead>
                  <tr>
                    <th scope="col">Day</th>
                    <th scope="col">Bills</th>
                    <th scope="col">Sales</th>
                    <th scope="col">Refunds</th>
                  </tr>
                </thead>
                <tbody>
                  {days.map(([day, x]) => (
                    <tr key={day}>
                      <th scope="row">
                        {dateText(t.month + "-" + day.padStart(2, "0"))}
                      </th>
                      <td>{x.bills}</td>
                      <td>{exact(x.sales)}</td>
                      <td>{exact(x.refunds)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </div>
      )}
    </>
  );
}

export function Reports({ desk, items }) {
  const { facility, today, settings } = desk;
  const [month, choose] = useState(today.slice(0, 7)),
    [totals, set] = useState(),
    [rows, show] = useState(),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  useEffect(() => {
    if (!/^20\d{2}-(0[1-9]|1[0-2])$/.test(month)) return;
    let live = true;
    set();
    fail("");
    ask("month", { facility, month })
      .then((t) => live && set(t))
      .catch((e) => live && fail(e.message));
    return () => (live = false);
  }, [month]);
  const name = until(month + "-15");
  async function h1(use) {
    wait(true);
    fail("");
    try {
      use(await register(facility, month));
    } catch (e) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  const worth = items.reduce(
    (n, x) => n + Object.values(x.batches).reduce((m, b) => m + b.value, 0),
    0,
  );
  const empty = items.filter((x) => x.active && !unitsLeft(x, today)).length;
  return (
    <div className="stack">
      {errorBox(error)}
      <section className="card stack">
        <header>
          <h2>{name}</h2>
          <Field
            name="month"
            type="month"
            label="Month"
            max={today.slice(0, 7)}
            value={month}
            onChange={(e) => choose(e.target.value)}
          />
        </header>
        {!totals && !error && <p role="status">Loading…</p>}
        {totals && <Month t={totals} settings={settings} />}
      </section>
      <section className="card stack">
        <h2>Schedule H1 register · {name}</h2>
        <p>
          Every Schedule H1 medicine sold, with the patient and the doctor. The
          law asks you to keep it for three years. It is never deleted here.
        </p>
        <div className="chips">
          <Button disabled={busy} onClick={() => h1(show)}>
            Open and print
          </Button>
          <Button
            disabled={busy}
            onClick={() =>
              h1((found) =>
                download(`h1-register-${month}.csv`, csv(registerRows(found))),
              )
            }
          >
            Download for a spreadsheet
          </Button>
        </div>
      </section>
      <section className="card stack">
        <h2>Stock today</h2>
        <div className="totals">
          <Total name="Cost of stock" value={exact(worth)} />
          <Total
            name="Medicines"
            value={items.filter((x) => x.active).length}
          />
          <Total name="Out of stock" value={empty} />
        </div>
        <div>
          <Button
            onClick={() =>
              download(`stock-${today}.csv`, csv(stockRows(items, today)))
            }
          >
            Download for a spreadsheet
          </Button>
        </div>
      </section>
      {rows && (
        <PrintDialog
          title={"Schedule H1 register · " + name}
          close={() => show()}
        >
          {rows.length ? (
            <RegisterSheet shop={settings} title={name} rows={rows} />
          ) : (
            <Empty>No Schedule H1 medicine was sold in {name}.</Empty>
          )}
        </PrintDialog>
      )}
    </div>
  );
}
