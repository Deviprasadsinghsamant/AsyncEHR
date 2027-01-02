import { useEffect, useRef, useState } from "react";
import { takeTarget } from "../actions/target";
import { choices, useCommands } from "../operations/client";
import { errorBox } from "../operations/Parts";
import { StaffShell } from "../shared/ClinicShell";
import { Empty, Field, Tabs } from "../shared/UI";
import { Attendance } from "./Attendance";
import { ask } from "./client";
import { Mine } from "./Mine";
import { Reports } from "./Reports";
import { Requests } from "./Requests";
import { Settings } from "./Settings";
import { OnDuty, Week } from "./Week";
import "../operations/operations.css";
import "../pharmacy/pharmacy.css";
import "../housekeeping/housekeeping.css";
import "./roster.css";

const STALE = 60000;
const tabFor = { mine: "My duties", requests: "Requests", roster: "Roster" };

function Desk({ facility, name, target }) {
  const [desk, set] = useState(),
    [tab, change] = useState(target),
    [again, renew] = useState(0),
    [error, fail] = useState("");
  const { post } = useCommands(facility, "v2/roster");
  const guard = useRef(),
    read = useRef(0);
  const refresh = async () => {
    const found = await ask("desk", { facility });
    read.current = Date.now();
    set({ ...found, facility });
  };
  useEffect(() => {
    refresh().catch((e) => fail(e.message));
    // Read again when someone returns to the page, and never on a timer.
    const back = () => {
      if (
        document.visibilityState === "visible" &&
        Date.now() - read.current > STALE &&
        !document.querySelector("dialog[open]") &&
        !guard.current?.dirty
      ) {
        refresh()
          .then(() => renew((n) => n + 1))
          .catch((e) => fail(e.message));
      }
    };
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, []);
  if (!desk) return errorBox(error) || <p role="status">Loading…</p>;
  const lead = desk.rights.includes("lead"),
    manage = desk.rights.includes("manage");
  const send = async (...d) => {
    await post(...d);
    await refresh();
  };
  if (!desk.ready)
    return manage ? (
      <Settings
        {...{ desk, post }}
        refresh={async () => {
          await refresh();
          change("Settings");
        }}
      />
    ) : (
      <Empty>A facility manager must set up the roster first.</Empty>
    );
  const waiting = desk.waiting ? `Requests (${desk.waiting})` : "Requests";
  const tabs = [
    desk.listed && "My duties",
    "Roster",
    lead && waiting,
    "On duty now",
    lead && "Attendance",
    lead && "Reports",
    manage && "Settings",
  ].filter(Boolean);
  const wanted = tab?.startsWith("Requests") ? waiting : tab;
  const shown = tabs.includes(wanted)
    ? wanted
    : manage && !target
      ? "Roster"
      : tabs[0];
  const shared = { desk, post: send, name, again };
  return (
    <>
      <Tabs
        choices={tabs}
        value={shown}
        change={async (next) => {
          fail("");
          try {
            await guard.current?.save();
            change(next);
          } catch (e) {
            fail(e.message);
          }
        }}
      />
      {errorBox(error)}
      {!desk.enabled && (
        <p className="notice">
          Duty rosters are switched off for this clinic. You can still sign out,
          answer requests and read what is there.
        </p>
      )}
      {shown === "My duties" && <Mine {...shared} />}
      {shown === "Roster" && <Week {...shared} post={post} guard={guard} />}
      {shown === waiting && <Requests {...shared} />}
      {shown === "On duty now" && <OnDuty {...{ facility, again }} />}
      {shown === "Attendance" && <Attendance {...shared} />}
      {shown === "Reports" && <Reports {...shared} />}
      {shown === "Settings" && <Settings {...{ desk, post, refresh }} />}
    </>
  );
}

export default function Roster() {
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
    <StaffShell workspace="Roster & leave" data={home}>
      <main className="nursePage stack ops housePage rosterPage">
        <div className="pageHeading">
          <h1>Roster & leave</h1>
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
