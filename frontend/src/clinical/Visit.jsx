import { useChartAssistant } from "./ChartAssistant";
import {
  ConsultationTools,
  SectionMenu,
  VisitPage,
  useConsultationFlow,
} from "./ConsultationFlow";
import { Icon } from "../shared/Icon";
import { PatientPlan } from "../treatment/PatientPlan";
import { SuggestionLinks, SuggestionPanel } from "./SuggestionPanel";
import { optionsFor } from "./suggestions";
import { useEffect, useState, useRef } from "react";
import { TestPicker } from "./TestPicker";
import { Button, Field, Form, Modal } from "../shared/UI";
import { clock } from "../shared/api";
import { VoiceNote, NoteReview } from "./VoiceNote";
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
  followUp: "Follow-up",
};
export function Visit({
  p,
  staff,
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
  clinicLayout,
  saveLayout,
}) {
  const flow = useConsultationFlow({ clinicLayout, catalog });
  const [panel, setPanel] = useState("");
  const [missingComplaint, markMissing] = useState(false);
  function togglePanel(name) {
    if (!reviewed && (name === "voice" || name === "voiceOptions")) {
      setPanel("reviewNote");
      return;
    }
    setPanel((open) => (open === name ? "" : name));
  }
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
  const voiceBusy = panel === "voice" || panel === "voiceOptions";
  const [voiceDraft, transcript] = useState(),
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
    age: p.ageAt === today ? p.age : undefined,
    today,
    context,
  });
  const blocked = busy || voiceBusy || assistant.working;
  const assist = {
    options,
    context,
    select: selectContext,
    navigate: flow.navigate,
    hasCatalogue: !!catalog,
  };
  function noteFields(names) {
    return (
      <div className="grid">
        {names.map((name) => (
          <Field
            key={name}
            name={name}
            optional={name !== "complaint"}
            id={name === "complaint" ? "chief-complaint" : undefined}
            aria-invalid={
              (name === "complaint" && missingComplaint) || undefined
            }
            label={fields[name] + (name === "complaint" ? " *" : "")}
            maxLength={3000}
            multi
            value={draft[name] || ""}
            onChange={(e) => {
              if (name === "complaint") markMissing(false);
              update(name, e.target.value);
            }}
          />
        ))}
      </div>
    );
  }
  const prior = useRef();
  function discardNote() {
    if (
      !confirm(
        "Restore the draft to its state before analysis? Changes made after analysis will be removed.",
      )
    )
      return;
    assistant.clear();
    setPanel("");
    markMissing(false);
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
    setPanel("reviewNote");
    markMissing(false);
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
      markMissing(true);
      setPanel("");
      flow.navigate("notes", "chief-complaint");
      return;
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
      <ConsultationTools
        {...{ flow, clinicLayout, saveLayout, voice, panel, blocked }}
        onPanel={togglePanel}
        historyCount={p.timeline.length}
      />
      <section className="card stack visitAux" hidden={panel !== "history"}>
        <header>
          <h2>Past records and consultations</h2>
          <Button
            icon="close"
            aria-label="Close history"
            onClick={() => setPanel("")}
          />
        </header>
        <RecordHistory p={p} doctor read={read} />
      </section>
      {panel === "voiceInfo" && (
        <Modal title="Voice & AI is off" close={() => setPanel("")}>
          <p>
            Groq dictation is not configured on this server. Continue with
            manual notes or contact the clinic administrator. No audio or chart
            has been sent.
          </p>
        </Modal>
      )}
      {voice && voiceBusy && (
        <VoiceNote
          {...{ demo, p, assistant }}
          mode={panel}
          onDraft={applyVoice}
          close={() => setPanel("")}
        />
      )}
      {voiceDraft && !reviewed && panel === "reviewNote" && (
        <NoteReview
          note={voiceDraft}
          {...{ assistant, fields }}
          previous={prior.current.draft}
          close={() => setPanel("")}
          discard={discardNote}
          accept={() => {
            verify(true);
            prior.current = null;
            setPanel("");
            note("Unsaved changes");
          }}
        />
      )}
      {voiceDraft && (
        <div className="aiSummary">
          {!reviewed && (
            <Button primary onClick={() => setPanel("reviewNote")}>
              Review AI draft
            </Button>
          )}
          {assistant.working ? (
            <small role="status">Checking the chart…</small>
          ) : (
            <>
              <small>
                {assistant.error
                  ? "Chart review unavailable"
                  : assistant.stale
                    ? "Draft changed since analysis"
                    : options.reviewedByGroq
                      ? "Suggestions · Groq & clinic"
                      : "Clinic & dictated options"}
              </small>
              <div>
                {catalog && (
                  <Button onClick={() => flow.navigate("prescription")}>
                    Medicines · {options.medicines.length}
                  </Button>
                )}
                <Button onClick={() => flow.navigate("investigations")}>
                  Tests &amp; imaging · {options.tests.length}
                </Button>
              </div>
            </>
          )}
        </div>
      )}
      <SectionMenu flow={flow} blocked={blocked} />
      <fieldset className="stack visitFields" disabled={blocked}>
        <VisitPage flow={flow} id="notes">
          <section id="notes" className="stack card">
            <header>
              <h2>Consultation notes</h2>
              <small>{status}</small>
            </header>
            {entry && entry.id !== draft.entry && (
              <p className="notice">
                This draft belongs to an earlier consultation. Review it before
                continuing.
              </p>
            )}
            {missingComplaint && (
              <p role="alert" className="error">
                Enter the chief complaint before signing.
              </p>
            )}
            {noteFields(["complaint", "history", "allergies", "current"])}
          </section>
        </VisitPage>
        <VisitPage flow={flow} id="assessment">
          <section className="card stack">
            <h2>Assessment &amp; advice</h2>
            {noteFields(["exam", "assessment", "plan", "advice"])}
            <Field
              label="Follow-up · optional"
              name="followUp"
              optional
              maxLength={300}
              value={draft.followUp || ""}
              onChange={(e) => update("followUp", e.target.value)}
            />
          </section>
          {voiceDraft && reviewed && (
            <details className="card">
              <summary>Reviewed dictation</summary>
              <p>{voiceDraft.transcript}</p>
            </details>
          )}
          {(!voiceDraft || reviewed) && (
            <section className="card stack">
              <h2>Clinical suggestions</h2>
              <SuggestionLinks {...assist} />
            </section>
          )}
        </VisitPage>
        <VisitPage flow={flow} id="treatment">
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
        </VisitPage>
        <VisitPage flow={flow} id="teeth">
          <Dental
            existing={p.findings}
            items={draft.teeth}
            update={(items) => update("teeth", items)}
          />
        </VisitPage>
        <VisitPage flow={flow} id="prescription">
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
        </VisitPage>
        <VisitPage flow={flow} id="investigations">
          <section className="card stack" id="investigations">
            <h2>Investigations</h2>
            <TestPicker {...{ catalog, write }} items={tests} add={addTest} />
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
          </section>
        </VisitPage>
        <div className="toolbar row">
          <small className="visitStatus">
            <strong title={p.name}>{p.name}</strong>
            <span>{status}</span>
          </small>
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
          <Button
            disabled={!reviewed}
            primary={!flow.steps || !flow.next}
            onClick={safe(() => save(true))}
          >
            Review &amp; sign
          </Button>
          {flow.steps && flow.next && (
            <button
              className="btn primary nextPage"
              type="button"
              onClick={() => flow.navigate(flow.next.id)}
            >
              Next · {flow.next.label}
              <Icon name="next" />
            </button>
          )}
        </div>
      </fieldset>
      {review && (
        <Modal title={"Review · " + p.name} close={() => show(null)}>
          <Form
            label={draft.rx.length ? "Sign prescription" : "Sign visit"}
            submit={async (d) => {
              await write("sign", {
                draft: review,
                reviewed: true,
                manual: draft.rx.length > 0,
                registration: d.registration,
              });
            }}
          >
            <Details data={draft} />
            <p className="notice">
              {draft.rx.length
                ? "By signing, I confirm the chart and have checked indications, allergies, interactions, contraindications, doses and directions."
                : "By signing, I confirm that I have reviewed this chart."}
            </p>
            {!demo &&
              draft.rx.length > 0 &&
              (staff.registration ? (
                <small>
                  {staff.name} · Registration {staff.registration}
                </small>
              ) : (
                <>
                  <Field
                    name="registration"
                    label="Dental council registration number"
                    maxLength={80}
                    placeholder="As shown on your registration certificate"
                  />
                  <small>
                    Saved once to your dentist profile and printed on
                    prescriptions.
                  </small>
                </>
              ))}
          </Form>
        </Modal>
      )}
    </>
  );
}
