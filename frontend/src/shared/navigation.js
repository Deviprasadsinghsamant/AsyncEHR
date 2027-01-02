import { ownRole } from "./jobs.js";
import { site } from "./paths.js";
export const deskPages = {
  Overview: "dashboard",
  Queue: "queue",
  Appointments: "calendar",
  History: "history",
  Referrals: "add",
};
export const recordsPages = {
  Patients: "patients",
  Inbox: "inbox",
  Availability: "clock",
  Catalogue: "book",
  Ledger: "wallet",
  KPIs: "bars",
};
// Work that has a page of its own.
export const places = {
  Registration: ["/registration", "patients"],
  "Nursing intake": ["/nursing", "pulse"],
  "Orders & results": ["/diagnostics", "file"],
  "Tests & scans": ["/bookings", "calendar"],
  "Referrals & transfers": ["/transfers", "arrow"],
  "Ward census": ["/wards", "bed"],
  "Hospital services": ["/hospital", "clinic"],
  "Safety & feedback": ["/safety", "check"],
  "Codes & order sets": ["/library", "book"],
  "Billing & accounts": ["/billing", "wallet"],
  Pharmacy: ["/pharmacy", "pill"],
  Housekeeping: ["/housekeeping", "broom"],
  "Roster & leave": ["/roster", "roster"],
  "Team & services": ["/desk/settings", "settings"],
};
const inpatient = ["Ward census", "Hospital services"];
const treating = ["Orders & results", "Referrals", "Referrals & transfers"];
// What each role does every day, then what it needs now and then. A page left out
// here may still open from a pending action. The server decides who may use it.
const roles = {
  Dentist: {
    work: ["Overview", "Queue", "Appointments", "Patients", "Inbox"],
    care: [...treating, ...inpatient],
    more: [
      "History",
      "Nursing intake",
      "Tests & scans",
      "Availability",
      "Catalogue",
      "Roster & leave",
      "Codes & order sets",
      "Safety & feedback",
      "Team & services",
    ],
  },
  Doctor: {
    work: ["Overview", "Queue", "Appointments", "History"],
    care: [...treating, ...inpatient],
    more: [
      "Roster & leave",
      "Nursing intake",
      "Tests & scans",
      "Codes & order sets",
      "Safety & feedback",
      "Team & services",
    ],
  },
  Reception: {
    work: ["Overview", "Queue", "Appointments", "Patients", "Registration"],
    care: ["Tests & scans", "Referrals & transfers", "Ledger", ...inpatient],
    more: ["Roster & leave", "History", "Availability"],
  },
  Nurse: { work: ["Nursing intake", ...inpatient, "Roster & leave"] },
  "Lab operator": {
    work: [
      "Orders & results",
      "Tests & scans",
      "Hospital services",
      "Roster & leave",
    ],
  },
  "Imaging operator": {
    work: ["Orders & results", "Tests & scans", "Roster & leave"],
  },
  "Result verifier": {
    work: ["Orders & results", "Hospital services", "Roster & leave"],
  },
  Cashier: { work: ["Billing & accounts", "Roster & leave"] },
  "Finance supervisor": {
    work: [
      "Billing & accounts",
      "Pharmacy",
      "Hospital services",
      "Roster & leave",
    ],
  },
  Pharmacist: { work: ["Pharmacy", "Roster & leave"] },
  Housekeeping: { work: ["Housekeeping", "Roster & leave"] },
  // A manager runs the clinic all day, and never opens clinical notes.
  "Facility admin": {
    work: [
      "Overview",
      "Queue",
      "Appointments",
      "Patients",
      "Registration",
      "Billing & accounts",
    ],
    care: [
      "Tests & scans",
      "Referrals & transfers",
      "Pharmacy",
      "Housekeeping",
      ...inpatient,
    ],
  },
};
// A manager can always cover the front desk and the billing desk.
const covering = [
  "Registration",
  "Billing & accounts",
  "Tests & scans",
  "Referrals & transfers",
  "Ledger",
  "Availability",
];
const running = [
  "Team & services",
  "Roster & leave",
  "KPIs",
  "Ledger",
  "Pharmacy",
  "Housekeeping",
  "Codes & order sets",
  "Safety & feedback",
];

export function staffMenu(staff, { multi, wards, capabilities } = {}) {
  const role = ownRole(staff),
    scope = staff?.directoryScope;
  const own = roles[role];
  const empty = {
    work: [],
    care: [],
    front: [],
    more: [],
    manage: [],
    report: false,
    search: false,
  };
  if (!own) return empty;
  const jobs = Object.keys(staff.jobs || {}).filter((job) => roles[job]);
  const desk = ["Dentist", "Reception"].includes(role);
  const admin = role === "Facility admin";
  // These roles exist only where several people work in parallel.
  const several = multi || !(desk || admin || role === "Doctor");
  const has = (key) => capabilities?.[key] !== false;
  const welcomes = Boolean(desk || scope || jobs.includes("Reception"));
  // The patient list and the ledger cover the whole clinic.
  const whole =
    desk ||
    ((several || admin) && (scope === "*" || jobs.includes("Reception")));
  const may = (name) => {
    if (inpatient.includes(name)) return Boolean(wards);
    if (name === "Team & services") return true;
    if (name === "Registration") return welcomes;
    if (Object.hasOwn(recordsPages, name))
      return (
        staffCanOpen(name, role === "Dentist") &&
        whole &&
        (name !== "KPIs" || has("analytics.kpi")) &&
        (name !== "Availability" || has("patient.booking"))
      );
    if (Object.hasOwn(deskPages, name) && name !== "Referrals")
      return admin ? welcomes : desk || several;
    if (name === "Housekeeping" && role !== "Housekeeping")
      return (
        several && (!admin || Boolean(scope)) && has("facility.housekeeping")
      );
    if (name === "Roster & leave")
      return several && (!admin || Boolean(scope)) && has("facility.roster");
    return (
      Boolean(several) &&
      (!admin || Boolean(scope) || name === "Codes & order sets")
    );
  };
  const seen = new Set();
  const pick = (names = []) =>
    names.filter((name) => may(name) && !seen.has(name) && seen.add(name));
  const all = (part) =>
    [role, ...jobs].flatMap((job) => roles[job][part] || []);
  const daily = [
    ...own.work,
    ...(role === "Doctor" && scope ? ["Patients"] : []),
    ...all("work"),
  ];
  // Someone's own duties come after the work of every job they have.
  const duties = daily.filter((name) => name === "Roster & leave");
  const work = pick([
    ...daily.filter((name) => name !== "Roster & leave"),
    ...duties,
  ]);
  const care = pick(all("care"));
  // In a one-doctor clinic the dentist runs everything.
  const runs = admin || scope || (role === "Dentist" && !multi);
  const front = pick(scope && !admin ? covering : []);
  // Picked before "More tools", so everything for running the clinic stays together.
  const manage = pick([
    ...(runs ? running : []),
    ...(admin ? ["Availability", "History"] : []),
    ...(runs ? ["Registration"] : []),
  ]);
  return {
    work,
    care,
    front,
    more: pick(own.more),
    manage,
    report: Boolean(several),
    search: whole,
  };
}
export const staffCanOpen = (name, doctor) =>
  Object.hasOwn(recordsPages, name) &&
  (doctor || !["Inbox", "Catalogue"].includes(name));
export const destination = (name) =>
  site(Object.hasOwn(deskPages, name) ? "/" : "/care") +
  "#" +
  name.toLowerCase();
export const workspaceRoute = (doctor, hash = location.hash) =>
  Object.keys(recordsPages).find(
    (x) => "#" + x.toLowerCase() === hash && staffCanOpen(x, doctor),
  );
export const deskRoute = (hash = location.hash) =>
  Object.keys(deskPages).find((x) => "#" + x.toLowerCase() === hash) ||
  "Overview";
