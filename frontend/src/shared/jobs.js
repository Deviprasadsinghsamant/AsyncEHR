import { base } from "./paths.js";

// One account may hold several jobs. At another desk the server answers with that
// desk as the role and the account's own role in "post".
export const ownRole = (staff) => staff?.post || staff?.role;
export const treats = (staff) => ["Doctor", "Dentist"].includes(ownRole(staff));
export const roleName = (role) =>
  role === "Facility admin" ? "Manager" : role;
export const position = (staff) =>
  staff?.directoryScope && ownRole(staff) !== "Facility admin"
    ? ownRole(staff) + " and manager"
    : roleName(ownRole(staff));

// In Tests, a doctor who also runs the lab chooses which of their jobs to open.
const names = {
  "Lab operator": "laboratory",
  "Imaging operator": "imaging",
  "Result verifier": "results",
};
const key = base + "tests-desk";
export function chooseDesk(job) {
  try {
    sessionStorage.setItem(key, names[job] || "");
  } catch {}
}
// Which desk a request comes from. Only billing, pharmacy and tests need to say so.
export function deskFor(page, path) {
  if (!/^v2\/(operations|pharmacy)(\/|$)/.test(path)) return "";
  if (page === "/billing" || page === "/pharmacy") return page.slice(1);
  if (page !== "/diagnostics") return "";
  try {
    return sessionStorage.getItem(key) || "diagnostics";
  } catch {
    return "diagnostics";
  }
}
