import { useState } from "react";
import { Button, Field } from "../shared/UI";

export default function QueueBudget({ current, save, busy }) {
  const [values, set] = useState({
    hours: 8,
    desks: 2,
    screens: 1,
    patients: 20,
    minutes: 15,
  });
  const { hours, desks, screens, patients, minutes } = values;
  const estimate = (low) =>
    Math.ceil(
      hours * screens * 240 * 5 +
        hours * desks * (low ? 30 : 60) * 8 +
        patients * (low ? 1 : Math.ceil((minutes * 60) / 25)) * 5,
    ).toLocaleString("en-IN");
  return (
    <details className="card">
      <summary>Queue refresh · {current ? "Lower reads" : "Automatic"}</summary>
      <div className="stack">
        <p>
          Lower reads keeps the TV on a 15-second cycle. Staff desks refresh
          every two minutes. Patients tap Refresh for changes after opening My
          queue.
        </p>
        <div className="grid">
          {Object.entries({
            hours: "Hours open",
            desks: "Open desks",
            screens: "Two-room TVs",
            patients: "Patient queue visits",
            minutes: "Minutes per visit",
          }).map(([k, label]) => (
            <Field
              key={k}
              label={label}
              name={k}
              type="number"
              min={0}
              max={k === "hours" ? 24 : 1440}
              value={values[k]}
              onChange={(e) =>
                set({
                  ...values,
                  [k]:
                    e.target.value === ""
                      ? ""
                      : Math.max(
                          0,
                          Math.min(
                            Number(e.target.max),
                            Number(e.target.value),
                          ),
                        ),
                })
              }
            />
          ))}
        </div>
        <strong>Estimated reads per day</strong>
        <div>
          Automatic · {estimate(false)} <br />
          Lower reads · {estimate(true)}
        </div>
        <small>
          Based on the two-room pilot. Includes scheduled queue refreshes and
          one initial patient check. Manual refreshes, retries, other work and
          writes are extra. All clinics share project limits.
        </small>
        <Button disabled={busy} onClick={() => save(!current)}>
          {current ? "Restore automatic refresh" : "Use lower reads"}
        </Button>
      </div>
    </details>
  );
}
