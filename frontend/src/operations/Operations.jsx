import { StaffShell } from "../shared/ClinicShell";
import { useEffect, useState } from "react";
import { Button, Field } from "../shared/UI";
import { page } from "../shared/paths";
import { choices, read, useCommands } from "./client";
import { Diagnostics } from "./Diagnostics";
import { Billing } from "./Billing";
import "./operations.css";

function Facility({ home, site }) {
  const { post, busy } = useCommands(site);
  const query = (action, d = {}) => read(action, { ...d, facility: site });
  const Screen = home.desk === "diagnostics" ? Diagnostics : Billing;
  return (
    <Screen {...{ query, post, busy, staff: home.staff, today: home.today }} />
  );
}
export function Operations() {
  const [home, set] = useState(),
    [site, select] = useState(""),
    [error, fail] = useState("");
  useEffect(() => {
    read("home")
      .then((h) => {
        set(h);
        select(Object.keys(h.sites)[0] || "");
      })
      .catch((e) => fail(e.message));
  }, []);
  return (
    <StaffShell
      workspace={
        page === "/billing" ? "Billing & accounts" : "Orders & results"
      }
      data={home}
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
        {home &&
          (!site ? (
            <p className="card">
              No current coverage. Ask your clinic manager to assign this
              facility.
            </p>
          ) : page !== "/" + home.desk ? (
            <Button href={"/" + home.desk}>Open assigned workspace</Button>
          ) : (
            <Facility key={site} home={home} site={site} />
          ))}
      </main>
    </StaffShell>
  );
}
