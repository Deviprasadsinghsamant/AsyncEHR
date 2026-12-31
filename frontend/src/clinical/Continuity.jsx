import { Button, Field } from "../shared/UI";
import { dateText } from "../shared/api";
import "./continuity.css";

export function VisitType({ draft, update }) {
  return (
    <div
      className="reviewMode"
      role="group"
      aria-label="General medicine template"
    >
      {["Standard visit", "Follow-up visit"].map((x, i) => (
        <Button
          key={x}
          aria-pressed={Boolean(draft.reviewVisit) === !!i}
          primary={Boolean(draft.reviewVisit) === !!i}
          onClick={() => update("reviewVisit", !!i)}
        >
          {x}
        </Button>
      ))}
    </div>
  );
}
const labels = {
  problem: "Problem being followed",
  goal: "Care goal",
  progress: "Progress since last review",
  actions: "Agreed actions",
};
export function OngoingPlan({ p, draft, update, today }) {
  const current = p.carePlan;
  const edit = draft.carePlan;
  const outstanding = ["Open", "Acknowledged"].includes(current?.taskState);
  if (!current && !edit && p.capabilities?.["care.plans"] === false)
    return null;
  function start() {
    const {
      problem = "",
      goal = "",
      progress = "",
      actions = "",
      state = "Active",
      revision = 0,
    } = current || {};
    update("carePlan", {
      problem,
      goal,
      progress,
      actions,
      state,
      revision,
      carryReminder: outstanding,
      due: outstanding ? current.due : "",
      teamTask: outstanding ? current.teamTask : "",
    });
  }
  const set = (key, value) => update("carePlan", { ...edit, [key]: value });
  return (
    <section className="card stack ongoingPlan">
      <div className="continuityHead">
        <div>
          <h2>Ongoing care plan</h2>
          <small>{p.duty} · Clinical team only</small>
        </div>
        <Button
          onClick={() => {
            if (!edit) start();
            else if (
              confirm(
                "Discard these plan edits and keep the previous signed version?",
              )
            )
              update("carePlan", null);
          }}
        >
          {edit
            ? "Discard plan edits"
            : current
              ? "Update plan"
              : "Start a plan"}
        </Button>
      </div>
      {current && (
        <>
          <small>
            Version {current.revision} · {current.author} ·{" "}
            {dateText(current.updated)} · {current.state}
          </small>
          {!edit && (
            <dl className="followGrid">
              {Object.entries(labels).map(
                ([k, title]) =>
                  current[k] && (
                    <div key={k}>
                      <dt>{title}</dt>
                      <dd>{current[k]}</dd>
                    </div>
                  ),
              )}
            </dl>
          )}
          {current.taskState && (
            <div className="notice">
              {current.taskState} · {dateText(current.due)} · {current.teamTask}
            </div>
          )}
        </>
      )}
      {edit && (
        <>
          {edit.revision !== (current?.revision || 0) && (
            <p role="alert">
              A newer plan is available. Compare it before discarding your local
              edits.
            </p>
          )}
          <div className="followGrid">
            {Object.entries(labels).map(([k, title]) => (
              <Field
                key={k}
                optional
                multi
                label={title}
                value={edit[k]}
                maxLength={1000}
                onChange={(e) => set(k, e.target.value)}
              />
            ))}
            <Field
              label="Plan status"
              options={["Active", "On hold", "Completed"]}
              value={edit.state}
              onChange={(e) => set("state", e.target.value)}
            />
            {!outstanding && (
              <Field
                label="Team follow-up date · optional"
                optional
                type="date"
                min={today}
                value={edit.due}
                onChange={(e) => set("due", e.target.value)}
              />
            )}
          </div>
          {outstanding ? (
            <small>
              The existing reminder stays open. Resolve it in Pending actions
              before scheduling another.
            </small>
          ) : (
            <>
              <Field
                optional
                label="Team task · optional"
                maxLength={1000}
                value={edit.teamTask}
                onChange={(e) => set("teamTask", e.target.value)}
              />
              <small>
                Enter both a task and date to create a follow-up in Pending
                actions when you sign.
              </small>
            </>
          )}
          <small>
            Signing saves this version. Previous versions remain in the signed
            visits.
          </small>
        </>
      )}
    </section>
  );
}
export function PatientInstructions({ draft, update, today }) {
  const values = draft.instructions || {};
  const set = (key, value) =>
    update("instructions", { ...values, [key]: value });
  return (
    <details className="card patientInstructions">
      <summary>Patient instructions · English / हिन्दी</summary>
      <div className="stack">
        <small>
          These optional instructions appear only in the visit summary after
          release. Write each language you want to share.
        </small>
        {draft.carePlan?.goal?.trim() && !values.goal && (
          <Button
            onClick={() => set("goal", draft.carePlan.goal)}
            disabled={draft.carePlan.goal.length > 600}
          >
            Copy clinical goal into the patient summary
          </Button>
        )}
        <div className="followGrid">
          {Object.entries({
            nextStep: "Next step",
            nextStepHi: "अगला कदम",
            goal: "Care goal",
            goalHi: "देखभाल का लक्ष्य",
          }).map(([k, label]) => (
            <Field
              key={k}
              lang={k.endsWith("Hi") ? "hi" : "en"}
              optional
              multi
              label={label}
              maxLength={600}
              value={values[k] || ""}
              onChange={(e) => set(k, e.target.value)}
            />
          ))}
        </div>
        <Field
          label="Suggested review date · does not book an appointment"
          type="date"
          min={today}
          optional
          value={values.reviewDate || ""}
          onChange={(e) => set("reviewDate", e.target.value)}
        />
      </div>
    </details>
  );
}
