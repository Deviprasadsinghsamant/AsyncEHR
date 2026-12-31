import { useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { clock, dateText, money } from "../shared/api";
import "./reconciliation.css";

function Findings({ report, open, supervisor, submit }) {
  const { totals: t, items, review } = report;
  const [filter, setFilter] = useState("All");
  const flagged = items.filter((x) => x.issue);
  const rows = items.filter(
    (x) =>
      filter === "All" ||
      (filter === "Exceptions" ? x.issue : x.state === filter),
  );
  const pending = items.some((x) => x.state === "Unbilled");
  return (
    <>
      <div className="chargeMetrics">
        {[
          ["Sources", t.size || 0],
          ["Invoiced", money(t.billed)],
          ["Unbilled", money(t.pending)],
          ["Need pricing", t.states?.["Needs pricing"] || 0],
        ].map(([k, v]) => (
          <div key={k}>
            <small>{k}</small>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <div className="chargeStates">
        {Object.entries(t.states || {}).map(([k, v]) => (
          <span key={k}>
            {k} · {v}
          </span>
        ))}
      </div>
      {!items.length ? (
        <p className="notice">
          No indexed services on this date. Earlier records may predate
          tracking.
        </p>
      ) : (
        <>
          <div className="chargeRow">
            <div>
              <h3>
                Source checks · page {report.page + 1} of {report.last + 1}
              </h3>
              <small>
                {flagged.length} exceptions on this page · {t.reviewed}/
                {report.last + 1} pages reviewed
              </small>
            </div>
            <Field
              label="Filter this page"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              options={[
                "All",
                "Exceptions",
                ...new Set(items.map((x) => x.state)),
              ]}
            />
          </div>
          {filter !== "All" && (
            <small>
              Showing {rows.length} of {items.length} sources. Clear the filter
              to review this page.
            </small>
          )}
          <div className="chargeList">
            {rows.map((x) => (
              <article className="chargeItem" key={x.category + x.id}>
                <div>
                  <strong>{x.category}</strong>
                  <small>
                    Source · {x.id.slice(-8).toUpperCase()} · Chart{" "}
                    {x.patient.slice(-6).toUpperCase()}
                  </small>
                  {x.invoice && (
                    <small>Invoice · {x.invoice.slice(-8).toUpperCase()}</small>
                  )}
                  {x.issue && <p className="chargeWarning">{x.issue}</p>}
                </div>
                <div>
                  <span className={x.issue ? "chargeWarning" : "chargeLabel"}>
                    {x.state}
                  </span>
                  <small>Updated {dateText(x.at)}</small>
                </div>
                <strong>{x.total == null ? "—" : money(x.total)}</strong>
                <Button onClick={() => open(x.patient)}>Account</Button>
              </article>
            ))}
          </div>
          {review && (
            <div className="notice">
              Reviewed by {review.by} · {dateText(review.at)} ·{" "}
              {clock(review.at)} IST · {review.flags} exceptions
              <p>{review.reason}</p>
            </div>
          )}
          {supervisor &&
            filter === "All" &&
            (!review || review.flags !== flagged.length) && (
              <Form
                label={
                  flagged.length
                    ? "Record exceptions for follow-up"
                    : "Confirm page review"
                }
                submit={(d) => submit(d.reason)}
              >
                <Field
                  label={
                    flagged.length || pending
                      ? "Outstanding items · owner and next action"
                      : "Review note · optional"
                  }
                  name="reason"
                  maxLength={300}
                  optional={!flagged.length && !pending}
                />
                <small>
                  Reviewing a page records your findings. Correct pricing or
                  invoice pending services in the account. Report broken links
                  to the clinic administrator.
                </small>
              </Form>
            )}
        </>
      )}
    </>
  );
}

function OrderCoverage({ query, open }) {
  const [data, setData] = useState(),
    [busy, lock] = useState(false),
    [error, fail] = useState("");
  async function check(page = -1) {
    lock(true);
    fail("");
    try {
      setData(await query("order-coverage", { page }));
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  return (
    <details className="chargeCoverage">
      <summary>Check for untracked orders</summary>
      <div className="stack">
        <small>
          Compare the facility’s original diagnostic register with the source
          index, including earlier orders. All dates, up to 32 orders at a time.
        </small>
        <div className="chargeControls">
          <Button disabled={busy} onClick={() => check()}>
            {busy ? "Checking…" : "Check latest page"}
          </Button>
          {data && data.last > 0 && (
            <>
              <Button
                disabled={busy || !data.page}
                onClick={() => check(data.page - 1)}
              >
                Older
              </Button>
              <Button
                disabled={busy || data.page === data.last}
                onClick={() => check(data.page + 1)}
              >
                Newer
              </Button>
            </>
          )}
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {data && (
          <div role="status">
            <strong>
              Register page {data.page + 1} of {data.last + 1}
            </strong>
            <small>
              {data.checked} orders checked · {data.exceptions.length} gaps ·{" "}
              {clock(data.asOf)} IST
            </small>
            {data.exceptions.map((x) => (
              <article className="chargeRow" key={x.id}>
                <div>
                  <strong>
                    {x.category || "Order"} · {x.id.slice(-8).toUpperCase()}
                  </strong>
                  {x.day && (
                    <small>
                      {dateText(x.day)} · Chart{" "}
                      {x.patient.slice(-6).toUpperCase()}
                    </small>
                  )}
                  <p className="chargeWarning">{x.issue}</p>
                </div>
                {x.patient && (
                  <Button onClick={() => open(x.patient)}>Account</Button>
                )}
              </article>
            ))}
          </div>
        )}
      </div>
    </details>
  );
}

export function Reconciliation({ query, post, today, supervisor, open }) {
  const [day, select] = useState(today),
    [report, show] = useState(),
    [history, setHistory] = useState(),
    [busy, lock] = useState(false),
    [error, fail] = useState("");
  async function run(fn) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  async function read(day, page = 0) {
    const r = await query("reconciliation", { day, page });
    show(r);
    select(day);
  }
  function review(reason) {
    return run(async () => {
      const receipt = await post("review-charges", {
        day: report.day,
        page: report.page,
        stamp: report.stamp,
        reason,
      });
      setHistory(null);
      show({
        ...report,
        review: receipt.review,
        totals: receipt.totals,
        last: receipt.last,
        closed: receipt.closed,
        asOf: receipt.review.at,
      });
    });
  }
  return (
    <section className="card stack chargeReport">
      <div>
        <h2>Service reconciliation</h2>
        <small>
          By order date for diagnostics and service date for other charges.
          Amounts are before later refunds and credits. Only tracked services
          are included.
        </small>
      </div>
      <div className="chargeControls">
        <Field
          type="date"
          label="Source date · IST"
          max={today}
          value={day}
          disabled={busy}
          onChange={(e) => {
            select(e.target.value);
            show(null);
            setHistory(null);
            fail("");
          }}
        />
        <Button
          primary
          disabled={!day || busy}
          onClick={() => run(() => read(day))}
        >
          {busy ? "Working…" : "Check charges"}
        </Button>
        <Button
          disabled={!day || busy}
          onClick={() =>
            run(async () => setHistory(await query("charge-history", { day })))
          }
        >
          Last 14 days
        </Button>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <OrderCoverage query={query} open={open} />
      {history && (
        <small>
          14 days through {dateText(history.days[0].day)} · Last checked{" "}
          {clock(history.asOf)} IST · Flags count reviewed pages only.
        </small>
      )}
      {history && (
        <div className="chargeHistory">
          {history.days.map((x) => (
            <Button
              disabled={busy}
              key={x.day}
              onClick={() => run(() => read(x.day))}
            >
              <strong>{dateText(x.day)}</strong>
              <small>
                {x.size
                  ? x.size +
                    " sources · " +
                    x.unreviewed +
                    " pages open · " +
                    x.flags +
                    " flagged"
                  : "No tracked sources"}
              </small>
            </Button>
          ))}
        </div>
      )}
      {report && (
        <fieldset disabled={busy} className="stack chargeBody">
          <div className="chargeRow">
            <div>
              <strong>
                {dateText(report.day)} ·{" "}
                {report.closed ? "Cash day closed" : "Cash day open"}
              </strong>
              <small>Last checked · {clock(report.asOf)} IST</small>
            </div>
            <div className="chargeControls">
              <Button
                disabled={report.page === 0}
                onClick={() => run(() => read(report.day, report.page - 1))}
              >
                Previous
              </Button>
              <Button
                disabled={report.page >= report.last}
                onClick={() => run(() => read(report.day, report.page + 1))}
              >
                Next
              </Button>
            </div>
          </div>
          <Findings
            key={report.stamp}
            {...{ report, supervisor, open }}
            submit={review}
          />
        </fieldset>
      )}
    </section>
  );
}
