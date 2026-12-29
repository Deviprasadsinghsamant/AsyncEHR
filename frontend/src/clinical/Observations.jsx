import { dateText, clock } from "../shared/api";
import { Button } from "../shared/UI";
import "./outpatient.css";
export function Observations({ values = [], correct, pending = [] }) {
  const replaced = new Set(values.map((x) => x.supersedes));
  return (
    <div className="stack observations">
      {values.length === 0 && <small>No measurements recorded.</small>}
      {[...values].reverse().map((x) => (
        <article key={x.id} className="line">
          <div className="grow">
            <strong>
              {x.code} ·{" "}
              {x.skipped ? "Skipped · " + x.skipped : x.value + " " + x.unit}
            </strong>
            {x.flag && (
              <span className="tag urgent">
                {pending.includes(x.id)
                  ? "Flagged · Awaiting review"
                  : "Flagged · Reviewed"}
              </span>
            )}
            <small>
              {dateText(x.observed.slice(0, 10))} · {clock(x.observed)} IST ·{" "}
              {x.author} {[x.site, x.method].filter(Boolean).join(" · ")}
            </small>
            {replaced.has(x.id) && <small>Superseded by a correction</small>}
            {x.correction && <small>Correction · {x.correction}</small>}
          </div>
          {correct && !replaced.has(x.id) && (
            <Button onClick={() => correct(x)}>Correct</Button>
          )}
        </article>
      ))}
    </div>
  );
}
