import { useEffect, useRef, useState } from "react";
import { takeTarget } from "../actions/target";
import { Document } from "../clinical/Document";
import { StaffShell } from "../shared/ClinicShell";
import { Button, Empty, Field, Modal, Tabs } from "../shared/UI";
import { api, clock, dateText, uuid } from "../shared/api";
import { choices, useCommands } from "../operations/client";
import { errorBox, Pages } from "../operations/Parts";
import { Detail } from "./Detail";
import { Incoming, Outgoing } from "./Letters";
import { Links } from "./Links";
import "../operations/operations.css";
import "./transfers.css";

export const readTransfers = (action, data = {}) =>
  api("v2/transfers/read", { action, data, request_id: uuid() });

function Row({ r, open }) {
  return (
    <article className="task">
      <div>
        <b>
          {r.label} · {r.need}
        </b>
        <small className="status">
          {r.urgency !== "Routine" && r.urgency + " · "}
          {r.kind} · {r.attention || r.status}
        </small>
        <small>
          {r.direction === "In" ? "From " : "To "}
          {r.hospital} · {r.number}
          {r.expected
            ? " · Expected " +
              dateText(r.expected + ":00+05:30") +
              ", " +
              clock(r.expected + ":00+05:30")
            : " · " + dateText(r.created)}
        </small>
      </div>
      <Button
        primary={r.urgency === "Emergency" && r.status === "Requested"}
        onClick={() => open(r.id)}
      >
        Open
      </Button>
    </article>
  );
}

function Facility({ facility, home, target }) {
  const { post } = useCommands(facility, "v2/transfers");
  const [list, set] = useState(),
    [past, setPast] = useState(),
    [options, setOptions] = useState(),
    [tab, change] = useState("Open"),
    [error, fail] = useState(""),
    [form, start] = useState(
      ["letter", "stay"].includes(target?.kind) ? "out" : "",
    ),
    [selected, select] = useState(target?.kind === "transfer" ? target.id : ""),
    [doc, show] = useState();
  const seq = useRef(0);
  async function load() {
    const n = ++seq.current;
    fail("");
    try {
      const [rows, choicesHere] = await Promise.all([
        readTransfers("list", { facility }),
        readTransfers("options", { facility }),
      ]);
      if (n !== seq.current) return;
      set(rows);
      setOptions(choicesHere);
    } catch (e) {
      if (n === seq.current) fail(e.message);
    }
  }
  async function history(page = -1) {
    try {
      setPast(await readTransfers("history", { facility, page }));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load();
    return () => {
      seq.current++;
    };
  }, []);
  const groups = [
    ["Coming here", "In"],
    ["Going to another hospital", "Out"],
  ];
  const source =
    target?.kind === "stay"
      ? { stay: target.id }
      : target?.kind === "letter"
        ? { encounter: target.id }
        : null;
  return (
    <>
      <div className="row">
        <Tabs
          choices={["Open", "Past", list?.manage && "Linked hospitals"]}
          value={tab}
          change={(next) => {
            change(next);
            if (next === "Past") history();
          }}
        />
        <div className="chips">
          <Button icon="plus" onClick={() => start("in")}>
            Patient coming here
          </Button>
          {list?.clinician && (
            <Button primary icon="arrow" onClick={() => start("out")}>
              Refer or transfer
            </Button>
          )}
          <Button icon="refresh" aria-label="Refresh" onClick={load} />
        </div>
      </div>
      {errorBox(error)}
      {!list && !error && <p role="status">Loading transfers…</p>}
      {list &&
        tab === "Open" &&
        groups.map(([title, direction]) => {
          const rows = list.items.filter((r) => r.direction === direction);
          return (
            <section className="card stack" key={direction}>
              <h2>{title}</h2>
              {!rows.length && <Empty>None open.</Empty>}
              {rows.map((r) => (
                <Row key={r.id} r={r} open={select} />
              ))}
            </section>
          );
        })}
      {tab === "Past" && (
        <section className="card stack">
          <h2>All transfers</h2>
          {past?.items.length === 0 && <Empty>None yet.</Empty>}
          {past?.items.map((r) => (
            <Row key={r.id} r={r} open={select} />
          ))}
          <Pages list={past} load={history} />
        </section>
      )}
      {tab === "Linked hospitals" && <Links facility={facility} post={post} />}
      {form && options && (
        <Modal
          title={form === "in" ? "Patient coming here" : "Refer or transfer"}
          close={() => start("")}
          className="letterDialog"
        >
          {form === "in" ? (
            <Incoming
              options={options}
              post={post}
              done={async (r) => {
                start("");
                await load();
                select(r.id);
              }}
            />
          ) : (
            <Outgoing
              facility={facility}
              options={options}
              source={source}
              dentist={home.staff.role === "Dentist"}
              post={post}
              done={async (r) => {
                start("");
                await load();
                select(r.id);
              }}
            />
          )}
        </Modal>
      )}
      {selected && options && !doc && (
        <Detail
          key={selected}
          id={selected}
          {...{ facility, home, options, post, show }}
          close={() => select("")}
          changed={load}
        />
      )}
      {doc && <Document doc={doc} close={() => show(null)} />}
    </>
  );
}

export default function Transfers() {
  const [target] = useState(takeTarget);
  const [home, set] = useState(),
    [site, select] = useState(""),
    [error, fail] = useState("");
  useEffect(() => {
    readTransfers("home")
      .then((h) => {
        set(h);
        select(
          Object.hasOwn(h.sites, target.context)
            ? target.context
            : Object.keys(h.sites)[0] || "",
        );
      })
      .catch((e) => fail(e.message));
  }, []);
  const works = ["Reception", "Dentist", "Doctor"].includes(home?.staff.role);
  return (
    <StaffShell workspace="Referrals & transfers" data={home}>
      <main className="nursePage stack ops">
        <div className="pageHeading">
          <h1>Referrals & transfers</h1>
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
        {site &&
          (works ? (
            <Facility
              key={site}
              facility={site}
              home={home}
              target={target.kind ? target : null}
            />
          ) : (
            <Managed key={site} facility={site} />
          ))}
      </main>
    </StaffShell>
  );
}
function Managed({ facility }) {
  const { post } = useCommands(facility, "v2/transfers");
  return <Links facility={facility} post={post} />;
}
