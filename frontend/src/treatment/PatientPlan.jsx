import { useState } from "react";
import { Button, Field } from "../shared/UI";
import { money } from "../shared/api";
import { applyTemplate, total, selected } from "./plan";
import { PlanEditor } from "./PlanEditor";

export function PatientPlan({
  catalog,
  draft,
  today,
  replace,
  save,
  reviewed,
}) {
  const [error, fail] = useState("");
  const current = draft.treatment;
  const plans = (catalog.plans || []).filter(
    (t) => t.active || t.id === current?.id,
  );
  const options = [
    {
      value: "",
      label: current
        ? "Remove plan from this draft"
        : "Select a clinic treatment plan",
    },
    ...plans.map((x) => ({
      value: x.id,
      label:
        x.name +
        " · " +
        money(total(x.lines)) +
        (x.active ? "" : " · Archived"),
    })),
  ];
  function choose(id) {
    if (
      current &&
      !confirm(
        "Replace this plan's sittings, fees, medicines and investigations? Separately entered items stay in the draft.",
      )
    )
      return;
    fail("");
    try {
      replace(
        applyTemplate(
          draft,
          plans.find((x) => x.id === id),
          today,
          catalog,
        ),
      );
    } catch (e) {
      fail(e.message);
    }
  }
  return (
    <section id="treatment" className="card stack">
      <header>
        <h2>Treatment plan</h2>
        {current && <b>Patient copy</b>}
      </header>
      <Field
        label="Clinic template"
        optional
        options={options}
        value={current?.id || ""}
        onChange={(e) => choose(e.target.value)}
      />
      {!plans.length && (
        <small>Create a plan under Catalogue → Treatment plans.</small>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {current && (
        <>
          <div className="planPreview">
            <strong>
              {current.sessions.length} sittings ·{" "}
              {selected(current.lines).length} procedures ·{" "}
              {money(total(current.lines))}
            </strong>
            <small>
              {draft.rx.length} medicines · {draft.tests?.length || 0}{" "}
              investigations in this draft
            </small>
            <p>
              Edit medicines under Prescription and tests under Investigations.
              Changes apply to this patient only.
            </p>
          </div>
          <PlanEditor
            patient
            value={current}
            update={(treatment) => replace({ ...draft, treatment })}
            catalog={catalog}
          />
          <div className="row">
            <Button
              disabled={!reviewed || !selected(current.lines).length}
              onClick={save}
            >
              Save draft & review estimate
            </Button>
            <Button onClick={() => choose("")}>Remove plan</Button>
          </div>
          {!reviewed && (
            <small>Review the dictation before saving this plan.</small>
          )}
        </>
      )}
    </section>
  );
}
