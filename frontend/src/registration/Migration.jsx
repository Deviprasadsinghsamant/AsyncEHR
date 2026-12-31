import { useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { reg, useWrite, description } from "./shared";

export function Migration({ home, reload }) {
  const [input, set] = useState(null),
    [report, show] = useState(null),
    [picks, choose] = useState([]),
    [message, say] = useState(""),
    [busy, lock] = useState(false),
    [error, fail] = useState("");
  const write = useWrite();
  const [history, log] = useState(null);
  const rehearsal = home.jobs.find((x) => x.batch === report?.batch)?.rehearsal;
  const receipts = (page = -1) =>
    run(async () => log(await reg("import-history", { page })));
  const tools = () => import("/static/registration-tools.js");
  const batch = report?.batch;
  async function run(fn) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  async function preview(file) {
    const raw = {
      source: file.source,
      rows: file.rows.slice(file.offset, file.offset + 20),
    };
    const r = await reg("preview", raw);
    set(file);
    show({ ...r, raw });
    choose(
      r.rows.map((x) =>
        x.status === "new" ? "new" : x.status === "review" ? "" : "skip",
      ),
    );
  }
  async function download() {
    const csv = (await tools()).template(home.config.fields);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "patient-import.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  async function discard(key) {
    if (!confirm("Discard this staged copy? Keep your original CSV.")) return;
    await write("discard", { batch: key });
    log(null);
    if (key === batch) {
      show(null);
      set(null);
    }
    await reload();
  }
  async function submit() {
    if (!batch) {
      const result = await write("stage", {
        ...report.raw,
        signature: report.signature,
        picks,
      });
      show({ ...report, ...result });
      await reload();
      return;
    }
    const done = await write("commit", { batch, signature: report.signature });
    log(null);
    say(
      done.created +
        " created · " +
        done.linked +
        " linked · " +
        done.summaries +
        " summaries · " +
        done.skipped +
        " skipped",
    );
    show(null);
    await reload();
    if (input && input.offset + 20 < input.rows.length)
      set({ ...input, offset: input.offset + 20 });
    else set(null);
  }
  return (
    <div className="stack">
      {message && (
        <div className="notice" role="status">
          {message}
        </div>
      )}
      {!report && (
        <div className="regColumns">
          <section className="card stack">
            <h2>Patient migration</h2>
            <p>
              Use stable IDs from the original system. Include mobile and name,
              with either age or date of birth. Use YYYY-MM-DD for dates.
            </p>
            <small>
              UTF-8 CSV · 500 rows or 1 MB · review up to 20 rows at a time
            </small>
            <Button disabled={busy} onClick={() => run(download)}>
              Download template
            </Button>
            {input ? (
              <>
                <Button
                  primary
                  disabled={busy}
                  onClick={() => run(() => preview(input))}
                >
                  Preview next rows from {input.offset + 1}
                </Button>
                <Button onClick={() => set(null)}>Close file</Button>
              </>
            ) : (
              <Form
                label="Preview first batch"
                submit={async (d, f) => {
                  say("");
                  fail("");
                  await preview({
                    source: d.source,
                    offset: 0,
                    rows: await (
                      await tools()
                    ).parseFile(f.get("file"), home.config),
                  });
                }}
              >
                <Field
                  label="Source system or clinic"
                  name="source"
                  maxLength={50}
                />
                <Field
                  label="Patient CSV"
                  name="file"
                  type="file"
                  accept=".csv,text/csv"
                />
              </Form>
            )}
          </section>
          <section className="card stack">
            <h2>Staged batches · {home.jobs.length}</h2>
            <small>
              Only you can resume your staging copies. Discard outdated batches
              before uploading a corrected file.
            </small>
            {home.jobs.map((j) => (
              <div key={j.batch} className="stack">
                <strong>
                  {j.source} · {j.count} rows
                </strong>
                <small>
                  {j.at.slice(0, 16).replace("T", " ")} IST ·{" "}
                  {j.batch.slice(-6)}
                </small>
                <div className="regActions">
                  <Button
                    disabled={busy}
                    onClick={() =>
                      run(async () => {
                        const r = await reg("resume", { batch: j.batch });
                        set(null);
                        show(r);
                        choose(r.picks);
                      })
                    }
                  >
                    Resume
                  </Button>
                  <Button
                    disabled={busy}
                    onClick={() => run(() => discard(j.batch))}
                  >
                    Discard
                  </Button>
                </div>
              </div>
            ))}
            <p>
              Only authorised clinicians can import a dated historical summary.
              It stays unreleased until reviewed. Files, billing and past orders
              are excluded.
            </p>
          </section>
        </div>
      )}
      {report && (
        <section className="card stack">
          <div className="regRow">
            <h2>
              {batch ? "Confirm migration" : "Review matches"} · {report.source}
            </h2>
            <Button
              disabled={busy}
              onClick={() => {
                show(null);
                set(null);
              }}
            >
              {batch ? "Resume later" : "Close preview"}
            </Button>
          </div>
          <small>
            {input
              ? "Rows " +
                (input.offset + 1) +
                "–" +
                (input.offset + report.rows.length) +
                " of " +
                input.rows.length
              : "Staged batch"}{" "}
            · Check identity before linking. Existing demographics are kept.
          </small>
          {report.rows.map((r, i) => (
            <article key={i} className="regLine regGrid">
              <div>
                <strong>
                  {(input?.offset || 0) + i + 1}. {r.row?.name || "Invalid row"}
                </strong>
                <small>
                  {r.row?.external_id} · {r.row?.phone}{" "}
                  {r.row?.dob ||
                    (r.row?.age != null ? " · Age " + r.row.age : "")}
                </small>
                {r.row?.summary && (
                  <details>
                    <summary>Summary · {r.row.visit_date}</summary>
                    {r.row.summary}
                  </details>
                )}
                {r.row?.fields?.map(
                  (x, j) =>
                    x && (
                      <small key={j}>
                        {home.config.fields[j]?.label} · {x}
                      </small>
                    ),
                )}
                <small>
                  {r.error ||
                    r.createError ||
                    (r.similar
                      ? "Similar name found"
                      : r.status === "review"
                        ? "Shared number"
                        : "No match")}
                </small>
              </div>
              <Field
                label="Decision"
                disabled={!!batch || !!r.error}
                value={picks[i]}
                onChange={(e) =>
                  choose(picks.map((v, j) => (i === j ? e.target.value : v)))
                }
                options={[
                  { value: "", label: "Review this person" },
                  { value: "skip", label: "Skip" },
                  ...(!r.error && !r.createError
                    ? [{ value: "new", label: "Create separate chart" }]
                    : []),
                  ...r.choices.map((x) => ({
                    value: x.id,
                    label: "Link · " + description(x),
                  })),
                ]}
              />
            </article>
          ))}
          {rehearsal && (
            <p className="notice" role="status">
              Rehearsal only · {rehearsal.created} would be created ·{" "}
              {rehearsal.linked} linked · {rehearsal.summaries} summaries ·{" "}
              {rehearsal.skipped} skipped. No patient records saved.
            </p>
          )}
          <div className="regActions">
            {batch && (
              <Button
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    await write("rehearse", {
                      batch,
                      signature: report.signature,
                    });
                    await reload();
                  })
                }
              >
                Rehearse import
              </Button>
            )}
            <Button
              primary
              disabled={
                busy || picks.includes("") || picks.every((p) => p === "skip")
              }
              onClick={() => run(submit)}
            >
              {batch ? "Confirm & import" : "Stage for review"} ·{" "}
              {picks.filter((p) => p && p !== "skip").length}
            </Button>
            {batch ? (
              <Button disabled={busy} onClick={() => run(() => discard(batch))}>
                Discard
              </Button>
            ) : (
              input &&
              input.offset + 20 < input.rows.length && (
                <Button
                  disabled={busy}
                  onClick={() =>
                    run(() => preview({ ...input, offset: input.offset + 20 }))
                  }
                >
                  Skip batch & preview next
                </Button>
              )
            )}
          </div>
        </section>
      )}
      {!report && (
        <section className="card stack">
          <div className="regRow">
            <h2>Import history</h2>
            <Button disabled={busy} onClick={() => receipts()}>
              Load receipts
            </Button>
          </div>
          {history && (
            <>
              {!history.items.length && (
                <small>No completed or discarded batches recorded.</small>
              )}
              {history.items.map((x) => (
                <article key={x.id} className="regLine">
                  <strong>
                    {x.source} · {x.rows} rows ·{" "}
                    {x.result.discarded ? "Discarded" : "Imported"}
                  </strong>
                  <small>
                    {x.at.slice(0, 16).replace("T", " ")} IST · {x.by} ·{" "}
                    {x.id.slice(-6)}
                    {x.rehearsed ? " · Rehearsed" : ""}
                  </small>
                  {!x.result.discarded && (
                    <p>
                      {x.result.created} created · {x.result.linked} linked ·{" "}
                      {x.result.skipped} skipped · {x.result.summaries}{" "}
                      summaries
                    </p>
                  )}
                </article>
              ))}
              {history.last > 0 && (
                <div className="regActions">
                  <Button
                    disabled={busy || !history.page}
                    onClick={() => receipts(history.page - 1)}
                  >
                    Older
                  </Button>
                  <Button
                    disabled={busy || history.page === history.last}
                    onClick={() => receipts(history.page + 1)}
                  >
                    Newer
                  </Button>
                </div>
              )}
            </>
          )}
        </section>
      )}
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
    </div>
  );
}
