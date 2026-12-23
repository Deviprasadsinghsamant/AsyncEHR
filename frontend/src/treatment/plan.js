export const blankPlan = () => ({
  name: "",
  notes: "",
  terms: "",
  sessions: [{ label: "Sitting 1", gap: 0 }],
  lines: [],
  rx: [],
  tests: [],
});
export const cost = (row) => row.price * row.qty - row.discount;
export const total = (lines) =>
  lines.reduce((sum, row) => sum + (row.included ? cost(row) : 0), 0);
export const selected = (lines) => lines.filter((x) => x.included);
export function scheduleDates(sessions, start) {
  let days = 0;
  return sessions.map((s) => {
    days += +s.gap;
    const day = new Date(start + "T00:00:00Z");
    day.setUTCDate(day.getUTCDate() + days);
    return {
      ...s,
      target: Number.isFinite(+day) ? day.toISOString().slice(0, 10) : "",
    };
  });
}
export function applyTemplate(draft, plan, start, catalog) {
  const tests = (draft.tests || []).filter(
    (test) => !draft.treatment?.insertedTests?.includes(test),
  );
  const rx = draft.rx.filter((x) => !x.fromTemplate);
  if (!plan) return { ...draft, tests, rx, treatment: null };
  const { id, name, revision, notes, terms, sessions, lines } = plan;
  const insertedTests = plan.tests.filter(
    (x) => !tests.some((y) => x.toLowerCase() === y.toLowerCase()),
  );
  for (const line of plan.rx) {
    const medicine = catalog.medicines.find(
      (m) => m.active && m.id === line.medicine.id,
    );
    if (!medicine)
      throw Error(
        "A template medicine was retired. Update the clinic template first.",
      );
    if (!rx.some((x) => x.medicine.id === medicine.id))
      rx.push({ ...line, medicine: { ...medicine }, fromTemplate: true });
  }
  if (
    lines.some(
      (x) => x.id && !catalog.procedures.some((m) => m.active && m.id === x.id),
    )
  )
    throw Error("A template procedure was retired. Update the template first.");
  if (rx.length > 20 || tests.length + insertedTests.length > 20)
    throw Error(
      "The combined list exceeds the visit limit. Review existing items.",
    );
  const treatment = {
    id,
    name,
    revision,
    notes,
    terms,
    start,
    insertedTests,
    sessions: scheduleDates(sessions, start),
    lines: lines.map((x) => ({ ...x })),
  };
  return { ...draft, rx, tests: [...tests, ...insertedTests], treatment };
}
