import { ChartAssistant, useChartAssistant } from "./ChartAssistant";
import { PatientPlan } from "../treatment/PatientPlan";
import { SuggestionLinks, SuggestionPanel } from "./SuggestionPanel";
import { optionsFor } from "./suggestions";
import { useEffect, useState, useRef } from "react";
import { Button, Field, Form, Modal, Check } from "../shared/UI";
import { clock } from "../shared/api";
import { VoiceNote, Suggestions } from "./VoiceNote";
import { RecordHistory } from "./RecordHistory";
import { Dental } from "./Dental";
import { Prescription } from "./Prescription";
import { Details } from "./Document";

const fields = {
  complaint: "Chief complaint",
  history: "Health history",
  allergies: "Allergies",
  current: "Current medication",
  exam: "Examination",
  assessment: "Assessment",
  plan: "Treatment plan",
  advice: "Advice",
};
export function Visit({
  p,
  entry,
  write,
  read,
  catalog,
  demo,
  dirty,
  change,
  safe,
  voice,
  today,
}) {
  const [draft, set] = useState(
    () =>
      p.draft || { ...p.profile, teeth: [], rx: [], entry: entry?.id || "" },
  );
  const [status, note] = useState(
      p.draft ? "Saved " + clock(p.draft.at) : "New draft",
    ),
    [review, show] = useState(),
    [busy, lock] = useState(false);
  const saving = useRef(false);
  const [voiceBusy, recording] = useState(false),
    [voiceDraft, transcript] = useState(),
    [reviewed, verify] = useState(true),
    [suggestion, suggest] = useState();
  const tests = draft.tests || [];
  const [context, selectContext] = useState("auto");
  const assistant = useChartAssistant(p, draft, voice, write);
  const options = optionsFor({
    groq: assistant.data,
    draft,
    catalog,
    note: voiceDraft,
    dob: p.dob,
    today,
    context,
  });
  const assist = { options, context, select: selectContext };
  const prior = useRef();
  function discardNote() {
    if (
      !confirm(
        "Restore the draft to its state before analysis? Changes made after analysis will be removed.",
      )
    )
      return;
    assistant.clear();
    set(prior.current.draft);
    selectContext(prior.current.context);
    note(prior.current.status);
    dirty.current = prior.current.dirty;
    verify(true);
    transcript(null);
    suggest(null);
  }
  function applyVoice(result) {
    prior.current = { draft, status, dirty: dirty.current, context };
    selectContext("auto");

    const next = {
      ...draft,
      ...Object.fromEntries(
        Object.entries(result.fields).filter(
          ([k, v]) => v && !draft[k]?.trim(),
        ),
      ),
    };
    set(next);
    assistant.review(next);
    transcript(result);
    verify(false);
    dirty.current = true;
    note("Review dictation before saving");
  }
  function addTest(test) {
    if (
      test.trim() &&
      !tests.some((x) => x.toLowerCase() === test.trim().toLowerCase())
    )
      update("tests", [...tests, test.trim()]);
  }
  function update(k, v) {
    set((old) => ({ ...old, [k]: v }));
    dirty.current = true;
    note("Unsaved changes");
  }
  async function save(review = false) {
    if (saving.current || voiceBusy || assistant.working || !reviewed) return;
    if (review && !draft.complaint?.trim()) {
      document.getElementById("chief-complaint")?.focus();
      throw Error("Enter the chief complaint before signing.");
    }
    saving.current = true;
    lock(true);
    try {
      const data = {
        ...draft,
        rx: draft.rx.map((line) => ({ ...line, id: line.medicine.id })),
      };
      const r = await write("save", data);
      dirty.current = false;
      note("Saved " + clock(r.saved));
      if (review) show(r.draft);
    } finally {
      saving.current = false;
      lock(false);
    }
  }
  const auto = useRef();
  auto.current = () => {
    if (dirty.current) safe(save)();
  };
  useEffect(() => {
    const timer = setInterval(() => auto.current(), 60000);
    const guard = (e) => {
      if (dirty.current) {
        e.preventDefault();
        e.returnValue = true;
      }
    };
    window.addEventListener("beforeunload", guard);
    return () => {
      clearInterval(timer);
      window.removeEventListener("beforeunload", guard);
    };
  }, []);
  return (
    <>
      <nav className="visitNav" aria-label="Consultation sections">
        {[
          ["notes", "Notes"],
          ...(catalog ? [["treatment", "Plan"]] : []),
          ["teeth", "Dental chart"],
          ...(catalog ? [["prescription", "Prescription"]] : []),
          ["investigations", "Tests"],
        ].map(([id, label]) => (
          <button
            type="button"
            key={id}
            onClick={() =>
              document.getElementById(id)?.scrollIntoView({ block: "start" })
            }
          >
            {label}
          </button>
        ))}
      </nav>
      <details className="card history">
        <summary>
          Past health records and consultations ({p.timeline.length})
        </summary>
        <RecordHistory p={p} doctor read={read} />
      </details>
      {voice && (
        <ChartAssistant
          p={p}
          assistant={assistant}
          disabled={busy || voiceBusy}
        />
      )}
      {!reviewed ||
      busy ||
      assistant.working ||
      (voice && !assistant.allowed) ? null : (
        <VoiceNote
          enabled={voice}
          demo={demo}
          patient={p.id}
          onDraft={applyVoice}
          onBusy={recording}
        />
      )}
      <fieldset
        className="stack"
        disabled={busy || voiceBusy || assistant.working}
      >
        <Suggestions
          note={voiceDraft}
          discard={discardNote}
          reviewed={reviewed}
          accept={() => {
            verify(true);
            prior.current = null;
            note("Unsaved changes");
          }}
        >
          <SuggestionLinks {...assist} />
        </Suggestions>
        <section id="notes" className="stack card">
          <header>
            <h2>Consultation</h2>
            <small>{status}</small>
          </header>
          {entry && entry.id !== draft.entry && (
            <p className="notice">
              This draft belongs to an earlier consultation. Review it before
              continuing.
            </p>
          )}
          <div className="grid">
            {Object.entries(fields).map(([name, label]) => (
              <Field
                key={name}
                {...{ name, label }}
                optional={name !== "complaint"}
                id={name === "complaint" ? "chief-complaint" : undefined}
                label={label + (name === "complaint" ? " *" : "")}
                maxLength={3000}
                multi
                value={draft[name] || ""}
                onChange={(e) => update(name, e.target.value)}
              />
            ))}
          </div>
        </section>
        {!voiceDraft && (
          <section className="card stack">
            <h2>Clinical suggestions</h2>
            <SuggestionLinks {...assist} />
          </section>
        )}
        {catalog && (
          <PatientPlan
            catalog={catalog}
            draft={draft}
            today={today}
            reviewed={reviewed}
            replace={(next) => {
              set(next);
              dirty.current = true;
              note("Unsaved changes");
            }}
            save={safe(async () => {
              await save();
              if (!dirty.current) change("Estimate");
            })}
          />
        )}
        <Dental
          existing={p.findings}
          items={draft.teeth}
          update={(items) => update("teeth", items)}
        />
        {catalog && (
          <Prescription
            items={draft.rx}
            update={(items) => update("rx", items)}
            {...{ catalog, write, suggestion }}
          >
            <SuggestionPanel
              {...assist}
              medication
              catalog={catalog}
              items={draft.rx}
              add={suggest}
              write={write}
            />
          </Prescription>
        )}
        <section className="card stack" id="investigations">
          <h2>Investigations</h2>
          <SuggestionPanel {...assist} items={tests} add={addTest} />
          {tests.map((t) => (
            <div key={t} className="line">
              <strong className="grow">{t}</strong>
              <Button
                onClick={() =>
                  update(
                    "tests",
                    tests.filter((x) => x !== t),
                  )
                }
              >
                Remove
              </Button>
            </div>
          ))}
          <Form
            className="row"
            label="Add test"
            submit={(d, f, t) => {
              addTest(d.test);
              t.reset();
            }}
          >
            <Field name="test" label="Test name" maxLength={120} />
          </Form>
        </section>
        <div className="toolbar row">
          <small>{status}</small>
          <Button
            onClick={safe(async () => {
              if (!confirm("Discard this draft?")) return;
              if (p.draft) await write("discard");
              dirty.current = false;
              change("Timeline");
            })}
          >
            Discard
          </Button>
          <Button disabled={!reviewed} onClick={safe(() => save())}>
            Save draft
          </Button>
          <Button disabled={!reviewed} primary onClick={safe(() => save(true))}>
            Review & sign
          </Button>
        </div>
      </fieldset>
      {review && (
        <Modal title={"Review · " + p.name} close={() => show(null)}>
          <Form
            label="Sign visit"
            submit={async (d) => {
              await write("sign", {
                draft: review,
                reviewed: true,
                manual: !!d.manual,
                confirmation: d.confirmation,
              });
              change("Timeline");
            }}
          >
            <Details data={draft} />
            <Check name="reviewed">
              I reviewed the chart and confirm this visit.
            </Check>
            {!!draft.rx.length && (
              <Check name="manual">
                I checked indications, allergies, interactions,
                contraindications, dosage and directions.
              </Check>
            )}
            {!demo && (
              <Field
                name="confirmation"
                label="Confirm staff password"
                type="password"
              />
            )}
          </Form>
        </Modal>
      )}
    </>
  );
}
