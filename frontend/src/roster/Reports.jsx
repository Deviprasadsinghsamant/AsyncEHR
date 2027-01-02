import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { csv } from "../pharmacy/bill";
import { download, until } from "../pharmacy/client";
import { PrintDialog } from "../pharmacy/Sheets";
import { Button, Empty, Field } from "../shared/UI";
import { dateText } from "../shared/api";
import { ask } from "./client";
import { decimal, hours } from "./model";

const columns = (kinds) => [
  ["Name", (r) => r.name],
  ["Staff number", (r) => r.code],
  ["Team", (r) => r.teamName],
  ["Planned days", (r) => r.planned],
  ["Planned hours", (r) => decimal(r.plannedMinutes)],
  ["Days present", (r) => r.present],
  ["Hours worked", (r) => decimal(r.worked)],
  ["Hours over the daily limit", (r) => decimal(r.over)],
  ["Late", (r) => r.late],
  ["Minutes late", (r) => r.lateMinutes],
  ["Left early", (r) => r.early],
  ["Absent", (r) => r.absent],
  ["Not recorded", (r) => r.missing],
  ["No sign-out", (r) => r.open],
  ["Nights", (r) => r.nights],
  ["On-call duties", (r) => r.calls],
  ["Days off", (r) => r.off],
  ["Extra duties", (r) => r.extra],
  ["Worked on a holiday", (r) => r.holiday],
  ...kinds.map((k) => [
    k.name + (k.paid ? "" : " (unpaid)"),
    (r) => r.leave[k.id] || 0,
  ]),
];
const brief = (kinds) => [
  ["Days", (r) => `${r.present} of ${r.planned}`],
  ["Hours", (r) => hours(r.worked)],
  ["Over limit", (r) => (r.over ? hours(r.over) : "–")],
  ["Late", (r) => r.late || "–"],
  ["Absent", (r) => r.absent || "–"],
  ["Not recorded", (r) => r.missing + r.open || "–"],
  ["Nights", (r) => r.nights || "–"],
  [
    "Leave",
    (r) =>
      kinds
        .filter((k) => r.leave[k.id])
        .map((k) => `${k.name} ${r.leave[k.id]}`)
        .join(", ") || "–",
  ],
];

function Register({ data }) {
  const cells = brief(data.kinds);
  return (
    <div
      className="tableScroll billScroll"
      tabIndex={0}
      role="region"
      aria-label="Attendance and hours"
    >
      <table className="houseTable">
        <thead>
          <tr>
            <th scope="col">Name</th>
            {cells.map(([h]) => (
              <th scope="col" key={h}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.id}>
              <th scope="row">
                {r.name}
                <small>{r.teamName}</small>
              </th>
              {cells.map(([h, get]) => (
                <td key={h}>{get(r)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Reports({ desk, name }) {
  const { facility, today } = desk;
  const [month, choose] = useState(today.slice(0, 7)),
    [data, set] = useState(),
    [paper, print] = useState(false),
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
  const all = data && columns(data.kinds);
  const sum = (k) => data.rows.reduce((n, r) => n + r[k], 0);
  return (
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
      {errorBox(error)}
      {!data && !error && <p role="status">Loading…</p>}
      {data && !data.rows.length && (
        <Empty>No duties or attendance in this month.</Empty>
      )}
      {data?.rows.length > 0 && (
        <>
          <div className="totals">
            <div>
              <small>Hours worked</small>
              <b>{hours(sum("worked"))}</b>
              <small>{hours(sum("plannedMinutes"))} planned</small>
            </div>
            <div>
              <small>Over the daily limit</small>
              <b>{hours(sum("over"))}</b>
            </div>
            <div>
              <small>Times late</small>
              <b>{sum("late")}</b>
            </div>
            <div>
              <small>Absent days</small>
              <b>{sum("absent")}</b>
            </div>
          </div>
          {sum("missing") + sum("open") > 0 && (
            <p className="attention spec">
              {sum("missing") + sum("open")} finished shifts have no entry or no
              end. Complete them under Attendance before you use these numbers
              for pay.
            </p>
          )}
          <Register data={data} />
          <small>
            Up to {dateText(data.through)}. Hours over the limit are those above{" "}
            {hours(data.limit)} in one day. Planned breaks are taken off.
          </small>
          <div className="chips">
            <Button
              onClick={() =>
                download(
                  `attendance-${data.month}.csv`,
                  csv([
                    all.map(([h]) => h),
                    ...data.rows.map((r) => all.map(([, get]) => get(r))),
                  ]),
                )
              }
            >
              Download for a spreadsheet
            </Button>
            <Button onClick={() => print(true)}>Print</Button>
          </div>
        </>
      )}
      {paper && (
        <PrintDialog title="Attendance register" close={() => print(false)}>
          <article className="invoiceSheet rosterSheet">
            <header>
              <div>
                <h2>{name}</h2>
                <p>Attendance and hours, {until(month + "-15")}</p>
              </div>
              <p>Up to {dateText(data.through)}</p>
            </header>
            <Register data={data} />
          </article>
        </PrintDialog>
      )}
    </section>
  );
}
