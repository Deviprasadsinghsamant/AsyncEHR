import { takeTarget } from "../actions/target";
import { StaffShell } from "../shared/ClinicShell";
import { useEffect, useState } from "react";
import { Button, Field } from "../shared/UI";
import { page } from "../shared/paths";
import { chooseDesk, ownRole } from "../shared/jobs";
import { choices, read, useCommands } from "./client";
import { Diagnostics } from "./Diagnostics";
import { Billing } from "./Billing";
import "./operations.css";

// One person may treat patients, run the lab and check results.
function Jobs({ desks }) {
  return (
    <div className="row jobSwitch" role="group" aria-label="Working as">
      <small>Working as</small>
      {desks.map((d) => (
        <Button
          key={d.job}
          aria-pressed={d.active}
          onClick={() => {
            if (d.active) return;
            chooseDesk(d.desk && d.job);
            location.reload();
          }}
        >
          {d.job}
        </Button>
      ))}
    </div>
  );
}
function Facility({ home, site, initial }) {
  const { post, busy } = useCommands(site);
  const query = (action, d = {}) => read(action, { ...d, facility: site });
  const Screen = home.desk === "diagnostics" ? Diagnostics : Billing;
  return (
    <Screen
      initial={initial}
      {...{ query, post, busy, staff: home.staff, today: home.today }}
      off={home.off?.includes(site)}
    />
  );
}
export function Operations() {
  const [target, focus] = useState(takeTarget);
  const [home, set] = useState(),
    [site, select] = useState(""),
    [error, fail] = useState("");
  useEffect(() => {
    read("home")
      .then((h) => {
        set(h);
        select(
          Object.hasOwn(h.sites, target.context)
            ? target.context
            : Object.keys(h.sites)[0] || "",
        );
        if (target.context && !Object.hasOwn(h.sites, target.context))
          fail("Facility access changed. Refresh pending actions.");
      })
      .catch((e) => fail(e.message));
  }, []);
  return (
    <StaffShell
      workspace={
        page === "/billing" ? "Billing & accounts" : "Orders & results"
      }
      data={home}
      onTask={(row) => {
        if (
          !(home?.desk === "diagnostics"
            ? row.kind === "order"
            : ["shift", "account", "tariff"].includes(row.kind)) ||
          !Object.hasOwn(home?.sites || {}, row.facility) ||
          (home.desk === "diagnostics" &&
            (row.job || ownRole(home.staff)) !== home.staff.role)
        )
          return false;
        select(row.facility);
        focus({ ...row, context: row.facility });
        return true;
      }}
    >
      <main className="nursePage stack ops">
        <div className="pageHeading">
          <div>
            <h1>
              {page === "/billing" ? "Billing & accounts" : "Orders & results"}
            </h1>
          </div>
          {home && site && (
            <Field
              name="facility"
              label="Facility"
              options={choices(home.sites)}
              value={site}
              onChange={(e) => select(e.target.value)}
            />
          )}
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {page === "/diagnostics" && home?.desks?.length > 1 && (
          <Jobs desks={home.desks} />
        )}
        {home &&
          (!site ? (
            <p className="card">
              No current coverage. Ask your clinic manager to assign this
              facility.
            </p>
          ) : page !== "/" + home.desk ? (
            <Button href={"/" + home.desk}>Open assigned workspace</Button>
          ) : (
            <Facility
              key={site}
              home={home}
              site={site}
              initial={target.context === site ? target : null}
            />
          ))}
      </main>
    </StaffShell>
  );
}
