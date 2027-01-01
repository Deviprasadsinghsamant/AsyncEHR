import { useState } from "react";
import { Button, Field, Check, Form } from "../shared/UI";
import { Icon } from "../shared/Icon";
import { money, clock, paise } from "../shared/api";
import "./ledger.css";

function AmountList({ rows }) {
  return (
    <dl className="amountList">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{money(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

function Reconcile({ report, day, write }) {
  const [opening, setOpening] = useState("");
  const [counted, setCounted] = useState("");
  const expected = paise(opening) + (report.cash || 0);
  const ready = opening !== "" && counted !== "";
  const variance = paise(counted) - expected;
  const different = ready && variance !== 0;
  return (
    <Form
      className="card stack reconcile"
      label="Close business day"
      submit={(d) =>
        write("close-day", {
          day,
          count: report.entries.length,
          shiftRevision: report.shiftRevision || 0,
          chargeRevision: report.reconciliation?.revision || 0,
          followUp: d.followUp,
          opening: paise(opening),
          counted: paise(counted),
          reason: d.reason,
        })
      }
    >
      <h2>
        <Icon name="wallet" />
        Cash reconciliation
      </h2>
      <div className="amountFields">
        <Field
          label="Opening float (₹)"
          name="opening"
          type="number"
          inputMode="decimal"
          placeholder="0.00"
          min={0}
          step="0.01"
          value={opening}
          onChange={(e) => setOpening(e.target.value)}
        />
        <Field
          label="Cash counted (₹)"
          name="counted"
          type="number"
          inputMode="decimal"
          placeholder="0.00"
          min={0}
          step="0.01"
          value={counted}
          onChange={(e) => setCounted(e.target.value)}
        />
      </div>
      <div className="cashPreview" aria-live="polite">
        <div>
          <small>Expected cash</small>
          <strong>{opening !== "" ? money(expected) : "—"}</strong>
        </div>
        <div>
          <small>Difference</small>
          <strong className={different ? "mismatch" : ""}>
            {ready ? money(variance) : "—"}
          </strong>
        </div>
      </div>
      <Field
        name="reason"
        label={
          different ? "Reason for difference *" : "Reason for any difference"
        }
        placeholder={
          different
            ? "Explain the variance before closing"
            : "Required only if the amounts differ"
        }
        optional={!different}
        maxLength={300}
      />
      {!!report.reconciliation?.unreviewed && (
        <Field
          name="followUp"
          label="Pending review · owner and next action"
          maxLength={300}
          placeholder="Who will check the remaining source pages?"
        />
      )}
      <Check name="confirmed">No further postings for this day</Check>
    </Form>
  );
}
export function Ledger({
  report: r,
  day,
  select,
  mayClose,
  today,
  write,
  safe,
  open,
}) {
  const closed = r.close;
  return (
    <div className="stack ledger">
      <header className="businessDay">
        <Field
          type="date"
          label="Business date"
          value={day}
          max={today}
          onChange={(e) => {
            if (e.target.value) select(e.target.value);
          }}
        />
        <span className={"dayState" + (closed ? " closed" : "")}>
          <Icon name={closed ? "lock" : "clock"} />
          {closed ? "Day closed" : "Day open"}
        </span>
      </header>
      {!!r.reconciliation?.sources && (
        <section className="card stack">
          <h2>Service reconciliation</h2>
          <div className="row">
            <strong>{r.reconciliation.sources} sources</strong>
            <span>{r.reconciliation.outstanding} unbilled</span>
            <span>{r.reconciliation.pricing} need pricing</span>
            <span>{r.reconciliation.flags} flagged at review</span>
          </div>
          {r.reconciliation.unreviewed > 0 ? (
            <p className="notice">
              {r.reconciliation.unreviewed} pages awaiting finance review in
              Billing & accounts → Reconciliation.{" "}
              {closed
                ? "Updates after closing leave the original cash close intact."
                : "Review before closing or record who will follow up."}
            </p>
          ) : (
            <small>
              All source pages reviewed. Open items may still require follow-up.
            </small>
          )}
          {closed?.reconciliation?.followUp && (
            <p>Follow-up at close · {closed.reconciliation.followUp}</p>
          )}
          {closed &&
            closed.reconciliation?.revision !== r.reconciliation.revision && (
              <small>
                Changed since close · {closed.reconciliation?.sources || 0}{" "}
                sources at close
              </small>
            )}
        </section>
      )}
      <div className="grid cardPair">
        <section className="card stack ledgerSummary">
          <h2>
            <Icon name="bars" />
            Daily summary
          </h2>
          <div className="netAmount">
            <small>Net collected</small>
            <strong>{money(r.captured - r.refunded)}</strong>
          </div>
          <AmountList
            rows={[
              ["Invoiced", r.billed],
              ["Payments received", r.captured],
              ["Refunds", r.refunded],
              ["Credits", r.credits],
              ["Net cash", r.cash],
            ]}
          />
          {r.pharmacy && (
            <small>
              Includes pharmacy sales of {money(r.pharmacy.sales)}
              {r.pharmacy.refunds > 0 &&
                ` and refunds of ${money(r.pharmacy.refunds)}`}
              .
            </small>
          )}
        </section>
        {closed ? (
          <section className="card stack">
            <h2>
              <Icon name="lock" />
              Cash reconciliation
            </h2>
            <AmountList
              rows={[
                ["Opening float", closed.opening],
                ["Cash counted", closed.counted],
                ["Expected cash", closed.expected],
                ["Difference", closed.variance],
              ]}
            />
            {closed.reason && <p>{closed.reason}</p>}
            <small>
              Closed by {closed.actor} at {clock(closed.at)} IST
            </small>
          </section>
        ) : (
          mayClose && <Reconcile key={day} {...{ report: r, day, write }} />
        )}
      </div>
      <section className="card ledgerEntries">
        <header>
          <h2>
            Legacy transactions{" "}
            <span className="count">{r.entries.length}</span>
          </h2>
        </header>
        {r.shiftCounts && (
          <p>
            Shift totals included above · {r.shiftCounts.Invoice || 0} invoices
            · {r.shiftCounts.Receipt || 0} receipts · {r.openShifts || 0} shifts
            pending. View individual postings at the billing desk.
          </p>
        )}
        {!r.entries.length && !r.shiftCounts && (
          <p>No transactions recorded for this date.</p>
        )}
        {r.entries.map((x) => (
          <article className="line" key={x.id}>
            <small>{clock(x.time)}</small>
            <strong className="grow">{x.kind}</strong>
            <strong>{money(x.amount)}</strong>
            <Button onClick={safe(() => open(x.patient, "Timeline"))}>
              Chart
            </Button>
          </article>
        ))}
      </section>
    </div>
  );
}
