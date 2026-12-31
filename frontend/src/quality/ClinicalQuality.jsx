import { useRef, useState } from "react";
import { api, uuid } from "../shared/api";
import { Button, Field, Form } from "../shared/UI";
import { Compare } from "./Compare";
import "./quality.css";

const endpoint = "v2/clinical-quality";
function labels(keys) {
  return keys.map((key) =>
    key.replace(/([A-Z])/g, " $1").replace(/^./, (c) => c.toUpperCase()),
  );
}
function time(value) {
  return (
    new Date(value).toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      dateStyle: "medium",
      timeStyle: "short",
    }) + " IST"
  );
}
function Template({ view, save }) {
  const { decision, form, canReview, latest } = view;
  const [request, change] = useState(false);
  const active = form.kind !== "unpublished";
  const title =
    decision?.decision || (active ? "Awaiting review" : "Unpublished");
  return (
    <div className="stack">
      <div className="cqHeading">
        <h3>Template · v{form.revision}</h3>
        <span className="cqTag">{title}</span>
      </div>
      <dl className="cqList">
        <div>
          <dt>Sections</dt>
          <dd>{labels(form.pages).join(" → ")}</dd>
        </div>
        <div>
          <dt>Specialty fields</dt>
          <dd>{Object.values(form.fields).join(" · ") || "Standard fields"}</dd>
        </div>
        <div>
          <dt>Required to sign</dt>
          <dd>{labels(form.requiredOnSign).join(", ")}</dd>
        </div>
        <div>
          <dt>Patient summary · print v{form.printVersion}</dt>
          <dd>{labels(form.summary).join(" · ")}</dd>
        </div>
        <div>
          <dt>Default visit</dt>
          <dd>{form.reviewDefault ? "Follow-up" : "New consultation"}</dd>
        </div>
        <div>
          <dt>Voice assistance</dt>
          <dd>{form.voice ? "Available with permission" : "Off"}</dd>
        </div>
      </dl>
      {decision ? (
        <div className="cqFact">
          <strong>{decision.reviewer}</strong> · {time(decision.at)}
          {decision.issues.length > 0 && (
            <p>
              Revise {decision.issues.join(", ").toLowerCase()} in a new
              version.
            </p>
          )}
        </div>
      ) : active && canReview && form.revision === latest ? (
        <Form
          label={request ? "Submit change request" : "Approve this revision"}
          submit={(_, fields) =>
            save("review", {
              decision: request ? "Changes requested" : "Approved",
              issues: fields.getAll("issue"),
            })
          }
        >
          <Field
            label="Review decision"
            options={["Approve", "Request changes"]}
            onChange={(e) => change(e.target.value !== "Approve")}
          />
          {request && (
            <fieldset className="cqChoices">
              <legend>What needs revision?</legend>
              {view.issues.map((i) => (
                <label key={i} className="check">
                  <input type="checkbox" name="issue" value={i} />
                  {i}
                </label>
              ))}
            </fieldset>
          )}
          <small>
            Decisions are final for this revision. They do not publish changes
            or interrupt visits.
          </small>
        </Form>
      ) : (
        <small>
          Only the assigned specialty lead can review the current published
          version.
        </small>
      )}
    </div>
  );
}

function Assignment({ view, save }) {
  const [lead, pick] = useState(view.leadName ? view.lead : "");
  const [through, setThrough] = useState(view.authorised ? view.through : "");
  return (
    <Form
      label="Save lead access"
      submit={() => save("assign", { lead, through: lead ? through : "" })}
    >
      <h3>Specialty lead</h3>
      <small>
        Applies to all {view.specialty} services at this facility. Only
        clinicians on an active duty in this specialty are eligible. Reassigning
        clears the evaluation period.
      </small>
      <div className="cqGrid">
        <Field
          optional
          label="Lead clinician"
          value={lead}
          onChange={(e) => {
            pick(e.target.value);
            setThrough("");
          }}
          options={[
            { value: "", label: "Unassigned" },
            ...Object.entries(view.candidates).map(([value, label]) => ({
              value,
              label,
            })),
          ]}
        />
        <Field
          optional
          type="date"
          label="Authorise evaluation through · IST"
          disabled={!lead}
          min={view.today}
          max={view.maxThrough}
          value={through}
          onChange={(e) => setThrough(e.target.value)}
        />
      </div>
      <small>
        Set a date only for an approved, de-identified evaluation set. Leave
        blank to stop new scoring. Access lasts up to 90 days. Patient
        permission for voice assistance is separate.
      </small>
      {through && (
        <Button onClick={() => setThrough("")}>Clear evaluation date</Button>
      )}
    </Form>
  );
}

function Rate({ label, n, total }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>
        <strong>{total ? ((100 * n) / total).toFixed(1) + "%" : "N/A"}</strong>{" "}
        · {n} / {total}
      </dd>
    </div>
  );
}
function Report({ view, save, cache, lastRange, denied }) {
  const [start, from] = useState(lastRange.current?.start || view.today),
    [end, to] = useState(lastRange.current?.end || view.today);
  const key = [view.service, view.form.revision, start, end].join("/");
  const [, refresh] = useState(0);
  const report = cache.current.get(key);
  return (
    <section className="stack">
      <h3>Dictation by language</h3>
      <Form
        label="Fetch results"
        submit={async () => {
          const query = new URLSearchParams({
            service: view.service,
            revision: view.form.revision,
            start,
            end,
          });
          const result = await api(endpoint + "/report?" + query).catch((e) => {
            if (e.status === 403) denied(e);
            throw e;
          });
          lastRange.current = { start, end };
          if (cache.current.size >= 8) cache.current.clear();
          cache.current.set(key, result);
          refresh((n) => n + 1);
        }}
      >
        <div className="cqGrid">
          <Field
            label="Reviewed from · IST"
            type="date"
            max={end}
            value={start}
            onChange={(e) => from(e.target.value)}
          />
          <Field
            label="Through · IST"
            type="date"
            min={start}
            max={view.today}
            value={end}
            onChange={(e) => to(e.target.value)}
          />
        </div>
        <small>
          Up to 31 days. Omissions use corrected facts as the denominator.
          Incorrect additions use dictated facts. These counts describe reviewed
          samples only.
        </small>
      </Form>
      {report && (
        <div className="stack" role="status">
          <span className="cqTag">Last updated · {time(report.asOf)}</span>
          {!Object.keys(report.totals).length && (
            <p>No reviewed samples in this period.</p>
          )}
          {Object.entries(report.totals).map(([language, r]) => (
            <article className="cqFact" key={language}>
              <div className="cqHeading">
                <strong>{language}</strong>
                <small>
                  {r.samples} {r.samples === 1 ? "sample" : "samples"}
                </small>
              </div>
              <dl className="cqList">
                <Rate
                  label="Omissions"
                  n={r.omitted}
                  total={r.matched + r.omitted}
                />
                <Rate
                  label="Incorrect additions"
                  n={r.incorrect}
                  total={r.matched + r.incorrect}
                />
              </dl>
            </article>
          ))}
        </div>
      )}
      {view.canReview && (
        <details>
          <summary>Withdraw a sample</summary>
          <Form
            label="Withdraw from totals"
            submit={(d) => {
              if (
                confirm(
                  "Remove this sample from v" +
                    view.form.revision +
                    " totals? Its number cannot be reused.",
                )
              )
                return save("withdraw", { sample: Number(d.sample) });
            }}
          >
            <Field
              label="Sample number"
              name="sample"
              type="number"
              min={1}
              max={99999}
            />
          </Form>
        </details>
      )}
    </section>
  );
}

function Workspace({ service, include }) {
  const [view, set] = useState(),
    [panel, show] = useState("Template"),
    [message, note] = useState("");
  const [busy, lock] = useState(false),
    [error, fail] = useState("");
  const pending = useRef(),
    lastRange = useRef(),
    cache = useRef(new Map());
  function denied(e) {
    set(null);
    cache.current.clear();
    fail(e.message);
  }
  async function load(revision) {
    lock(true);
    fail("");
    note("");
    set(null);
    show("Template");
    try {
      const result = await api(
        endpoint +
          "?service=" +
          service +
          (revision ? "&revision=" + revision : ""),
      );
      set(result);
      if (result.related)
        include((previous) => ({ ...previous, ...result.related }));
    } catch (e) {
      fail(e.message);
      cache.current.clear();
    } finally {
      lock(false);
    }
  }
  async function save(action, fields) {
    const data = {
      service,
      revision: view.form.revision,
      stamp: view.stamp,
      ...fields,
    };
    const signature = JSON.stringify([action, data]);
    if (pending.current?.signature !== signature)
      pending.current = { signature, id: uuid() };
    lock(true);
    note("");
    fail("");
    try {
      await api(endpoint, { action, data, request_id: pending.current.id });
      pending.current = null;
      cache.current.clear();
      if (["assign", "review"].includes(action)) await load();
      note(
        {
          assign: "Lead access saved.",
          review: "Template review recorded.",
          score:
            "Sample " +
            fields.sample +
            " recorded. Only counts and review metadata were saved.",
          withdraw: "Sample withdrawn. Fetch results to see revised totals.",
        }[action],
      );
    } catch (e) {
      if (e.status === 403) {
        set(null);
        cache.current.clear();
        fail(e.message);
      } else throw e;
    } finally {
      lock(false);
    }
  }
  const current = view && view.latest === view.form.revision;
  return (
    <div className="stack">
      <div className="cqHeading">
        <Button disabled={!service || busy} onClick={() => load()}>
          {busy ? "Working…" : view ? "Refresh latest" : "Open review"}
        </Button>
        {view && (
          <Field
            label="Template version"
            disabled={busy}
            value={view.form.revision}
            options={Array.from({ length: view.latest }, (_, i) => ({
              value: view.latest - i,
              label: "v" + (view.latest - i) + (i === 0 ? " · Current" : ""),
            }))}
            onChange={(e) => load(e.target.value)}
          />
        )}
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {message && (
        <p role="status" className="notice">
          {message}
        </p>
      )}
      {view && (
        <div className="stack" inert={busy}>
          <div className="cqHeading">
            <strong>
              {view.specialty} ·{" "}
              {view.leadName ||
                (view.lead ? "Lead unavailable" : "No lead assigned")}
            </strong>
            <small>
              {view.authorised
                ? "Evaluation through " + view.through
                : "Evaluation off"}
            </small>
          </div>
          <div
            className="cqTabs"
            role="group"
            aria-label="Clinical quality tools"
          >
            {[
              "Template",
              ...(view.canReview &&
              current &&
              view.form.voice &&
              view.authorised
                ? ["Compare"]
                : []),
              "Results",
              ...(view.canManage && current ? ["Lead access"] : []),
            ].map((name) => (
              <Button
                key={name}
                aria-pressed={panel === name}
                primary={panel === name}
                onClick={() => {
                  show(name);
                  note("");
                }}
              >
                {name}
              </Button>
            ))}
          </div>
          {panel === "Template" && <Template {...{ view, save }} />}
          {panel === "Lead access" && <Assignment {...{ view, save }} />}
          {panel === "Compare" && <Compare {...{ view, save }} />}
          {panel === "Results" && (
            <Report {...{ view, save, cache, lastRange, denied }} />
          )}
        </div>
      )}
    </div>
  );
}

export function ClinicalQuality({ data, facility }) {
  const [open, toggle] = useState(false),
    [related, include] = useState({}),
    [service, select] = useState("");
  const services = data.items.filter(
    (s) => s.kind === "service" && s.active && s.facility === facility,
  );
  if (!services.length) return null;
  return (
    <section className="card stack cq">
      <div className="cqHeading">
        <div>
          <h2>Clinical quality</h2>
          <small>Template review and dictation evaluation</small>
        </div>
        <Button aria-expanded={open} onClick={() => toggle(!open)}>
          {open ? "Close" : "Review quality"}
        </Button>
      </div>
      {open && (
        <>
          <Field
            optional
            label="Outpatient service"
            value={service}
            options={[
              { value: "", label: "Choose service" },
              ...Object.entries({
                ...Object.fromEntries(services.map((s) => [s.id, s.name])),
                ...related,
              }).map(([value, label]) => ({ value, label })),
            ]}
            onChange={(e) => select(e.target.value)}
          />
          <Workspace key={service} service={service} include={include} />
        </>
      )}
    </section>
  );
}
