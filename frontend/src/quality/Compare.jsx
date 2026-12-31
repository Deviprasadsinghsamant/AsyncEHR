import { useState } from "react";
import { Button, Check, Field, Form } from "../shared/UI";

const clean = (text) =>
  text.trim().replace(/\s+/g, " ").normalize().toLowerCase();

// Align exact matches before asking the lead to classify unmatched facts.
// A rewrite is not, by itself, evidence of an error.
function pair(draft, reference) {
  const lines = (text) =>
    text
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
  const pending = lines(draft);
  const facts = lines(reference);
  if (pending.length > 200 || facts.length > 200)
    throw Error("Compare up to 200 facts at a time.");
  const rows = facts.map((corrected) => {
    const index = pending.findIndex((s) => clean(s) === clean(corrected));
    const original = index === -1 ? "" : pending.splice(index, 1)[0];
    return { original, corrected };
  });
  for (const original of pending) rows.push({ original, corrected: "" });
  if (!rows.length || rows.length > 200)
    throw Error("Compare 1 to 200 facts at a time.");
  return rows;
}

function Pair({ original, corrected }) {
  return (
    <div className="cqPair" dir="auto">
      <div>
        <small>Dictated draft</small>
        <p>{original || "—"}</p>
      </div>
      <div>
        <small>Clinician correction</small>
        <p>{corrected || "—"}</p>
      </div>
    </div>
  );
}

export function DraftChanges({ before, after, labels }) {
  const keys = Object.keys(before);
  if (!keys.length) return null;
  return (
    <div className="cq stack">
      <small>
        Latest dictation compared with the current note. Existing fields were
        kept. This comparison stays on this page.
      </small>
      {keys.map((k) => {
        const corrected = after.specialtyFields?.[k] ?? after[k] ?? "";
        if (!before[k] && !corrected) return null;
        return (
          <div className="cqFact" key={k}>
            <strong>{labels[k]}</strong>
            {before[k] === corrected ? (
              <p>{corrected} · Unchanged</p>
            ) : (
              <Pair original={before[k]} corrected={corrected} />
            )}
          </div>
        );
      })}
    </div>
  );
}

export function Compare({ view, save }) {
  const [draft, setDraft] = useState(""),
    [reference, setReference] = useState("");
  const [rows, setRows] = useState(),
    [ratings, setRatings] = useState({});
  const [language, select] = useState(""),
    [sample, number] = useState("");
  function clear() {
    setRows(null);
    setDraft("");
    setReference("");
    setRatings({});
    select("");
    number("");
  }
  const scores = { matched: 0, omitted: 0, incorrect: 0 };
  const linked = new Set(
    Object.values(ratings)
      .filter((v) => v.startsWith("pair-"))
      .map((v) => Number(v.slice(5))),
  );
  const pairs =
    rows?.map((r, i) => ({ ...r, i })).filter((r) => !r.corrected) || [];
  rows?.forEach((_, i) => {
    if (linked.has(i)) return;
    const value = ratings[i];
    if (value?.startsWith("pair-")) scores.matched++;
    else if (value in scores) scores[value]++;
  });
  const unmatched = rows?.filter((r) => !r.original).length;
  const unsupported = rows?.filter((r) => !r.corrected).length;
  return (
    <section className="stack">
      <h3>Compare a dictated note</h3>
      <small>
        Use only authorised, de-identified pairs. Enter one fact per line. Leave
        a side blank if the entire draft or correction is empty. Text stays in
        this tab and clears when you leave the comparison.
      </small>
      {!rows ? (
        <Form
          label="Compare locally"
          autoComplete="off"
          submit={() => setRows(pair(draft, reference))}
        >
          <div className="cqGrid">
            <Field
              multi
              optional
              label="Dictated draft"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={6}
              maxLength={12000}
              spellCheck={false}
            />
            <Field
              multi
              optional
              label="Clinician correction"
              value={reference}
              onChange={(e) => setReference(e.target.value)}
              rows={6}
              maxLength={12000}
              spellCheck={false}
            />
          </div>
          <Button onClick={clear}>Clear text</Button>
        </Form>
      ) : (
        <Form
          label="Submit reviewed counts"
          submit={async () => {
            if (rows.some((_, i) => !linked.has(i) && !ratings[i]))
              throw Error("Review every comparison first.");
            if (!Object.values(scores).some(Boolean))
              throw Error("Include at least one fact in the review.");
            await save("score", {
              language,
              sample: Number(sample),
              ...scores,
              confirmed: true,
            });
            clear();
          }}
        >
          <div className="row">
            <Button
              onClick={() => {
                setRows(null);
                setRatings({});
              }}
            >
              Edit pair
            </Button>
            <Button onClick={clear}>Discard</Button>
          </div>
          <small>
            Exact matches are paired. For equivalent wording, link the
            correction to the corresponding draft fact. For a wrong
            substitution, count one omission and one incorrect addition. Exclude
            formatting and unrelated updates.
          </small>
          <div className="cqGrid">
            <Field
              label="Sample number"
              type="number"
              min={1}
              max={99999}
              value={sample}
              onChange={(e) => number(e.target.value)}
            />
            <Field
              label="Spoken language"
              options={[
                { value: "", label: "Choose language" },
                ...view.languages,
              ]}
              value={language}
              onChange={(e) => select(e.target.value)}
            />
          </div>
          <small>
            Use the evaluation set’s sequence number, unique for this revision.
            Never enter patient or visit IDs.
          </small>
          {rows.map(({ original, corrected }, i) =>
            linked.has(i) ? null : (
              <div key={i} className="cqFact">
                <Pair
                  original={
                    ratings[i]?.startsWith("pair-")
                      ? rows[Number(ratings[i].slice(5))].original
                      : original
                  }
                  corrected={corrected}
                />
                <Field
                  label={"Fact " + (i + 1)}
                  value={ratings[i] || ""}
                  onChange={(e) => {
                    const next = { ...ratings, [i]: e.target.value };
                    if (e.target.value.startsWith("pair-"))
                      delete next[e.target.value.slice(5)];
                    setRatings(next);
                  }}
                  options={[
                    { value: "", label: "Choose judgement" },
                    ...(original && corrected
                      ? [{ value: "matched", label: "Supported" }]
                      : []),
                    ...(!original
                      ? pairs
                          .filter(
                            (p) =>
                              !linked.has(p.i) || ratings[i] === "pair-" + p.i,
                          )
                          .map((p) => ({
                            value: "pair-" + p.i,
                            label:
                              "Equivalent to fact " +
                              (p.i + 1) +
                              " · " +
                              p.original.slice(0, 45),
                          }))
                      : []),
                    ...(!original
                      ? [{ value: "omitted", label: "Omission" }]
                      : []),
                    ...(!corrected
                      ? [{ value: "incorrect", label: "Incorrect addition" }]
                      : []),
                    { value: "exclude", label: "Exclude from scoring" },
                  ]}
                />
              </div>
            ),
          )}
          <small>
            {rows.length - unmatched - unsupported + linked.size} paired ·{" "}
            {unmatched - linked.size} correction only ·{" "}
            {unsupported - linked.size} draft only
          </small>
          <strong role="status">
            {scores.matched} supported · {scores.omitted} omitted ·{" "}
            {scores.incorrect} incorrect
          </strong>
          <Check name="confirmed">
            I reviewed this authorised pair and verified the counts.
          </Check>
        </Form>
      )}
    </section>
  );
}
