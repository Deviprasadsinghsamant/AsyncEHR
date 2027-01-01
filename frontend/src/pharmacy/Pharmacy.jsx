import { useEffect, useState } from "react";
import { takeTarget } from "../actions/target";
import { choices, useCommands } from "../operations/client";
import { errorBox } from "../operations/Parts";
import { StaffShell } from "../shared/ClinicShell";
import { Button, Empty, Field, Form, Modal, Tabs } from "../shared/UI";
import { dateText } from "../shared/api";
import WardOrders from "../wards/Pharmacy";
import { Bills } from "./Bills";
import { Buying } from "./Buying";
import { ask, exact } from "./client";
import { Counter } from "./Counter";
import { Reports } from "./Reports";
import { Settings } from "./Settings";
import { Stock } from "./Stock";
import "../operations/operations.css";
import "../transfers/transfers.css";
import "./pharmacy.css";

const WARDS = "Ward orders";

function Differences({ rows, post, refresh }) {
  const [shift, choose] = useState();
  return (
    <section className="card stack">
      <h2>Tills that did not match</h2>
      {rows.map((x) => (
        <article className="task" key={x.id}>
          <div>
            <b>
              {x.till} · {exact(Math.abs(x.variance))}{" "}
              {x.variance < 0 ? "short" : "over"}
            </b>
            <small>
              {[dateText(x.day), x.name, x.reason].filter(Boolean).join(" · ")}
            </small>
          </div>
          <Button
            aria-label={`Approve ${x.till} of ${dateText(x.day)}`}
            onClick={() => choose(x)}
          >
            Review
          </Button>
        </article>
      ))}
      {shift && (
        <Modal title="Approve the difference" close={() => choose()}>
          <Form
            label="Approve difference"
            submit={async (d) => {
              await post("approve-till", {
                shift: shift.id,
                version: shift.version,
                reason: d.reason,
              });
              choose();
              await refresh();
            }}
          >
            <p>
              Expected {exact(shift.expected)}, counted {exact(shift.counted)}.
              {shift.reason && " Reason given: " + shift.reason}
            </p>
            <Field name="reason" label="What you found" maxLength={300} />
          </Form>
        </Modal>
      )}
    </section>
  );
}

function Shop({ facility, home, tab, target, loaded }) {
  const [desk, set] = useState(),
    [items, keep] = useState(),
    [error, fail] = useState("");
  const commands = useCommands(facility, "v2/pharmacy");
  const shelves = async () => keep((await ask("shelves", { facility })).items);
  async function refresh() {
    const d = { ...(await ask("desk", { facility })), facility };
    set(d);
    loaded(d);
    return d;
  }
  async function load() {
    fail("");
    try {
      const d = await refresh();
      if (d.ready) await shelves();
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    load();
  }, [facility]);
  async function post(action, d) {
    try {
      const result = await commands.post(action, d);
      if (result.items?.length)
        keep((old) => {
          const all = new Map((old || []).map((x) => [x.id, x]));
          for (const x of result.items) all.set(x.id, x);
          return [...all.values()];
        });
      return result;
    } catch (e) {
      // Someone else may have sold the same stock a moment ago.
      if (items) shelves().catch(() => {});
      throw e;
    }
  }
  if (!desk) return errorBox(error) || <p role="status">Loading…</p>;
  const shared = { desk, items, post, refresh };
  if (tab === "Settings") return <Settings {...shared} key={desk.ready} />;
  if (!desk.ready)
    return (
      <Empty>
        {desk.rights.includes("settings")
          ? "Fill in the pharmacy settings to start."
          : "A facility manager must fill in the pharmacy settings first."}
      </Empty>
    );
  if (!items) return errorBox(error) || <p role="status">Loading…</p>;
  return (
    <div className="stack">
      {errorBox(error)}
      {desk.differences.length > 0 && (
        <Differences rows={desk.differences} {...{ post, refresh }} />
      )}
      {tab === "Counter" && <Counter {...shared} />}
      {tab === "Bills" && <Bills {...shared} />}
      {tab === "Stock" && <Stock {...shared} />}
      {tab === "Buying" && (
        <Buying
          {...shared}
          me={home.staff.id}
          target={Object.hasOwn(home.sites, target) ? "" : target}
        />
      )}
      {tab === "Reports" && <Reports {...shared} />}
    </div>
  );
}

export default function Pharmacy() {
  const [target] = useState(takeTarget);
  const [home, set] = useState(),
    [site, select] = useState(""),
    [desk, know] = useState(),
    [tab, change] = useState(""),
    [error, fail] = useState("");
  const counter = target.kind === "counter";
  useEffect(() => {
    ask("home")
      .then((h) => {
        set(h);
        const known = Object.keys(h.sites);
        const first = [target.context, target.id].find((x) =>
          known.includes(x),
        );
        select(first || known[0] || "");
        if (target.kind === "pharmacy" || !known.length) change(WARDS);
      })
      .catch((e) => fail(e.message));
  }, []);
  const wards = home?.hasWards && home.staff.role === "Pharmacist";
  const rights = desk?.rights || [];
  const tabs = [
    desk?.ready && rights.includes("counter") && "Counter",
    desk?.ready && "Bills",
    desk?.ready && "Stock",
    desk?.ready && "Buying",
    desk?.ready && "Reports",
    rights.includes("settings") && "Settings",
    wards && WARDS,
  ].filter(Boolean);
  const wanted =
    tab || (counter && !rights.includes("counter") ? "Buying" : "");
  const loading = site && !desk && wanted !== WARDS;
  const shown = loading
    ? ""
    : tabs.includes(wanted)
      ? wanted
      : desk && !desk.ready && rights.includes("settings")
        ? "Settings"
        : tabs[0] || "";
  return (
    <StaffShell workspace="Pharmacy" data={home}>
      <main className="nursePage stack ops pharmacyPage">
        <div className="pageHeading">
          <h1>Pharmacy</h1>
          {home && Object.keys(home.sites).length > 1 && (
            <Field
              name="facility"
              label="Facility"
              options={choices(home.sites)}
              value={site}
              onChange={(e) => {
                know();
                select(e.target.value);
              }}
            />
          )}
        </div>
        {errorBox(error)}
        {!home && !error && <p role="status">Loading…</p>}
        {!loading && tabs.length > 1 && (
          <Tabs choices={tabs} value={shown} change={change} />
        )}
        {home && !site && !wards && (
          <Empty>
            A manager can give you access to a pharmacy in Team & services.
          </Empty>
        )}
        {shown === WARDS && (
          <WardOrders target={target.kind === "pharmacy" ? target : {}} />
        )}
        {site && shown !== WARDS && (
          <Shop
            key={site}
            facility={site}
            home={home}
            tab={shown}
            target={counter ? target.id : ""}
            loaded={know}
          />
        )}
      </main>
    </StaffShell>
  );
}
