import { Rating, feedbackOf } from "../safety/Reports";
import { Check, Empty, Field, Form } from "../shared/UI";
import { dateText } from "../shared/api";

/** Feedback goes to the facility manager, not to the care team. */
export function Feedback({ p, write }) {
  const sites = p.requestSites || [];
  return (
    <div className="grid cardPair">
      <Form
        className="card stack"
        label="Send feedback"
        submit={async (d, f, form) => {
          await write("feedback", {
            ...feedbackOf(d),
            facility: d.facility || sites[0]?.id,
            contact: !!d.contact,
          });
          form.reset();
        }}
      >
        <h2>Tell us how we did</h2>
        <p>
          The clinic manager reads this. For medical advice, contact the clinic
          instead.
        </p>
        <Field name="type" label="Type" options={["Feedback", "Complaint"]} />
        {sites.length > 1 && (
          <Field
            name="facility"
            label="Facility"
            options={sites.map((x) => ({ value: x.id, label: x.name }))}
          />
        )}
        <Field name="area" label="About" options={p.feedbackAreas} />
        <Rating />
        <Field name="text" label="What happened" multi maxLength={2000} />
        <Check name="contact" required={false}>
          The manager may call me about this
        </Check>
      </Form>
      <section className="card">
        <h2>Your messages</h2>
        {!p.feedback.length && <Empty>You have not sent any feedback.</Empty>}
        {p.feedback.map((x) => (
          <div key={x.id} className="report stack">
            <small>
              {dateText(x.at)} · {x.type} · {x.category} · {x.number}
            </small>
            <p>{x.text}</p>
            <b>{x.status === "Closed" ? "Answered" : x.status}</b>
            {x.reply && <p>{x.reply}</p>}
          </div>
        ))}
      </section>
    </div>
  );
}
