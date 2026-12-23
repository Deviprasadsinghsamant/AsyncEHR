import { useState, useRef } from "react";
import { api } from "../shared/api";
import { Button } from "../shared/UI";

export function useChartAssistant(p, draft, voice, write) {
  const [result, setResult] = useState(null);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const allowed = voice && p.groqAllowed;
  const chart = allowed && p.groqScope === "chart-v1";
  function clear() {
    setResult(null);
    setError("");
  }
  async function perform(action) {
    if (pending.current) return;
    pending.current = true;
    setWorking(true);
    clear();
    try {
      await action();
    } catch (e) {
      setError(e.message);
    } finally {
      pending.current = false;
      setWorking(false);
    }
  }
  function change(enabled) {
    return perform(() =>
      write("groq-permission", { enabled, scope: p.groqScope }),
    );
  }
  function review(next = draft) {
    if (!chart) return;
    return perform(async () => {
      const input = {
        ...next,
        rx: next.rx.map((line) => ({ ...line, id: line.medicine.id })),
      };
      const data = await api("clinical-options", {
        patient: p.id,
        version: p.version,
        draft: input,
      });
      setResult({ data, snapshot: next });
    });
  }
  const same = result?.snapshot === draft;
  const onlyAdditions =
    result &&
    Object.keys(draft).every(
      (k) => k === "tests" || k === "rx" || draft[k] === result.snapshot[k],
    );
  const data = chart && (same || onlyAdditions) ? result?.data : null;
  return {
    change,
    review,
    clear,
    working,
    allowed,
    chart,
    error,
    data,
    stale: !!result && !same,
  };
}

export function ChartAssistant({ assistant, p, disabled }) {
  const { change, review, working, allowed, chart, data, stale, error } =
    assistant;
  const restricted = working || disabled;
  return (
    <section className="card stack">
      <header>
        <h2>Groq assistant</h2>
        {allowed && (
          <Button disabled={restricted} onClick={() => change(false)}>
            Withdraw permission
          </Button>
        )}
      </header>
      {!allowed ? (
        <>
          <p>
            Confirm once that this patient has authorised Groq to process
            dictation and typed notes.
            {p.groqScope === "chart-v1" &&
              " Analysis also sends the current consultation and prior clinical text, including medicines, findings and written report notes, for suggestions."}{" "}
            Permission stays with this chart until withdrawn. Exclude
            identifying details.
          </p>
          <Button primary disabled={restricted} onClick={() => change(true)}>
            Record permission for this patient
          </Button>
        </>
      ) : chart ? (
        <>
          <p>
            Groq reviews this draft and clinical history after dictation or when
            you request suggestions. Verify each option independently. AI output
            can be incorrect or miss contraindications. Nothing is ordered
            automatically.
          </p>
          <Button
            icon="pulse"
            primary
            disabled={restricted}
            onClick={() => review()}
          >
            {working
              ? "Reviewing chart…"
              : data || stale
                ? "Refresh Groq suggestions"
                : "Get Groq suggestions"}
          </Button>
          {data && (
            <small role="status">
              Groq reviewed the consultation and {data.visits} past signed
              visits. {data.medicines.length} medicine ·{" "}
              {data.laboratory.length} lab · {data.imaging.length} imaging
            </small>
          )}
          {stale && (
            <p className="notice">
              The consultation changed. Refresh to account for the latest edits.
            </p>
          )}
        </>
      ) : (
        <small>Dictation permission recorded. Chart sharing is off.</small>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </section>
  );
}
