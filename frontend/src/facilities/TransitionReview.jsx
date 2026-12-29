import { useState } from "react";
import { api, clock, dateText } from "../shared/api";
import { Field, Form } from "../shared/UI";

export default function TransitionReview({ today }) {
  const [report, show] = useState(null);
  return (
    <details>
      <summary>Review bookings before or after switching</summary>
      <Form
        label="Check bookings"
        onChange={() => show(null)}
        submit={async (d) => {
          show(await api("v2/directory/transition?" + new URLSearchParams(d)));
        }}
      >
        <div className="grid">
          <Field
            label="Starting date"
            type="date"
            name="start"
            defaultValue={today}
          />
          <Field label="Days to review" name="days" options={[7, 14, 31]} />
        </div>
      </Form>
      {report && (
        <div className="stack" role="status">
          <small>
            Checked {dateText(report.asOf)} · {clock(report.asOf)} IST
          </small>
          <strong>
            {report.activeLegacy} open single-chair tickets ·{" "}
            {report.days.reduce((n, x) => n + x.unassigned, 0)} bookings to
            assign
          </strong>
          {report.days
            .filter((x) => x.bookings || x.legacySlots)
            .map((x) => (
              <div key={x.day}>
                <b>{dateText(x.day)}</b> · {x.bookings} bookings ·{" "}
                {x.unassigned} to assign · {x.legacySlots} old online slots
              </div>
            ))}
          <small>
            Only the selected dates were checked. Review other dates separately.
            Reschedule unassigned bookings and republish availability after
            switching. Existing records stay unchanged.
          </small>
        </div>
      )}
    </details>
  );
}
