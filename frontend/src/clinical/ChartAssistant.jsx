import { useState, useRef } from "react";
import { whenFree } from "./retry";
import { api } from "../shared/api";

export function useChartAssistant(p, draft, voice, write) {
  const [result, setResult] = useState(null);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const allowed = voice && p.aiAllowed;
  const headers = p.encounter
    ? {
        "X-Encounter": p.encounter,
        "X-Draft": p.draft?.id || "",
        "X-Intake": String(p.intakeRevision || 0),
      }
    : {};
  const chart = allowed && p.aiScope === "chart-v1";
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
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      pending.current = false;
      setWorking(false);
    }
  }
  function change(enabled) {
    return perform(() => write("ai-permission", { enabled, scope: p.aiScope }));
  }
  function review(next = draft) {
    if (!chart) return;
    return perform(async () => {
      const input = {
        ...next,
        rx: next.rx.map((line) => ({ ...line, id: line.medicine.id })),
      };
      const data = await whenFree(() =>
        api(
          "clinical-options",
          {
            patient: p.id,
            version: p.version,
            draft: input,
          },
          headers,
        ),
      );
      setResult({
        data,
        snapshot: next,
        version: p.version,
        intake: p.intakeRevision,
      });
    });
  }
  const same = result?.snapshot === draft;
  const onlyAdditions =
    result &&
    Object.keys(draft).every(
      (k) => k === "tests" || k === "rx" || draft[k] === result.snapshot[k],
    );
  const data =
    chart &&
    (p.form
      ? same &&
        p.version === result?.version &&
        p.intakeRevision === result?.intake
      : same || onlyAdditions)
      ? result?.data
      : null;
  return {
    headers,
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
