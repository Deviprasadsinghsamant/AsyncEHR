import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { csv } from "../pharmacy/bill";
import { download, until } from "../pharmacy/client";
import { Button, Empty, Field } from "../shared/UI";
import { dateText } from "../shared/api";
import { ask } from "./client";
import { minutes, percent } from "./model";
import { Table } from "./Parts";
import { YearTable } from "./Waste";

const head = [
  "Place",
  "Risk",
  "Planned",
  "Done",
  "Late",
  "Checked",
  "Sent back",
];
const line = (r) => [
  r.name,
  r.risk,
  r.planned,
  `${r.done}\u00a0(${percent(r.done, r.planned)})`,
  r.late,
  r.checked,
  r.again,
];

const linenWords = {
  bought: "New",
  lost: "Not returned by a laundry",
  discarded: "Discarded",
  fewer: "Missing at a count",
  more: "Found at a count",
};

function Month({ data }) {
  const planned = data.rows.reduce((n, r) => n + r.planned, 0),
    done = data.rows.reduce((n, r) => n + r.done, 0),
    checked = data.rows.reduce((n, r) => n + r.checked, 0),
    q = data.requests;
  const linen = Object.entries(linenWords).filter(
    ([k]) => data.linen?.[k]?.length,
  );
  return (
    <>
      <div className="totals">
        <div>
          <small>Rounds done</small>
          <b>{percent(done, planned)}</b>
          <small>
            {done} of {planned}
          </small>
        </div>
        <div>
          <small>Rounds checked</small>
          <b>{percent(checked, done)}</b>
          <small>by a second person</small>
        </div>
        <div>
          <small>Requests done</small>
          <b>{q?.done || 0}</b>
          <small>{percent(q?.within || 0, q?.done || 0)} in time</small>
        </div>
        <div>
          <small>Average time to finish</small>
          <b>{q?.done ? minutes(Math.round(q.minutes / q.done)) : "–"}</b>
          <small>from request to done</small>
        </div>
      </div>
      {data.rows.length > 0 ? (
        <Table
          caption="Cleaning rounds"
          head={head}
          rows={data.rows.map(line)}
        />
      ) : (
        <Empty>No rounds were due in this month.</Empty>
      )}
      {data.regular.length > 0 && (
        <Table
          caption="Regular jobs done"
          head={["Job", "Date", "Done by", "Note"]}
          rows={data.regular.map((x) => [
            x.name,
            dateText(x.day),
            x.worker,
            x.note,
          ])}
        />
      )}
      {linen.length > 0 && (
        <Table
          caption="Changes in the linen total"
          head={["Change", "Pieces"]}
          rows={linen.map(([k, text]) => [
            text,
            data.linen[k].map((x) => `${x.count} × ${x.name}`).join(", "),
          ])}
        />
      )}
    </>
  );
}

export function Reports({ desk }) {
  const { facility, today } = desk;
  const [month, choose] = useState(today.slice(0, 7)),
    [data, set] = useState(),
    [year, pick] = useState(Number(today.slice(0, 4))),
    [totals, show] = useState(),
    [error, fail] = useState("");
  useEffect(() => {
    if (!/^20\d{2}-(0[1-9]|1[0-2])$/.test(month)) return;
    let live = true;
    set();
    fail("");
    ask("month", { facility, month })
      .then((d) => live && set(d))
      .catch((e) => live && fail(e.message));
    return () => (live = false);
  }, [month]);
  return (
    <>
      {errorBox(error)}
      <section className="card stack">
        <header>
          <h2>{until(month + "-15")}</h2>
          <Field
            name="month"
            type="month"
            label="Month"
            max={today.slice(0, 7)}
            value={month}
            onChange={(e) => choose(e.target.value)}
          />
        </header>
        {!data && !error && <p role="status">Loading…</p>}
        {data && <Month data={data} />}
        {data?.rows.length > 0 && (
          <div>
            <Button
              onClick={() =>
                download(
                  `cleaning-${data.month}.csv`,
                  csv([
                    head,
                    ...data.rows.map((r) => [
                      r.name,
                      r.risk,
                      r.planned,
                      r.done,
                      r.late,
                      r.checked,
                      r.again,
                    ]),
                  ]),
                )
              }
            >
              Download for a spreadsheet
            </Button>
          </div>
        )}
      </section>
      <section className="card stack">
        <header>
          <h2>Medical waste for the yearly report</h2>
          <Field
            name="year"
            label="Year"
            value={year}
            onChange={(e) => {
              pick(Number(e.target.value));
              show();
            }}
            options={[0, 1, 2, 3, 4, 5].map(
              (n) => Number(today.slice(0, 4)) - n,
            )}
          />
        </header>
        <p>
          Form IV of the 2016 rules asks for these weights by 30 June, for the
          year before. This page gives the figures only. You fill in and send
          the form.
        </p>
        {totals ? (
          <YearTable data={totals} />
        ) : (
          <div>
            <Button
              onClick={() => {
                fail("");
                ask("waste-year", { facility, year })
                  .then(show)
                  .catch((e) => fail(e.message));
              }}
            >
              Show the weights
            </Button>
          </div>
        )}
      </section>
    </>
  );
}
