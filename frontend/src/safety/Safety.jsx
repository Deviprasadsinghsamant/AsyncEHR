import { useEffect, useRef, useState } from "react";
import { takeTarget } from "../actions/target";
import { choices, useCommands } from "../operations/client";
import { errorBox, Pages } from "../operations/Parts";
import { StaffShell } from "../shared/ClinicShell";
import { Button, Empty, Field, Modal, Tabs } from "../shared/UI";
import { dateText } from "../shared/api";
import { Entry } from "./Entry";
import { ReportForm } from "./Reports";
import { readSafety } from "./client";
import "../operations/operations.css";
import "../transfers/transfers.css";
import { ImplantRegister } from "./Implants";
import "../clinical/library.css";
import "./safety.css";

export const lists = {
  legal: {
    tab: "Police cases",
    title: "Open police cases",
    add: "Open a police case",
    empty: "No open police cases.",
  },
  incident: {
    tab: "Incidents",
    title: "Incidents to review",
    add: "Report an incident",
    empty: "No incidents waiting.",
  },
  disease: {
    tab: "Disease reports",
    title: "Reports to send to the health department",
    add: "Report a disease",
    empty: "No reports waiting.",
  },
  implants: { tab: "Implants" },
  feedback: {
    tab: "Patient feedback",
    title: "Feedback to answer",
    add: "Record feedback",
    empty: "No feedback waiting.",
  },
};

function Row({ r, open }) {
  return (
    <article className="task">
      <div>
        <b>
          {r.label || r.category}
          {r.rating ? ` · ${r.rating} of 5` : ""}
        </b>
        <small className="status">
          {[r.type, r.status, r.certainty, r.ownerName]
            .filter(Boolean)
            .join(" · ")}
        </small>
        <small>
          {[r.label && r.category, r.number, dateText(r.at)]
            .filter(Boolean)
            .join(" · ")}
        </small>
      </div>
      <Button primary={r.urgent} onClick={() => open(r.id)}>
        Open
      </Button>
    </article>
  );
}

function Scores({ rows }) {
  if (!rows?.length) return null;
  return (
    <div className="scoreRow">
      {rows.map((r) => (
        <div key={r.month}>
          <small>
            {new Date(r.month + "-15").toLocaleDateString("en-IN", {
              month: "long",
              year: "numeric",
            })}
          </small>
          <strong>{r.average ? r.average + " of 5" : "No ratings"}</strong>
          <small>
            {r.received} received · {r.complaints} complaints
          </small>
        </div>
      ))}
    </div>
  );
}

function Weeks({ rows }) {
  const [n, choose] = useState(0);
  if (!rows) return null;
  const week = rows[n];
  return (
    <details>
      <summary>Weekly count for the health department</summary>
      <div className="stack">
        <Field
          name="week"
          label="Week"
          options={rows.map((w, i) => ({
            value: i,
            label: `${dateText(w.start)} to ${dateText(w.end)}`,
          }))}
          value={n}
          onChange={(e) => choose(Number(e.target.value))}
        />
        {week.rows.length ? (
          <div className="weekTable">
            <table>
              <thead>
                <tr>
                  <th scope="col">Disease</th>
                  <th scope="col">New cases</th>
                  <th scope="col">Confirmed</th>
                </tr>
              </thead>
              <tbody>
                {week.rows.map((r) => (
                  <tr key={r.name}>
                    <th scope="row">{r.name}</th>
                    <td>{r.cases}</td>
                    <td>{r.confirmed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No listed diseases were signed in this week.</p>
        )}
        <small>
          Counts diagnoses added to signed visits and discharges. A patient is
          counted once in 30 days for the same disease. Ask your district
          surveillance office which diseases your state adds and how to send
          them. Tuberculosis is reported on Ni-kshay.
        </small>
      </div>
    </details>
  );
}

function List({ facility, kind, open, version }) {
  const [data, set] = useState(),
    [past, setPast] = useState(),
    [error, fail] = useState("");
  const seq = useRef(0);
  async function load() {
    const n = ++seq.current;
    fail("");
    try {
      const rows = await readSafety("list", { facility, kind });
      if (n === seq.current) set(rows);
    } catch (e) {
      if (n === seq.current) fail(e.message);
    }
  }
  async function history(page = -1) {
    try {
      setPast(await readSafety("history", { facility, kind, page }));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load();
    if (past) history(past.page);
    return () => {
      seq.current++;
    };
  }, [version]);
  return (
    <section className="card stack">
      <h2>{lists[kind].title}</h2>
      {errorBox(error)}
      {!data && !error && <p role="status">Loading…</p>}
      <Scores rows={data?.scores} />
      <Weeks rows={data?.weeks} />
      {data?.items.length === 0 && <Empty>{lists[kind].empty}</Empty>}
      {data?.items.map((r) => (
        <Row key={r.id} r={r} open={open} />
      ))}
      {past ? (
        <>
          <h3>All entries</h3>
          {past.items.map((r) => (
            <Row key={r.id} r={r} open={open} />
          ))}
          <Pages list={past} load={history} />
        </>
      ) : (
        data && <Button onClick={() => history()}>Show all entries</Button>
      )}
    </section>
  );
}

function Facility({ facility, home, target }) {
  const { post } = useCommands(facility, "v2/safety");
  const manager = home.managed.includes(facility);
  const readable = Object.keys(lists).filter(
    (k) =>
      manager ||
      (k === "legal" && home.care) ||
      (["disease", "implants"].includes(k) && home.clinician),
  );
  const reportable = Object.keys(lists).filter(
    (k) =>
      lists[k].add &&
      (k === "disease"
        ? home.clinician
        : k !== "legal" || home.care || manager),
  );
  const [kind, change] = useState(readable[0]),
    [form, start] = useState(""),
    [selected, select] = useState(target || ""),
    [sent, note] = useState(""),
    [version, bump] = useState(0);
  return (
    <>
      <div className="row">
        {readable.length > 1 && (
          <Tabs
            choices={readable.map((k) => lists[k].tab)}
            value={lists[kind].tab}
            change={(name) =>
              change(readable.find((k) => lists[k].tab === name))
            }
          />
        )}
        <div className="chips">
          {reportable.map((k) => (
            <Button
              key={k}
              icon="plus"
              primary={k === (kind || "incident")}
              onClick={() => {
                note("");
                start(k);
              }}
            >
              {lists[k].add}
            </Button>
          ))}
        </div>
      </div>
      {sent && (
        <p className="notice" role="status">
          {sent}
        </p>
      )}
      {kind === "implants" ? (
        <ImplantRegister {...{ facility, home }} />
      ) : kind ? (
        <List
          key={kind}
          {...{ facility, kind, version }}
          open={(id) => select(id)}
        />
      ) : (
        <section className="card stack">
          <h2>Tell us what went wrong</h2>
          <p>
            Report a fall, a wrong dose or anything unsafe, even if nobody was
            hurt. Your manager reviews every report.
          </p>
        </section>
      )}
      {form && (
        <Modal
          title={lists[form].add}
          close={() => start("")}
          className="letterDialog"
        >
          <ReportForm
            kind={form}
            {...{ home, facility }}
            submit={async (d) => {
              const r = await post("report", { ...d, kind: form });
              start("");
              bump((n) => n + 1);
              note(`Saved as ${r.number}.`);
              if (["legal", "disease"].includes(form)) {
                change(form);
                select(r.id);
              }
            }}
          />
        </Modal>
      )}
      {selected && (
        <Entry
          key={selected}
          id={selected}
          {...{ facility, home, post }}
          close={() => select("")}
          changed={() => bump((n) => n + 1)}
        />
      )}
    </>
  );
}

export default function Safety() {
  const [target] = useState(takeTarget);
  const [home, set] = useState(),
    [site, select] = useState(""),
    [error, fail] = useState("");
  useEffect(() => {
    readSafety("home")
      .then((h) => {
        set(h);
        select(
          Object.hasOwn(h.sites, target.context)
            ? target.context
            : h.managed[0] || Object.keys(h.sites)[0] || "",
        );
      })
      .catch((e) => fail(e.message));
  }, []);
  return (
    <StaffShell workspace="Safety & feedback" data={home}>
      <main className="nursePage stack ops">
        <div className="pageHeading">
          <h1>Safety & feedback</h1>
          {home && Object.keys(home.sites).length > 1 && (
            <Field
              name="facility"
              label="Facility"
              options={choices(home.sites)}
              value={site}
              onChange={(e) => select(e.target.value)}
            />
          )}
        </div>
        {errorBox(error)}
        {!home && !error && <p role="status">Loading…</p>}
        {site && (
          <Facility
            key={site}
            facility={site}
            home={home}
            target={target.kind === "safety" ? target.id : ""}
          />
        )}
      </main>
    </StaffShell>
  );
}
