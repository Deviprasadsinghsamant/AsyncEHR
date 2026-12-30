import { HospitalHistory } from "../clinical/HospitalHistory";
import { useState } from "react";
import { TokenSlip } from "./TokenSlip";
import { Avatar } from "../shared/ClinicShell";
import { CareArt } from "../shared/CareArt";
import { Icon } from "../shared/Icon";
import { Button, Empty, Modal } from "../shared/UI";
import { waited } from "./queueTime";
import { clock, dateText } from "../shared/api";
export function Queue({
  waiting,
  visit,
  doctor,
  command,
  busy,
  data,
  resume,
  duty,
}) {
  const destinations =
    data.staff.role === "Reception"
      ? data.lanes?.filter(
          (l) =>
            l.id !== data.lane &&
            l.state === "Active" &&
            l.facility === duty?.facility,
        )
      : [];
  busy = busy || data.paused;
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
          "Awaiting acknowledgement. Alert the clinician in person now."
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
    if (x.status === "Intake")
      return (
        <>
          <TokenSlip ticket={x} />
          <strong>Awaiting nursing intake</strong>
          {doctor && data.multi && (
            <HospitalHistory
              context={{ source: "queue", id: x.id, lane: data.lane }}
            />
          )}
          {doctor && <Button href="/nursing">Review vitals</Button>}
          {doctor && !visit && doIt("start", "Start & bypass intake")}
          {!x.urgent && doIt("escalate", "Mark urgent")}
          {!restricted && doIt("leave", "Mark left")}
        </>
      );
    if (x.status === "In consultation")
      return doctor ? (
        <>
          {x.patient ? (
            <Button onClick={() => resume(x)}>Resume visit</Button>
          ) : (
            doIt("start", "Resume visit")
          )}
          {data.multi && doIt("recall", "Recall token")}
          {doctor && data.multi && (
            <HospitalHistory
              context={{ source: "queue", id: x.id, lane: data.lane }}
            />
          )}
          {doIt("return", "Return to queue")}
          {doIt("leave", "Mark left")}
          {doIt("finish", "Finish visit", true)}
        </>
      ) : (
        <small>With clinician</small>
      );
    return (
      <>
        {data.multi && <TokenSlip ticket={x} />}
        {doctor && data.multi && (
          <HospitalHistory
            context={{ source: "queue", id: x.id, lane: data.lane }}
          />
        )}
        {!x.urgent && doIt("escalate", "Mark urgent")}
        {x.urgent &&
          !x.acknowledged &&
          doctor &&
          visit &&
          doIt("acknowledge", "Acknowledge", true)}

        {doctor &&
          (x.status === "Called" || (!visit && x.status === "Waiting")) &&
          doIt("start", "Start visit", true)}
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
        <CareArt />
        <div className="chairInfo">
          <div className="chairStatus">
            <i />
            {visit?.status ||
              (data.multi
                ? duty?.state === "Active"
                  ? "Room available"
                  : duty?.state || "No session"
                : "Chair available")}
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
                <p>The next patient is ready in the queue below.</p>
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
                  {x.day !== data.today && dateText(x.day) + " · "}
                  {x.position && "Position " + x.position + " · "}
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
            {x.urgent && !x.acknowledged && doctor && visit && (
              <div className="nextUp row">
                <Button
                  disabled={busy}
                  onClick={() => command("acknowledge", { id: x.id })}
                >
                  Acknowledge
                </Button>
              </div>
            )}
            {!visit && x.status === "Waiting" && (doctor || x === next) && (
              <div className="row nextUp">
                {x === next && <b>Next up</b>}
                {doctor && data.multi && (
                  <HospitalHistory
                    context={{ source: "queue", id: x.id, lane: data.lane }}
                  />
                )}
                {doctor && (
                  <Button
                    primary={x === next}
                    disabled={busy}
                    onClick={() => command("start", { id: x.id })}
                  >
                    Start visit
                  </Button>
                )}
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
            {!patient.encounter &&
              !patient.referralFrom &&
              !patient.urgent &&
              destinations?.length > 0 && (
                <label>
                  Transfer to another queue
                  <select
                    disabled={busy}
                    value=""
                    onChange={(e) => {
                      select("");
                      command("transfer", {
                        id: patient.id,
                        destination: e.target.value,
                      });
                    }}
                  >
                    <option value="">Select destination</option>
                    {destinations.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.prefix} · {l.label}
                      </option>
                    ))}
                  </select>
                </label>
              )}
          </div>
        </Modal>
      )}
    </div>
  );
}
