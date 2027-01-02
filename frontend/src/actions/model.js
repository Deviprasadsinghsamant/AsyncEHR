export const groups = {
  order: "Diagnostics",
  booking: "Diagnostics",
  account: "Finance",
  shift: "Finance",
  tariff: "Finance",
  referral: "Referrals",
  transfer: "Referrals",
  safety: "Safety",
  private: "Documentation",
  queue: "Outpatient",
  appointment: "Appointments",
  draft: "Documentation",
  intake: "Nursing",
  ward: "Wards",
  wardFollow: "Wards",
  wardSetup: "Setup",
  pharmacy: "Pharmacy",
  counter: "Pharmacy",
  housekeeping: "Housekeeping",
  roster: "Roster",
  hospital: "Hospital",
  settings: "Setup",
  inbox: "Inbox",
  report: "Reports",
  result: "Results",
  clinic: "Subscriptions",
  invite: "Team",
  request: "Requests",
  case: "Requests",
  delivery: "Delivery",
  progress: "Treatment",
};
const zone = "Asia/Kolkata";
const calendar = new Intl.DateTimeFormat("en-CA", {
  timeZone: zone,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});
export function localDay(d) {
  const parts = Object.fromEntries(
    calendar.formatToParts(d).map((x) => [x.type, x.value]),
  );
  return [parts.year, parts.month, parts.day].join("-");
}
export function deadline(x) {
  if (!x.due) return Infinity;
  let v = x.due;
  if (v.length === 10) v += "T23:59:59.999";
  if (!/(Z|[+-]\d\d:\d\d)$/.test(v)) v += "+05:30";
  const ms = Date.parse(v);
  return Number.isFinite(ms) ? ms : Infinity;
}
export function arrange(rows, now) {
  return rows
    .map((x) => {
      const at = deadline(x),
        day = Number.isFinite(at) ? localDay(at) : "";
      const late = at < now;
      return {
        ...x,
        group: groups[x.kind] || "Other",
        at,
        late,
        today: day === localDay(now),
        day,
      };
    })
    .sort(
      (a, b) =>
        Number(!!b.urgent) - Number(!!a.urgent) ||
        Number(b.late) - Number(a.late) ||
        a.at - b.at ||
        a.key.localeCompare(b.key),
    );
}
export function filterActions(rows, { text = "", group = "", status = "all" }) {
  const q = text.trim().toLowerCase();
  return rows.filter(
    (r) =>
      (status === "all" || r[status]) &&
      (!group || r.group === group) &&
      (!q ||
        [r.title, r.subject, r.owner, r.location, r.detail, r.group]
          .join(" ")
          .toLowerCase()
          .includes(q)),
  );
}
export function patientActions(p, choices, today) {
  const result = [];
  function add(kind, x, title, tab, due, detail) {
    if (choices.includes(tab))
      result.push({
        kind,
        key: kind + "-" + x.id,
        owner: "You",
        title,
        tab,
        due,
        detail,
      });
  }
  for (const x of p.reports || [])
    if (
      x.status === "Requested" &&
      p.capabilities?.["patient.upload_requested"] !== false
    )
      add(
        "report",
        x,
        x.due < today
          ? "Contact clinic about upload"
          : "Upload requested report",
        "Reports",
        x.due,
        x.label,
      );
  for (const x of p.appointments || [])
    if (x.status === "Scheduled" && x.day >= today)
      add(
        "appointment",
        x,
        "Upcoming visit",
        "Appointments",
        x.day + "T" + x.time,
        x.dentist || x.visit,
      );
  for (const x of p.progress || []) {
    const next = x.sessions?.find((s) => !s.completed);
    if (next && !x.next && x.completed < x.sessions.length)
      add("progress", x, "Plan next sitting", "Progress", next.target, x.name);
  }
  for (const x of p.timeline || []) {
    if (
      x.kind === "Invoice" &&
      x.released &&
      x.balance > 0 &&
      x.status !== "Voided"
    )
      add("account", x, "Review outstanding balance", "My records");
  }
  for (const x of p.timeline || [])
    if (
      x.kind === "Result" &&
      x.released &&
      x.status !== "Superseded" &&
      !x.stepComplete &&
      x.nextStep
    )
      add(
        "result",
        x,
        "Your clinician’s next step",
        "My records",
        null,
        x.nextStep,
      );
  for (const x of p.requests || [])
    if (x.state === "Acknowledged" && x.reply)
      add("request", x, "Read clinic reply", "Requests", null, x.kind);
  return result;
}
export function ownerActions(data, today) {
  const rows = [];
  const horizon = localDay(
    Date.parse(today + "T12:00:00+05:30") + 14 * 86400000,
  );
  for (const c of data.clinics) {
    if (
      c.state !== "closed" &&
      (["restricted", "past_due", "grace"].includes(c.state) ||
        (c.through && c.through <= horizon))
    )
      rows.push({
        key: c.id,
        kind: "clinic",
        title: "Review subscription",
        subject: c.name,
        owner: "Administrator",
        due: c.through,
        detail: c.state.replace("_", " "),
        clinic: c.id,
        urgent: c.state === "restricted",
      });
  }
  for (const c of data.clinics)
    if (c.support?.waiting)
      rows.push({
        key: "support-" + c.id,
        kind: "clinic",
        title: "Answer support requests",
        subject: c.name,
        owner: "Administrator",
        detail: c.support.waiting + " waiting",
        clinic: c.id,
        urgent: c.support.urgent,
      });
  const site = data.clinics.find((x) => x.id === data.selected);
  if (!data.team.some((m) => m.enabled))
    rows.push({
      key: "setup",
      kind: "invite",
      title: "Set up active staff",
      subject: site?.name,
      owner: "Administrator",
      clinic: data.selected,
    });
  for (const m of data.team)
    if (!m.enabled && m.expires)
      rows.push({
        key: m.id,
        kind: "invite",
        title: "Review staff invitation",
        subject: m.name,
        detail: site?.name + " · " + m.role,
        due: new Date(m.expires * 1000).toISOString(),
        owner: "Administrator",
        clinic: data.selected,
      });
  return rows;
}
