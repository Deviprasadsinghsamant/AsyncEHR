import { OrderFields, ordered } from "../operations/OrderFields";
import { unanswered } from "../operations/order-rules";
import { Observations } from "./Observations";
import { Banner, Reconcile, PlanFields, SummaryFields } from "./EncounterTools";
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
import { DraftChanges } from "../quality/Compare";
import { VoiceNote, NoteReview } from "./VoiceNote";
import { RecordHistory } from "./RecordHistory";
import { Dental } from "./Dental";
import { Prescription } from "./Prescription";
import { Details } from "./Document";
import { VisitType, OngoingPlan, PatientInstructions } from "./Continuity";
import { Diagnoses } from "./Diagnoses";
import { OrderSets } from "./OrderSets";
import { Packages } from "./Packages";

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
  reload,
}) {
  voice = voice && (!p.form || p.form.voice);
  const general = ["general", "generic"].includes(p.form?.kind),
    labels = { ...fields, ...p.form?.fields };
  const flow = useConsultationFlow({ clinicLayout, catalog, form: p.form });
  const base = useRef(p.draft?.id || ""),
    last = useRef(0);
  const conflict = p.form && base.current !== (p.draft?.id || "");
  const [resolved, resolve] = useState(null);
  const [panel, setPanel] = useState("");
  const [missingComplaint, markMissing] = useState(false);
  function togglePanel(name) {
    if (!reviewed && (name === "voice" || name === "voiceOptions")) {
      setPanel("reviewNote");
      return;
    }
    setPanel((open) => (open === name ? "" : name));
  }
  const [draft, set] = useState(() => ({
    ...p.profile,
    teeth: [],
    rx: [],
    entry: entry?.id || "",
    ...(p.form?.fields?.intervalChanges
      ? { reviewVisit: !!p.form.reviewDefault }
      : {}),
    ...p.draft,
    ...(p.form ? { templateRevision: p.form.revision } : {}),
  }));
  const [status, note] = useState(
      p.draft ? "Saved " + clock(p.draft.at || entry?.updated) : "New draft",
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
    general,
    ai: assistant.data,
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
    general,
    options,
    context,
    select: selectContext,
    navigate: flow.navigate,
    hasCatalogue: !!catalog,
  };
  const kept = p.form?.private || [];
  // Private answers get their own block, so nobody types them in the wrong place.
  function privateFields(names) {
    const own = names.filter((k) => kept.includes(k));
    return (
      !!own.length && (
        <section className="privateBlock stack">
          <strong>
            <Icon name="lock" /> Private notes
          </strong>
          <small>
            Saved as a separate record that only you can open. They stay out of
            the visit record, the patient copy and the AI assistant.
          </small>
          {noteFields(own)}
        </section>
      )
    );
  }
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
            label={labels[name] + (name === "complaint" ? " *" : "")}
            maxLength={p.form?.fields[name] ? 1200 : 3000}
            multi
            value={
              (p.form?.fields[name]
                ? draft.specialtyFields?.[name]
                : draft[name]) || ""
            }
            onChange={(e) => {
              if (name === "complaint") markMissing(false);
              if (p.form?.fields[name])
                update("specialtyFields", {
                  ...draft.specialtyFields,
                  [name]: e.target.value,
                });
              else update(name, e.target.value);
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
  function applyVoice(result, dictated) {
    prior.current = { draft, status, dirty: dirty.current, context };
    selectContext("auto");

    const next = {
      ...draft,
      ...Object.fromEntries(
        Object.entries(result.fields).filter(
          ([k, v]) => fields[k] && v && !draft[k]?.trim(),
        ),
      ),
    };
    for (const k of Object.keys(p.form?.fields || {}))
      if (result.fields[k] && !draft.specialtyFields?.[k]?.trim())
        next.specialtyFields = {
          ...next.specialtyFields,
          [k]: result.fields[k],
        };
    set(next);
    setPanel("reviewNote");
    markMissing(false);
    assistant.review(next);
    const baseline = dictated
      ? Object.fromEntries(
          Object.keys(labels)
            .filter((k) => !(draft.specialtyFields?.[k] || draft[k])?.trim())
            .map((k) => [k, next.specialtyFields?.[k] || next[k] || ""]),
        )
      : null;
    transcript({ ...result, baseline });
    verify(false);
    dirty.current = true;
    note("Review dictation before saving");
  }
  function replace(next) {
    set(next);
    dirty.current = true;
    note("Unsaved changes");
  }
  function addTest(test) {
    if (
      test.trim() &&
      !tests.some((x) => x.toLowerCase() === test.trim().toLowerCase())
    )
      update("tests", [...tests, test.trim()]);
  }
  function update(k, v) {
    if (k === "profileResolution") {
      resolve(p.version);
      dirty.current = true;
      note("Unsaved changes");
      return;
    }
    set((old) => ({
      ...old,
      [k]: v,
      ...(k === "tests" && old.orderDetails
        ? { orderDetails: old.orderDetails.filter((x) => v.includes(x.name)) }
        : {}),
    }));
    dirty.current = true;
    note("Unsaved changes");
  }
  async function save(review = false) {
    if (saving.current || voiceBusy || assistant.working || !reviewed) return;
    if (conflict) {
      note("Conflict · reopen the latest draft");
      return;
    }
    if (!navigator.onLine) {
      note("Offline · changes in memory");
      return;
    }
    if (review && !draft.complaint?.trim()) {
      markMissing(true);
      setPanel("");
      flow.navigate("notes", "chief-complaint");
      return;
    }
    if (
      review &&
      p.form &&
      (p.escalation ||
        p.pending?.length ||
        (p.profileChanged && resolved !== p.version))
    ) {
      note("Review the alerts at the top before signing");
      document
        .querySelector(".visitContext")
        ?.scrollIntoView({ block: "start" });
      return;
    }
    if (
      review &&
      p.services &&
      ordered(draft, p.services, catalog, p.capabilities).some((item) =>
        unanswered(p.orderAlerts, item, draft),
      )
    ) {
      note("Answer the test warnings before signing");
      setPanel("");
      flow.navigate("investigations", "investigations");
      return;
    }
    saving.current = true;
    last.current = Date.now();
    note("Saving…");
    lock(true);
    try {
      const data = {
        ...draft,
        ...(p.services
          ? {
              orderDetails: ordered(draft, p.services, catalog, p.capabilities),
            }
          : {}),
        ...(p.form
          ? {
              intakeRevision: p.intakeRevision,
              profileResolution:
                p.profileChanged && resolved === p.version
                  ? "reviewed"
                  : undefined,
            }
          : {}),
        rx: draft.rx.map((line) => ({ ...line, id: line.medicine.id })),
      };
      const r = await write("save", data);
      base.current = r.draft;
      resolve(null);
      dirty.current = false;
      note("Saved " + clock(r.saved));
      if (review) show(r.draft);
    } catch (e) {
      note(
        !navigator.onLine
          ? "Offline · changes in memory"
          : e.status === 409
            ? "Conflict · refresh clinical data"
            : "Unsaved · " + e.message,
      );
      throw e;
    } finally {
      saving.current = false;
      lock(false);
    }
  }
  const auto = useRef();
  auto.current = () => {
    if (
      dirty.current &&
      !review &&
      !conflict &&
      Date.now() - last.current >= 8000
    )
      safe(save)();
  };
  const section = useRef(flow.current.id);
  useEffect(() => {
    if (!p.form) return;
    if (section.current !== flow.current.id) auto.current();
    section.current = flow.current.id;
    const idle = setTimeout(() => auto.current(), 15000);
    return () => clearTimeout(idle);
  }, [draft, flow.current.id, reviewed]);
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
      {p.form && (
        <>
          <Banner
            p={p}
            entry={entry}
            status={status}
            reload={safe(reload)}
            dirty={dirty}
          />
          {conflict && (
            <p role="alert" className="error">
              Another session changed this draft. Copy your unsaved changes
              before reopening the visit.
            </p>
          )}
          {p.profileChanged && (
            <Reconcile
              p={p}
              draft={{ ...draft, profileResolution: resolved === p.version }}
              update={update}
            />
          )}
        </>
      )}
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
        <RecordHistory p={p} doctor read={read} write={write} />
      </section>
      {panel === "voiceInfo" && (
        <Modal title="Voice & AI is off" close={() => setPanel("")}>
          <p>
            Voice assistance is unavailable for this visit. Continue with manual
            notes or contact the clinic administrator. No audio or chart has
            been sent.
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
          assistant={assistant}
          fields={labels}
          previous={{
            ...prior.current.draft,
            ...prior.current.draft.specialtyFields,
          }}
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
                    : options.reviewedByAI
                      ? "Suggestions · AI & clinic"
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
            {p.form?.fields?.intervalChanges && (
              <VisitType draft={draft} update={update} />
            )}
            {noteFields(["complaint", "history", "allergies", "current"])}
            {p.form?.fields?.intervalChanges &&
              (draft.reviewVisit ||
                ["intervalChanges", "monitoring", "tolerance", "barriers"].some(
                  (k) => draft.specialtyFields?.[k],
                )) && (
                <>
                  <strong>General medicine follow-up</strong>
                  {noteFields([
                    "intervalChanges",
                    "monitoring",
                    "tolerance",
                    "barriers",
                  ])}
                  {!draft.reviewVisit && (
                    <small>
                      Your follow-up entries are retained. Clear the fields to
                      omit them.
                    </small>
                  )}
                </>
              )}
            {p.form?.kind === "general" &&
              noteFields(["symptomCourse", "systemsReview"])}
            {p.form?.specialtyForm && (
              <>
                <strong>{p.form.specialtyForm}</strong>
                {noteFields(
                  p.form.order.filter(
                    (k) => !p.form.examFields.includes(k) && !kept.includes(k),
                  ),
                )}
                {privateFields(
                  p.form.order.filter((k) => !p.form.examFields.includes(k)),
                )}
              </>
            )}
          </section>
        </VisitPage>
        <VisitPage flow={flow} id="assessment">
          <section className="card stack">
            <h2>Assessment &amp; advice</h2>
            {p.form?.kind === "general" &&
              noteFields(["systemsExam", "problems"])}
            {p.form?.specialtyForm && (
              <>
                <strong>{p.form.specialtyForm} examination</strong>
                {noteFields(p.form.examFields.filter((k) => !kept.includes(k)))}
                {privateFields(p.form.examFields)}
              </>
            )}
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
          <Diagnoses
            items={draft.diagnoses}
            update={(items) => update("diagnoses", items)}
            list={catalog?.diagnoses || []}
            earlier={p.coded}
            reporting={p.reporting}
            notes={draft.assessment}
          />
          <OrderSets
            {...{ catalog, draft }}
            services={p.services}
            replace={replace}
          />
          {p.form && (
            <>
              {general && <OngoingPlan {...{ p, draft, update, today }} />}
              <PlanFields {...{ p, draft, update, today }} />
              <SummaryFields {...{ p, draft, update, fields }} />
            </>
          )}
          <PatientInstructions {...{ draft, update, today }} />
          {voiceDraft && reviewed && (
            <details className="card">
              <summary>Reviewed dictation</summary>
              <p>{voiceDraft.transcript}</p>
              {voiceDraft.baseline && (
                <DraftChanges
                  before={voiceDraft.baseline}
                  after={draft}
                  labels={labels}
                />
              )}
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
          {p.capabilities?.["care.plans"] === false && !draft.treatment ? (
            <small>
              New treatment templates are unavailable. Continue existing courses
              from Progress.
            </small>
          ) : (
            catalog && (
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
            )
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
            {p.services && p.capabilities?.["diagnostics.order"] === false ? (
              <small>
                New diagnostic orders are paused. Existing results remain
                available.
              </small>
            ) : (
              <>
                {" "}
                {p.services?.length > 0 && (
                  <details>
                    <summary>Facility services · {p.services.length}</summary>
                    <div className="row">
                      {p.services.map((x) => (
                        <Button
                          key={x.code}
                          icon="plus"
                          disabled={tests.includes(x.name)}
                          onClick={() => addTest(x.name)}
                        >
                          {x.name} · {x.category}
                        </Button>
                      ))}
                    </div>
                  </details>
                )}
                <Packages
                  offered={p.packages}
                  draft={draft}
                  replace={replace}
                />
                <TestPicker
                  {...{ catalog, write }}
                  items={tests}
                  add={addTest}
                />
                <SuggestionPanel {...assist} items={tests} add={addTest} />
              </>
            )}
            {p.services ? (
              <OrderFields
                capabilities={p.capabilities}
                draft={draft}
                update={update}
                catalog={catalog}
                services={p.services}
                alerts={p.orderAlerts}
              />
            ) : (
              tests.map((t) => (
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
              ))
            )}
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
              if (conflict)
                throw Error(
                  "Refresh before discarding another session’s work.",
                );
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
                recallDue: d.recallDue || undefined,
              });
            }}
          >
            {p.form && (
              <>
                <strong>
                  {entry?.token} · {p.duty} · {p.location} · Form v
                  {p.form.revision}
                </strong>
                <small>
                  Chart {p.id.slice(-8).toUpperCase()} · Phone ending{" "}
                  {p.phone.slice(-4)}
                </small>
                <h3>Patient copy</h3>
                <Details
                  data={{
                    ...Object.fromEntries(
                      (
                        draft.patientFields ||
                        (general
                          ? ["complaint", "advice", "followUp"]
                          : p.form.summary)
                      ).map((k) => [k, draft[k]]),
                    ),
                    instructions: draft.instructions,
                    rx: draft.rx,
                    tests,
                    teeth: draft.teeth,
                  }}
                />
                <h3>Full clinical record</h3>
                {!!p.observations.length && (
                  <Observations values={p.observations} pending={p.pending} />
                )}
              </>
            )}
            {p.services && tests.length > 0 && (
              <>
                <h3>Orders on signing</h3>
                <Details
                  data={{
                    orders: ordered(draft, p.services, catalog, p.capabilities),
                  }}
                />
              </>
            )}
            <Details
              data={{
                ...draft,
                specialtyFields: Object.fromEntries(
                  Object.entries(draft.specialtyFields || {}).filter(
                    ([k]) => !kept.includes(k),
                  ),
                ),
              }}
              labels={p.form?.fields}
            />
            {kept.some((k) => draft.specialtyFields?.[k]?.trim()) && (
              <>
                <h3>Private notes · only you can open these</h3>
                <Details
                  data={Object.fromEntries(
                    kept.map((k) => [k, draft.specialtyFields?.[k]]),
                  )}
                  labels={p.form.fields}
                />
              </>
            )}
            {draft.carePlan?.due ? (
              <p className="notice">
                Team follow-up · {draft.carePlan.due} ·{" "}
                {draft.carePlan.teamTask}
              </p>
            ) : (
              <>
                <Field
                  name="recallDue"
                  type="date"
                  min={today}
                  optional
                  label="Team follow-up reminder · optional"
                />
                <small>
                  Creates a task when you sign. No appointment is booked.
                </small>
              </>
            )}
            <p className="notice">
              {draft.rx.length
                ? "By signing, I confirm the chart and have checked indications, allergies, interactions, contraindications, doses and directions."
                : "By signing, I confirm that I have reviewed this chart."}
            </p>
            {!demo &&
              (general ? !staff.registration : draft.rx.length > 0) &&
              (staff.registration ? (
                <small>
                  {staff.name} · Registration {staff.registration}
                </small>
              ) : general && staff.directoryScope !== "*" ? (
                <p role="alert">
                  Ask your administrator to record your medical registration
                  before signing.
                </p>
              ) : (
                <>
                  <Field
                    name="registration"
                    label={
                      general
                        ? "Medical council registration number"
                        : "Dental council registration number"
                    }
                    maxLength={80}
                    placeholder="As shown on your registration certificate"
                  />
                  <small>
                    Saved once to your profile and printed on prescriptions.
                  </small>
                </>
              ))}
          </Form>
        </Modal>
      )}
    </>
  );
}
