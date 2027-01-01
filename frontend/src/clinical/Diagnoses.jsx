import { useEffect, useMemo, useState } from "react";
import { Button, Field } from "../shared/UI";
import { api, uuid } from "../shared/api";
import {
  diseasesFor,
  mentionedDiseases,
  sameDiagnosis,
  searchDiagnoses,
} from "./diagnosis";
import "./library.css";

/** Pick diagnoses from the clinic's list, or write one without a code. */
export function Diagnoses({
  items = [],
  update,
  list: given,
  earlier = [],
  reporting,
  notes,
}) {
  const [q, type] = useState("");
  // A visit already holds the clinic's list. Other screens load it here.
  const [loaded, load] = useState([]);
  useEffect(() => {
    if (!given)
      api("v2/library/read", { action: "lists", data: {}, request_id: uuid() })
        .then((r) => load(r.diagnoses))
        .catch(() => {});
  }, []);
  const list = given || loaded;
  const live = useMemo(() => list.filter((x) => x.active !== false), [list]);
  const text = q.trim();
  const has = (x) => items.some((y) => sameDiagnosis(x, y));
  const matches = searchDiagnoses(live, text);
  const full = items.length >= 12;
  function add(x) {
    if (!has(x) && !full)
      update([
        ...items,
        {
          ...(x.id ? { id: x.id } : {}),
          name: x.name,
          code: x.code || "",
          system: x.system || "",
          certainty: "Confirmed",
          main: !items.length,
        },
      ]);
    type("");
  }
  const change = (item, fields) =>
    update(
      items.map((x) =>
        x === item
          ? { ...x, ...fields }
          : fields.main
            ? { ...x, main: false }
            : x,
      ),
    );
  // A code removed from the list can still be added again by name.
  const past = earlier
    .filter((x) => !has(x))
    .map((x) => (live.some((y) => y.id === x.id) ? x : { name: x.name }))
    .slice(0, 6);
  const report = [
    ...new Set(
      items
        .flatMap((x) => diseasesFor(reporting, x))
        .filter((name) => reporting.separate.includes(name)),
    ),
  ];
  const missed = mentionedDiseases(reporting, notes, items);
  return (
    <section className="card stack diagnosisPicker">
      <h2>Diagnoses</h2>
      {items.map((x) => (
        <article className="diagnosisLine" key={x.code + x.name}>
          <strong>
            {x.code && <span className="codeTag">{x.code}</span>} {x.name}
          </strong>
          <div className="row">
            <select
              aria-label={"How sure · " + x.name}
              value={x.certainty}
              onChange={(e) => change(x, { certainty: e.target.value })}
            >
              <option>Confirmed</option>
              <option>Suspected</option>
            </select>
            <Button
              aria-pressed={!!x.main}
              onClick={() => change(x, { main: !x.main })}
            >
              {x.main ? "Main diagnosis" : "Make main"}
            </Button>
            <Button
              aria-label={"Remove " + x.name}
              onClick={() => update(items.filter((y) => y !== x))}
            >
              Remove
            </Button>
          </div>
        </article>
      ))}
      {report.length > 0 && (
        <p className="notice" role="status">
          <b>{report.join(", ")}</b> must be reported to the health department.
          A report is prepared when you sign.
        </p>
      )}
      {missed.length > 0 && (
        <p className="notice orderAlert" role="status">
          Your assessment mentions <b>{missed.join(", ").toLowerCase()}</b>. If
          the patient has it, add it here so it can be reported.
        </p>
      )}
      <Field
        name="diagnosis"
        type="search"
        label={full ? "Up to 12 diagnoses per visit" : "Find by name or code"}
        placeholder="Type a name or a code"
        autoComplete="off"
        maxLength={200}
        optional
        disabled={full}
        value={q}
        onChange={(e) => type(e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== "Enter") return;
          e.preventDefault();
          if (matches[0]) add(matches[0]);
        }}
      />
      {text && (
        <div className="results">
          {matches.map((x) => (
            <Button key={x.id} disabled={has(x)} onClick={() => add(x)}>
              {x.code} · {x.name}
            </Button>
          ))}
          <Button icon="plus" onClick={() => add({ name: text })}>
            Add “{text}” without a code
          </Button>
        </div>
      )}
      {!text && past.length > 0 && (
        <div className="stack">
          <small>From earlier visits</small>
          <div className="row">
            {past.map((x) => (
              <Button
                key={(x.code || "") + x.name}
                icon="plus"
                disabled={full}
                onClick={() => add(x)}
              >
                {[x.code, x.name].filter(Boolean).join(" · ")}
              </Button>
            ))}
          </div>
        </div>
      )}
      {!live.length && (
        <small>
          Your clinic has no diagnosis codes yet. A doctor can add them under
          Codes & order sets.
        </small>
      )}
    </section>
  );
}
