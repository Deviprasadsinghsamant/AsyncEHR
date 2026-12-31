// Only use records already returned for this portal grant. All dates are IST.
export function summaryFor(p, scope, hi = false) {
  const overview = p.overview || {};
  const asOf = overview.asOf || "";
  const clinical = scope === "Patient" || scope === "Family";
  const visit = clinical ? overview.visit : null;
  const instructions = visit?.instructions || {};
  const pick = (key) =>
    instructions[hi ? key + "Hi" : key] ||
    instructions[hi ? key : key + "Hi"] ||
    "";
  const next = pick("nextStep") || visit?.followUp || visit?.advice;
  const appt =
    scope === "Billing"
      ? null
      : (p.appointments || [])
          .filter(
            (a) =>
              a.status === "Scheduled" &&
              a.day + "T" + a.time >= asOf.slice(0, 16),
          )
          .sort((a, b) => (a.day + a.time).localeCompare(b.day + b.time))[0];
  const docs = (p.timeline || []).filter(
    (d) => d.released && d.status === "Issued",
  );
  const files = clinical
    ? docs.filter((x) => ["Report", "Image", "Result"].includes(x.kind))
    : [];
  const invoices =
    scope === "Scheduling"
      ? []
      : docs.filter((x) => x.kind === "Invoice" && Number.isInteger(x.balance));
  const requests =
    scope === "Patient"
      ? (p.reports || [])
          .filter((r) => r.status === "Requested" && r.due >= asOf.slice(0, 10))
          .sort((a, b) => a.due.localeCompare(b.due))
      : [];
  const tickets =
    scope === "Patient" && overview.queue?.enabled
      ? overview.queue.tickets
      : [];
  const progress = scope === "Patient" ? p.progress || [] : [];
  const balance = invoices.reduce((total, x) => total + x.balance, 0);
  const goals = pick("goal");
  const prescription = clinical
    ? docs.find((x) => x.kind === "Prescription")
    : null;
  return {
    visit,
    next,
    goals,
    reviewDate: instructions.reviewDate,
    appt,
    files,
    invoices,
    requests,
    tickets,
    progress,
    balance,
    prescription,
    asOf,
    clinical,
  };
}
