import { Button, Empty } from "../shared/UI";
import { clock } from "../shared/api";
export function Queue({ waiting, visit, doctor, command, busy, data }) {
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
          )
            command(action, { id: x.id, ...args });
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
    <div className="stack">
      <section className="chair">
        <small>{visit?.status || "Chair available"}</small>
        {visit ? (
          <>
            <h2>
              {visit.token} · {visit.name}
            </h2>
            <p>
              {visit.visit} · Since {clock(visit.started)}
            </p>
            {escalation(visit)}
            <div className="row">{controls(visit)}</div>
          </>
        ) : (
          <h2>
            {waiting.some((x) => x.status === "Waiting")
              ? "Ready to call the next patient"
              : "No active consultation"}
          </h2>
        )}
      </section>
      <section className="card">
        <header>
          <h2>Patient queue</h2>
          <b>{waiting.length}</b>
        </header>
        {waiting.map((x) => (
          <article className="line" key={x.id}>
            <b className="token">{x.token}</b>
            <div className="grow">
              <strong>{x.name}</strong>
              {escalation(x)}
              <small>
                {x.phone} · {x.visit}
              </small>
            </div>
            <small>
              {x.priority && <em>Priority · </em>}
              {x.status} ·{" "}
              {Math.max(
                0,
                Math.floor(
                  (Date.parse(data.now) - Date.parse(x.arrived)) / 60000,
                ),
              )}{" "}
              min
            </small>
            <div className="row">{controls(x)}</div>
          </article>
        ))}
        {!waiting.length && <Empty>No patients waiting.</Empty>}
      </section>
    </div>
  );
}
