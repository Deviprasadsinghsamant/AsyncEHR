import { useState } from "react";
import { Avatar } from "../shared/ClinicShell";
import { DentalArt } from "../shared/DentalArt";
import { Icon } from "../shared/Icon";
import { Button, Empty, Modal } from "../shared/UI";
import { waited } from "./queueTime";
import { clock, dateText } from "../shared/api";
export function Queue({ waiting, visit, doctor, command, busy, data }) {
  const [selected, select] = useState("");
  const [query, search] = useState("");
  const next = waiting.find((x) => x.status === "Waiting");
  const patient = waiting.find((x) => x.id === selected);
  const filtered = waiting.filter((x) =>
    (x.name + " " + x.token + " " + x.phone)
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  );
  function escalation(x) {
    if (!x.urgent) return null;
    return (
      <div className="notice">
        <strong>Urgent</strong> Raised at {clock(x.escalatedAt)} by{" "}
        {x.escalatedBy}.{" "}
        {x.acknowledged ? (
          <>
            Acknowledged by {x.acknowledgedBy} at {clock(x.acknowledged)}.
          </>
        ) : (
          "Awaiting acknowledgement. Alert the dentist in person now."
        )}
      </div>
    );
  }
  function controls(x) {
    const doIt = (action, label, primary = false, args = {}) => (
      <Button
        disabled={busy}
        primary={primary}
        onClick={() => {
          if (
            !["finish", "leave"].includes(action) ||
            confirm(label + " for " + x.name + "?")
          ) {
            select("");
            command(action, { id: x.id, ...args });
          }
        }}
      >
        {label}
      </Button>
    );
    const restricted = x.urgent && (!doctor || !x.acknowledged);
    if (x.status === "In consultation")
      return doctor ? (
        <>
          <Button href={"/care#entry-" + x.id}>Open chart</Button>
          {doIt("finish", "Finish visit", true)}
        </>
      ) : (
        <small>With dentist</small>
      );
    return (
      <>
        {!x.urgent && doIt("escalate", "Mark urgent")}
        {x.urgent &&
          !x.acknowledged &&
          doctor &&
          doIt("acknowledge", "Acknowledge", true)}
        {x.status === "Waiting" && !visit && doIt("call", "Call", true)}
        {doctor &&
          (x.status === "Called" || (!visit && x.status === "Waiting")) &&
          doIt("start", "Start visit", x.status === "Called")}
        {!restricted &&
          x.status !== "Called" &&
          doIt(
            "priority",
            x.priority ? "Normal priority" : "Prioritise",
            false,
            { priority: !x.priority },
          )}
        {x.status === "Waiting"
          ? !restricted && doIt("defer", "Defer")
          : doIt("return", "Return to queue")}
        {!restricted && doIt("leave", "Mark left")}
      </>
    );
  }
  return (
    <div className="stack queueColumn">
      <section className="chair">
        <DentalArt />
        <div className="chairInfo">
          <div className="chairStatus">
            <i />
            {visit?.status || "Chair available"}
          </div>
          {visit ? (
            <>
              <h2>
                {visit.name} <span>{visit.token}</span>
              </h2>
              <p>
                <span>{visit.visit}</span>
                <span className="startedAt">
                  <Icon name="clock" /> Started {clock(visit.started)}
                  {visit.started.slice(0, 10) !== data.today &&
                    " · " + dateText(visit.started)}
                </span>
              </p>
              {escalation(visit)}
              <div className="row">{controls(visit)}</div>
            </>
          ) : (
            <>
              <h2>
                {waiting.some((x) => x.status === "Waiting")
                  ? "Ready for the next visit"
                  : "No active consultation"}
              </h2>
              {waiting.some((x) => x.status === "Waiting") && (
                <p>Call the next patient from the queue below.</p>
              )}
            </>
          )}
        </div>
      </section>
      <section className="card queuePanel">
        <header>
          <h2>
            Patient queue <span className="count">{waiting.length}</span>
          </h2>
          <label className="queueSearch">
            <Icon name="search" />
            <input
              type="search"
              aria-label="Search queue"
              placeholder="Search queue"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
          </label>
        </header>
        {filtered.length > 0 && (
          <div className="queueHead">
            <span>Token</span>
            <span>Patient</span>
            <span>Wait time</span>
            <span>Status</span>
          </div>
        )}
        {filtered.map((x) => (
          <article key={x.id} className="queueRow">
            <span className="token">{x.token}</span>
            <div className="personName">
              <Avatar name={x.name} />
              <div>
                <strong>{x.name}</strong>
                <small>
                  {x.visit}
                  {x.status === "Deferred" && x.priority ? " · Deferred" : ""}
                </small>
              </div>
            </div>
            <span className="waitTime">{waited(x.arrived, data.now)}</span>
            <span
              className={
                "tag " +
                (x.urgent
                  ? "urgent"
                  : x.priority
                    ? "priority"
                    : x.status.toLowerCase())
              }
            >
              {x.urgent ? "Urgent" : x.priority ? "Priority" : x.status}
            </span>
            <button
              className="manage"
              onClick={() => select(x.id)}
              aria-label={"Manage " + x.name}
            >
              <Icon name="more" />
            </button>
            {x.urgent && escalation(x)}
            {x.urgent && !x.acknowledged && doctor && (
              <div className="nextUp row">
                <Button
                  disabled={busy}
                  onClick={() => command("acknowledge", { id: x.id })}
                >
                  Acknowledge
                </Button>
              </div>
            )}
            {!visit && x.status === "Waiting" && x === next && (
              <div className="row nextUp">
                <b>Next up</b>
                <Button
                  primary
                  disabled={busy}
                  onClick={() => command("call", { id: x.id })}
                >
                  Call patient
                </Button>
              </div>
            )}
          </article>
        ))}
        {!filtered.length && (
          <Empty>
            {query ? "No matching patients." : "No patients waiting."}
          </Empty>
        )}
      </section>
      {patient && (
        <Modal title={patient.name} close={() => select("")}>
          <div className="stack">
            <p>
              {patient.token} · {patient.status} · {patient.phone}
            </p>
            {escalation(patient)}
            {controls(patient)}
          </div>
        </Modal>
      )}
    </div>
  );
}
