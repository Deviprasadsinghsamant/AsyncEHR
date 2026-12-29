import { useState } from "react";
import { Form, Field, Button, Slot } from "../shared/UI";
import { money, dateText } from "../shared/api";
import { total, selected, cost, scheduleDates } from "./plan";

function current(p) {
  return p.draft ? p.draft.treatment : p.lastTreatment;
}
export function PlanQuote(props) {
  const { p, today, write, change } = props;
  const plan = current(p);
  if (!plan) return null;
  const lines = selected(plan.lines);
  return (
    <Form
      className="card stack"
      label={lines.length ? "Issue plan quotation" : null}
      submit={async (d) => {
        await write("plan-quote", { expires: d.expires });
        change("Timeline");
      }}
    >
      <header>
        <h2>{plan.name}</h2>
        <b>{p.draft ? "Saved draft" : "Last signed plan"}</b>
      </header>
      <small>
        {plan.sessions.length} planned sittings · Optional items excluded
      </small>
      {lines.map((x, i) => (
        <article key={i} className="line">
          <div className="grow">
            <strong>{x.name}</strong>
            <small>
              Sitting {x.sitting} · {x.site ? "Tooth " + x.site : "Whole mouth"}{" "}
              · {x.qty} × {money(x.price)}
              {x.discount ? " less " + money(x.discount) : ""}
            </small>
            {x.note && <p>{x.note}</p>}
          </div>
          <strong>{money(cost(x))}</strong>
        </article>
      ))}
      <header className="planTotal">
        <span>Quotation total</span>
        <strong>{money(total(lines))}</strong>
      </header>
      {plan.terms && <p>{plan.terms}</p>}
      {p.draft && (
        <Button onClick={() => change("Consultation")}>
          Edit patient plan
        </Button>
      )}
      {!!lines.length && (
        <Field label="Valid through" name="expires" type="date" min={today} />
      )}
    </Form>
  );
}
export function SittingBooking({ p, today, write, doctor, multi }) {
  const [choice, set] = useState("");
  const plan = doctor && current(p);
  const sessions = plan ? scheduleDates(plan.sessions, plan.start) : [];
  const chosen = choice !== "" ? sessions[+choice] : null;
  return (
    <Form
      label="Book appointment"
      className="card stack"
      submit={async (d, f, t) => {
        await write("book", {
          ...d,
          duration: +d.duration,
          ...(chosen ? { sitting: +choice + 1 } : {}),
        });
        set("");
        t.reset();
      }}
    >
      <h2>Book a linked visit</h2>
      {plan && (
        <>
          <small>
            {plan.name} · Booking a sitting starts tracking and fixes the target
            dates. Appointments can still move.
          </small>
          <Field
            label="Planned sitting"
            optional
            value={choice}
            onChange={(e) => set(e.target.value)}
            options={[
              { value: "", label: "Other appointment" },
              ...sessions.map((s, i) => ({
                value: String(i),
                label: i + 1 + " · " + s.label + " · " + dateText(s.target),
              })),
            ]}
          />
        </>
      )}
      <Slot
        multi={multi}
        key={choice}
        day={chosen && chosen.target >= today ? chosen.target : today}
        today={today}
        visit={chosen?.label}
      />
    </Form>
  );
}
