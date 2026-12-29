import { useState, useRef, useEffect } from "react";
import { act, clock, money, dateText } from "../shared/api";
import { Field, Button } from "../shared/UI";
import { Icon } from "../shared/Icon";
import { presets, shift } from "./dates";
import {
  types,
  matches,
  remember,
  readHistory,
  saveHistory,
  requestFor,
  restore,
} from "./reports";
import "./dashboard.css";

function Picker({ today, selection, select, load, busy }) {
  const { kind, preset, start, end } = selection;
  const custom = preset.startsWith("Custom");
  const range = preset === "Custom range";
  const update = (e) =>
    select({ ...selection, [e.target.name]: e.target.value });
  return (
    <form className="card kpiPicker" onSubmit={load}>
      <Field
        label="Data type"
        name="kind"
        disabled={busy}
        options={[
          { value: "", label: "Select data type" },
          ...Object.entries(types).map(([value, label]) => ({ value, label })),
        ]}
        value={kind}
        onChange={update}
      />
      <Field
        label="Reporting period"
        name="preset"
        disabled={busy}
        options={[{ value: "", label: "Select dates" }, ...presets]}
        value={preset}
        onChange={update}
      />
      {custom && (
        <>
          <Field
            label={range ? "From" : "Date"}
            name="start"
            disabled={busy}
            type="date"
            max={today}
            value={start}
            onChange={update}
          />
          {range && (
            <Field
              name="end"
              type="date"
              label="Through"
              disabled={busy}
              value={end}
              onChange={update}
              min={start}
              max={
                start && start < shift(today, -91) ? shift(start, 91) : today
              }
            />
          )}
        </>
      )}
      <Button
        primary
        type="submit"
        disabled={busy || !requestFor(today, selection)}
      >
        {busy ? "Fetching…" : "Fetch data"}
      </Button>
      {range && <small>Up to 92 days</small>}
    </form>
  );
}

function Metric({ label, value, note, icon }) {
  return (
    <article className="card kpiMetric">
      <header>
        <span>{label}</span>
        <Icon name={icon} />
      </header>
      <strong>{value}</strong>
      <small>{note}</small>
    </article>
  );
}
function Breakdown({ title, rows, note }) {
  return (
    <section className="card kpiStats">
      <h2>{title}</h2>
      {rows.map(([label, value]) => (
        <div key={label}>
          <span>{label}</span>
          <strong>{value ?? 0}</strong>
        </div>
      ))}
      <small>{note}</small>
    </section>
  );
}
function Trend({ data }) {
  const single = data.series.length === 1;
  const finance = data.kind === "finance",
    appointments = data.kind === "appointments",
    overview = data.kind === "overview";
  const [metric, set] = useState(
    finance ? "net" : appointments ? "appointments" : "visits",
  );
  const [focus, inspect] = useState(null);
  const options = [
    { value: "visits", label: "Visits" },
    { value: "completed", label: "Completed" },
    ...(overview
      ? [
          { value: "net", label: "Net collections" },
          { value: "appointments", label: "Appointments" },
        ]
      : []),
  ];
  const points = single
    ? data.hours.map((value, i) => ({
        label: clock(String(i).padStart(2, "0") + ":00"),
        value,
      }))
    : data.series.map((x) => ({ label: dateText(x.day), value: x[metric] }));
  const min = Math.min(0, ...points.map((x) => x.value)),
    max = Math.max(0, ...points.map((x) => x.value));
  const peak = points.findIndex((x) => x.value === max);
  const active = focus ?? (peak >= 0 ? peak : 0);
  const fmt = (x) => (metric === "net" ? money(x) : x + "");
  const y = (n) => 136 - (120 * (n - min)) / (max - min || 1);
  const w = 660 / points.length;
  const zero = y(0);
  const label = single
    ? finance
      ? "Collections by hour"
      : appointments
        ? "Bookings by hour"
        : "Arrivals by hour"
    : finance
      ? "Daily net collections"
      : appointments
        ? "Daily bookings"
        : "Daily trend";
  const ticks = single ? [0, 6, 12, 18, 23] : [0, points.length - 1];
  return (
    <section className="card kpiTrend">
      <header>
        <h2>{label}</h2>
        {!single && !finance && !appointments && (
          <Field
            label="Metric"
            options={options}
            value={metric}
            onChange={(e) => {
              set(e.target.value);
              inspect(null);
            }}
          />
        )}
      </header>
      <div aria-live="polite">
        <small>
          {points[active].label}
          {single ? " IST" : ""}
        </small>
        <strong>
          {fmt(points[active].value)}
          {single && !finance ? (appointments ? " bookings" : " visits") : ""}
        </strong>
      </div>
      <svg
        viewBox="0 0 660 150"
        role="img"
        aria-label={label}
        preserveAspectRatio="none"
      >
        {[16, 56, 96, 136, zero].map((v, i) => (
          <line
            key={i}
            x1="0"
            x2="660"
            y1={v}
            y2={v}
            stroke={i === 4 ? "#bdc1da" : "#e9eaf4"}
          />
        ))}
        {points.map((pt, i) => (
          <g
            key={i}
            onPointerEnter={() => inspect(i)}
            onClick={() => inspect(i)}
          >
            <rect
              x={i * w + w * 0.13}
              y={Math.min(zero, y(pt.value))}
              width={w * 0.74}
              height={Math.max(1.5, Math.abs(zero - y(pt.value)))}
              fill={
                pt.value < 0 ? "#c26142" : i === active ? "#008370" : "#7aced0"
              }
              rx={Math.min(4, w / 5)}
            />
            <rect x={i * w} y="0" width={w} height="150" fill="transparent">
              <title>{pt.label + " · " + fmt(pt.value)}</title>
            </rect>
          </g>
        ))}
      </svg>
      <footer>
        {ticks.map((i) => (
          <small key={i}>
            {single ? String(i).padStart(2, "0") + "h" : points[i].label}
          </small>
        ))}
      </footer>
      <input
        aria-label="Explore chart values"
        aria-valuetext={points[active].label + " " + fmt(points[active].value)}
        type="range"
        min="0"
        max={points.length - 1}
        value={active}
        onChange={(e) => inspect(+e.target.value)}
      />
    </section>
  );
}

function Results({ data }) {
  const t = data.totals,
    a = data.activity;
  const average = (v, n) => (n ? Math.round(v / n) + " min" : "—");
  const rate = (v, n) => (n ? Math.round((100 * (v || 0)) / n) + "%" : "—");
  const visits = t.visits || 0;
  const attended = (t.attended || 0) + (t.unconfirmed || 0);
  const overview = data.kind === "overview",
    flow = data.kind === "flow",
    finance = data.kind === "finance",
    appointments = data.kind === "appointments",
    clinical = data.kind === "clinical";
  const panels = {
    overview: [
      [
        "Net collections",
        money(t.net),
        t.payments +
          (t.payments === 1 ? " payment" : " payments") +
          " · " +
          money(t.refunded) +
          " refunded",
        "pulse",
      ],
      [
        "Visits",
        visits,
        (t.walkins || 0) +
          " walk-ins · " +
          (visits - (t.walkins || 0)) +
          " booked",
        "queue",
      ],
      [
        "Completed",
        t.completed || 0,
        visits
          ? rate(t.completed, visits) + " of visits"
          : "No visits in this period",
        "done",
      ],
      [
        "Average wait",
        average(t.waitMinutes, t.waitSamples),
        "Based on " + (t.waitSamples || 0) + " timed visits",
        "clock",
      ],
    ],
    finance: [
      ["Net collections", money(t.net), "After refunds", "pulse"],
      ["Net billed", money(t.netBilled), "After credits", "history"],
      ["Payments", t.payments, "Receipts issued", "done"],
      ["Invoices", t.invoices, "Invoices raised", "history"],
    ],
    appointments: [
      ["Bookings", t.appointments || 0, "Including cancellations", "calendar"],
      ["Attended", t.attended || 0, "Checked in or seen", "done"],
      [
        "Attendance",
        rate(t.attended, attended),
        "Of elapsed bookings",
        "pulse",
      ],
      ["Cancelled", t.cancelled || 0, "By appointment date", "history"],
    ],
    clinical: [
      ["Consultations", a.signed || 0, "Signed records", "done"],
      ["Plans signed", a.signedPlans || 0, "Treatment plans", "history"],
      ["Sittings done", a.sittings || 0, "Completion events", "calendar"],
      [
        "Avg. visit duration",
        average(t.chairMinutes, t.chairSamples),
        "Timed visits",
        "clock",
      ],
    ],
  };
  panels.flow = [
    ...panels.overview.slice(1),
    ["Left early", t.left || 0, "Before completion", "history"],
  ];
  return (
    <div className="stack">
      <header>
        <div>
          <small>{types[data.kind]}</small>
          <h2>
            {dateText(data.start)}
            {data.start !== data.end ? " – " + dateText(data.end) : ""}
          </h2>
        </div>
        <span className="kpiStamp">
          <Icon name="clock" />
          Last updated - {clock(data.asOf)} IST · {dateText(data.asOf)}
        </span>
      </header>
      <div className="kpiCards">
        {panels[data.kind].map(([label, value, note, icon]) => (
          <Metric key={label} {...{ label, value, note, icon }} />
        ))}
      </div>
      <div className="kpiGrid">
        <Trend data={data} />
        {(overview || flow) && (
          <section className="card kpiFlow">
            <h2>Patient flow</h2>
            {[
              ["Waiting or called", t.waiting],
              ["In consultation", t.inCare],
              ["Completed", t.completed],
              ["Left early", t.left],
            ].map(([name, n]) => (
              <div key={name}>
                <header>
                  <span>{name}</span>
                  <strong>{n || 0}</strong>
                </header>
                <progress aria-label={name} max={visits || 1} value={n || 0} />
              </div>
            ))}
          </section>
        )}

        <div className={overview ? "kpiDetails" : "kpiSingle"}>
          {(overview || finance) && (
            <Breakdown
              title="Financial activity"
              rows={[
                ["Gross collections", money(t.captured)],
                ["Refunds", money(t.refunded)],
                ["Net cash", money(t.cash)],
                ["Other methods, net", money(t.net - t.cash)],
                ["Invoiced", money(t.billed)],
                ["Credits", money(t.credits)],
                ["Net billed", money(t.netBilled)],
                [
                  "Average payment",
                  t.payments ? money(Math.round(t.captured / t.payments)) : "—",
                ],
              ]}
              note="Payments may settle earlier invoices. Net collections exclude refunds."
            />
          )}
          {(overview || appointments) && (
            <Breakdown
              title="Appointments"
              rows={[
                ["Total bookings", t.appointments],
                ["Checked in or seen", t.attended],
                ["Upcoming", t.upcoming],
                ["Past, no check-in", t.unconfirmed],
                ["Cancelled", t.cancelled],
                ["Moved at least once", t.rescheduled],
                ["Attendance", rate(t.attended, attended)],
                ["Time booked", (t.bookedMinutes || 0) + " min"],
              ]}
              note="By current appointment date. Attendance excludes cancellations and upcoming slots."
            />
          )}
          {(overview || clinical) && (
            <Breakdown
              title="Clinical activity"
              rows={[
                ["Priority visits", t.priority],
                ["Escalations", t.urgent],
                [
                  "Avg. visit duration",
                  average(t.chairMinutes, t.chairSamples),
                ],
                ["Signed consultations", a.signed],
                ["Plans signed", a.signedPlans],
                ["Plan quotes issued", a.planQuotes],
                ["Sittings completed", a.sittings],
                ["Sittings reopened", a.reopened],
              ]}
              note="Signing, quoting and sitting counts start with this release. Reopening a sitting is counted separately."
            />
          )}
        </div>
      </div>
      <details className="card">
        <summary>How these numbers are calculated</summary>
        <p>
          All dates use India Standard Time. Each visit counts once, including
          return visits by the same person. Open visits use arrival day and
          closed visits use closure day. Wait runs from arrival to consultation
          start. Visit duration uses completed visits with a recorded start and
          finish. Single-day charts use the hour of arrival, appointment or
          payment for the selected report. Money is counted on the day each
          transaction was posted.
        </p>
      </details>
    </div>
  );
}
export function Dashboard({ today, session }) {
  const [history, save] = useState(() => readHistory(session));
  const [selection, select] = useState(() => restore(today, history[0]));
  const [busy, loading] = useState(false);
  const [error, fail] = useState("");
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const query = requestFor(today, selection);
  const data = history.find((item) => matches(item.data, query))?.data;
  async function load(e) {
    e.preventDefault();
    if (!query || busy) return;
    loading(true);
    fail("");
    try {
      const report = await act("kpis", query);
      if (!mounted.current) return;
      const updated = remember(history, report, selection.preset);
      saveHistory(session, updated);
      save(updated);
    } catch (e) {
      fail(e.message);
    } finally {
      loading(false);
    }
  }
  function change(next) {
    fail("");
    select(next);
    const query = requestFor(today, next);
    const saved = history.find((item) => matches(item.data, query));
    if (saved) saveHistory(session, remember(history, saved.data, next.preset));
  }
  return (
    <div className="stack kpi">
      <Picker
        today={today}
        selection={selection}
        select={change}
        load={load}
        busy={busy}
      />
      {history.length > 1 && (
        <details className="kpiRecent">
          <summary>Recent reports ({history.length})</summary>
          <div className="row">
            {history.map((item, i) => (
              <Button
                key={i}
                disabled={busy}
                onClick={() => change(restore(today, item))}
              >
                {types[item.data.kind]} · {dateText(item.data.start)}
                {item.data.end !== item.data.start
                  ? " – " + dateText(item.data.end)
                  : ""}
              </Button>
            ))}
          </div>
        </details>
      )}
      {error && (
        <div role="alert" className="error">
          {error}
        </div>
      )}
      {data ? (
        <Results
          key={data.kind + data.start + data.end + data.asOf}
          data={data}
        />
      ) : (
        <section className="card kpiBlank" role="status">
          <Icon name="pulse" />
          <h2>{busy ? "Fetching data…" : "Build a clinic report"}</h2>
          <p>
            {busy
              ? "Reading the selected period."
              : "Choose a data type and reporting period, then select Fetch data. Previous reports stay available in this tab until sign-out."}
          </p>
        </section>
      )}
    </div>
  );
}
