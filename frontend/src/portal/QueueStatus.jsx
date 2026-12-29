import { useLiveQueue } from "../display/useLiveQueue";
import { Button } from "../shared/UI";
import "../scheduling/queueStatus.css";

export function QueueStatus() {
  const { data, mode, refresh } = useLiveQueue(false);
  return (
    <section className="card stack personalQueue">
      <header>
        <h2>My queue</h2>
        <Button icon="refresh" onClick={refresh} disabled={mode === "loading"}>
          Refresh
        </Button>
      </header>
      {mode === "loading" && <p>Checking your visit…</p>}
      {mode === "manual" && (
        <p role="status">Tap Refresh to see your latest queue position.</p>
      )}
      {mode === "expired" && (
        <p role="alert" className="error">
          Couldn’t confirm the queue. Check with reception while we reconnect.
        </p>
      )}
      {data && (
        <>
          <small role="status">
            {data.manual
              ? "Tap Refresh for changes · Checked"
              : mode === "stale"
                ? "Update delayed · Last confirmed"
                : "Updated"}{" "}
            {new Date(data.asOf).toLocaleTimeString("en-IN", {
              timeZone: "Asia/Kolkata",
            })}{" "}
            IST
          </small>
          {!data.enabled ? (
            <p>
              Live queue status is unavailable. Ask reception for your token.
            </p>
          ) : !data.tickets.length ? (
            <p>
              No active queue visits. After check-in, refresh here to see your
              token.
            </p>
          ) : (
            <>
              <div aria-live="polite" className="stack">
                {data.tickets.map((x) => (
                  <article key={x.token} className="patientTicket">
                    <div>
                      <small>{x.facility}</small>
                      <h3>{x.room}</h3>
                    </div>
                    <div className="ticketNumbers">
                      <div>
                        <small>Your token</small>
                        <strong>{x.token}</strong>
                      </div>
                      <div>
                        <small>Now serving</small>
                        <strong>{x.current || "—"}</strong>
                      </div>
                    </div>
                    <b>
                      {x.position
                        ? `Position ${x.position} · ${x.ahead ? x.ahead + " waiting ahead" : "You’re next in line"}`
                        : x.status === "Deferred"
                          ? "On hold · Please check with reception"
                          : x.status}
                    </b>
                  </article>
                ))}
              </div>
              <small>
                Your position may change. People ahead excludes the current
                visit. Keep your token and listen for your call.
              </small>
            </>
          )}
        </>
      )}
    </section>
  );
}
