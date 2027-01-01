import { useEffect, useRef, useState } from "react";
import { takeTarget } from "../actions/target";
import { choices, useCommands } from "../operations/client";
import { errorBox } from "../operations/Parts";
import { StaffShell } from "../shared/ClinicShell";
import { Button, Empty, Field, Tabs } from "../shared/UI";
import { ask } from "./client";
import { Linen } from "./Linen";
import { Reports } from "./Reports";
import { Requests } from "./Requests";
import { Settings } from "./Settings";
import { Today } from "./Today";
import { Waste } from "./Waste";
import "../operations/operations.css";
import "../pharmacy/pharmacy.css";
import "./housekeeping.css";

const STALE = 60000;

function Desk({ facility, name, target }) {
  const [desk, set] = useState(),
    [data, keep] = useState(),
    [tab, change] = useState(target),
    [day, choose] = useState("today"),
    [error, fail] = useState("");
  const { post } = useCommands(facility, "v2/housekeeping");
  const read = useRef(0);
  const rights = desk?.rights || [];
  async function refresh(which = day) {
    const found = { ...(await ask("desk", { facility })), facility };
    if (found.ready) {
      const before = new Date(found.today + "T12:00:00Z");
      before.setUTCDate(before.getUTCDate() - 1);
      const wanted =
        which === "today" ? found.today : before.toISOString().slice(0, 10);
      const [rounds, now] = await Promise.all([
        ask("today", { facility, day: wanted }),
        which === "today" ? null : ask("today", { facility }),
      ]);
      keep({ ...(now || rounds), day: wanted, rows: rounds.rows });
    }
    read.current = Date.now();
    set(found);
  }
  const load = (which) => {
    fail("");
    return refresh(which).catch((e) => fail(e.message));
  };
  useEffect(() => {
    load();
    // The list is read again when someone returns to it, and never on a timer.
    const back = () =>
      document.visibilityState === "visible" &&
      Date.now() - read.current > STALE &&
      !document.querySelector("dialog[open]") &&
      load();
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, [day]);
  if (!desk) return errorBox(error) || <p role="status">Loading…</p>;
  const save = async (...d) => {
    await post(...d);
    await refresh();
  };
  const work = rights.includes("work");
  const tabs = desk.ready
    ? [
        work && "Today",
        "Requests",
        !work && "Today",
        work && "Linen",
        work && "Waste",
        rights.includes("lead") && "Reports",
        rights.includes("manage") && "Settings",
      ].filter(Boolean)
    : [];
  const shown = tabs.includes(tab) ? tab : tabs[0];
  if (!desk.ready)
    return rights.includes("manage") ? (
      <Settings {...{ desk, post, refresh, name }} />
    ) : (
      <Empty>A facility manager must set up housekeeping first.</Empty>
    );
  const shared = { desk, data, save };
  return (
    <>
      <Tabs choices={tabs} value={shown} change={change} />
      {errorBox(error)}
      {!desk.enabled && (
        <p className="notice">
          Housekeeping is switched off for this clinic. You can finish work that
          has started.
        </p>
      )}
      {["Today", "Requests"].includes(shown) && (
        <div className="dayBar">
          {shown === "Today" && (
            <Field
              name="day"
              label="Day"
              value={day}
              onChange={(e) => choose(e.target.value)}
              options={[
                { value: "today", label: "Today" },
                { value: "yesterday", label: "Yesterday" },
              ]}
            />
          )}
          <Button icon="history" onClick={() => load()}>
            Refresh
          </Button>
        </div>
      )}
      {shown === "Today" && <Today {...shared} key={data.day} />}
      {shown === "Requests" && <Requests {...shared} />}
      {shown === "Linen" && <Linen {...{ desk, post }} />}
      {shown === "Waste" && <Waste {...{ desk, post, name }} />}
      {shown === "Reports" && <Reports desk={desk} />}
      {shown === "Settings" && <Settings {...{ desk, post, refresh, name }} />}
    </>
  );
}

const tabFor = { rounds: "Today", requests: "Requests", waste: "Waste" };

export default function Housekeeping() {
  const [target] = useState(takeTarget);
  const [home, set] = useState(),
    [site, select] = useState(""),
    [error, fail] = useState("");
  useEffect(() => {
    ask("home")
      .then((h) => {
        set(h);
        const known = Object.keys(h.sites);
        select(known.includes(target.id) ? target.id : known[0] || "");
      })
      .catch((e) => fail(e.message));
  }, []);
  return (
    <StaffShell workspace="Housekeeping" data={home}>
      <main className="nursePage stack ops housePage">
        <div className="pageHeading">
          <h1>Housekeeping</h1>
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
        {home && !site && <Empty>No facility is open.</Empty>}
        {site && (
          <Desk
            key={site}
            facility={site}
            name={home.sites[site]}
            target={tabFor[target.context] || ""}
          />
        )}
      </main>
    </StaffShell>
  );
}
