import { site } from "./paths.js";
export const deskPages = {
  Overview: "dashboard",
  Queue: "queue",
  Appointments: "calendar",
  History: "history",
};
export const recordsPages = {
  Patients: "patients",
  Inbox: "inbox",
  Availability: "clock",
  Catalogue: "book",
  Ledger: "wallet",
  KPIs: "bars",
};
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
