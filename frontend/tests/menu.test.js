import assert from "node:assert/strict";
import test from "node:test";
import { deskFor, ownRole, position, treats } from "../src/shared/jobs.js";
import { places, staffMenu } from "../src/shared/navigation.js";

const clinic = { multi: true, wards: false, capabilities: {} };
const flat = (m) => [...m.work, ...m.care, ...m.front, ...m.more, ...m.manage];
const menu = (role, scope, more, jobs) =>
  staffMenu({ role, directoryScope: scope, jobs }, { ...clinic, ...more });
const roles = [
  "Dentist",
  "Doctor",
  "Reception",
  "Nurse",
  "Lab operator",
  "Imaging operator",
  "Result verifier",
  "Cashier",
  "Finance supervisor",
  "Pharmacist",
  "Housekeeping",
  "Facility admin",
];

test("a doctor sees care, and no cleaning, pharmacy or money", () => {
  const m = menu("Doctor");
  assert.deepEqual(m.work, ["Overview", "Queue", "Appointments", "History"]);
  assert.deepEqual(m.care, [
    "Orders & results",
    "Referrals",
    "Referrals & transfers",
  ]);
  assert.deepEqual(m.manage, []);
  assert.ok(m.more.includes("Roster & leave"));
  for (const name of ["Housekeeping", "Pharmacy", "Registration", "Ledger"])
    assert.ok(!flat(m).includes(name), name);
});

test("running the clinic stays apart from a doctor's own work", () => {
  const m = menu("Dentist", "*");
  assert.ok(m.work.length + m.care.length <= 8);
  for (const name of [
    "Housekeeping",
    "Pharmacy",
    "KPIs",
    "Team & services",
    "Roster & leave",
  ]) {
    assert.ok(m.manage.includes(name), name);
    assert.ok(![...m.work, ...m.care, ...m.more].includes(name), name);
  }
});

test("a doctor who runs a small clinic finds every job in one menu", () => {
  const m = menu("Doctor", "*");
  assert.ok(m.work.includes("Patients"));
  assert.ok(m.search);
  for (const name of ["Registration", "Billing & accounts", "Ledger"])
    assert.ok(m.front.includes(name), name);
  for (const name of ["KPIs", "Pharmacy", "Housekeeping", "Team & services"])
    assert.ok(m.manage.includes(name), name);
  for (const name of ["Team & services", "Safety & feedback"])
    assert.ok(!m.more.includes(name), name);
  // Selling medicines every day puts the pharmacy in the daily list.
  const sells = menu("Doctor", "*", {}, { Pharmacist: { s: "2030-01-01" } });
  assert.ok(sells.work.includes("Pharmacy"));
  assert.ok(!sells.manage.includes("Pharmacy"));
});

test("a manager has every option except a doctor's own work", () => {
  const m = menu("Facility admin", "*");
  assert.deepEqual(m.work, [
    "Overview",
    "Queue",
    "Appointments",
    "Patients",
    "Registration",
    "Billing & accounts",
  ]);
  const all = flat(m);
  for (const name of ["Tests & scans", "Pharmacy", "Housekeeping", "KPIs"])
    assert.ok(all.includes(name), name);
  for (const name of ["Orders & results", "Nursing intake", "Inbox"])
    assert.ok(!all.includes(name), name);
  // One facility only: the patient list and the ledger cover the whole clinic.
  const one = flat(menu("Facility admin", "site"));
  for (const name of ["Patients", "Ledger", "KPIs", "Availability"])
    assert.ok(!one.includes(name), name);
  assert.ok(one.includes("Queue") && one.includes("Billing & accounts"));
  assert.deepEqual(flat(menu("Facility admin")), [
    "Team & services",
    "Codes & order sets",
  ]);
});

test("an extra job adds its pages to the daily list", () => {
  const until = { s: "2030-01-01" };
  const clerk = menu("Reception", "", {}, { Cashier: until });
  assert.ok(clerk.work.includes("Billing & accounts"));
  assert.ok(!flat(menu("Reception")).includes("Billing & accounts"));
  const nurse = menu("Nurse", "", {}, { Reception: until });
  assert.deepEqual(nurse.work.slice(0, 3), [
    "Nursing intake",
    "Overview",
    "Queue",
  ]);
  assert.ok(nurse.search && !menu("Nurse").search);
});

test("the menu follows the account, not the desk it is at", () => {
  const me = { role: "Doctor", directoryScope: "*" };
  const atDesk = { ...me, role: "Reception", post: "Doctor" };
  assert.deepEqual(staffMenu(atDesk, clinic), staffMenu(me, clinic));
  assert.equal(ownRole(atDesk), "Doctor");
  assert.ok(treats(atDesk) && !treats({ role: "Reception" }));
  assert.equal(position(atDesk), "Doctor and manager");
  assert.equal(
    position({ role: "Facility admin", directoryScope: "*" }),
    "Manager",
  );
  assert.equal(deskFor("/billing", "v2/operations/read"), "billing");
  assert.equal(deskFor("/diagnostics", "v2/operations"), "diagnostics");
  for (const [page, path] of [
    ["/billing", "v2/actions"],
    ["/billing", "logout"],
    ["/desk/settings", "v2/operations"],
  ])
    assert.equal(deskFor(page, path), "", page + path);
});

test("single-task roles open on their own work only", () => {
  const only = {
    Nurse: ["Nursing intake"],
    Cashier: ["Billing & accounts"],
    Pharmacist: ["Pharmacy"],
    Housekeeping: ["Housekeeping"],
    "Result verifier": ["Orders & results"],
    "Imaging operator": ["Orders & results", "Tests & scans"],
    "Lab operator": ["Orders & results", "Tests & scans"],
    "Finance supervisor": ["Billing & accounts", "Pharmacy"],
  };
  // Everyone finds their own duties last in the same list.
  for (const [role, names] of Object.entries(only))
    assert.deepEqual(flat(menu(role)), [...names, "Roster & leave"], role);
});

test("a dentist working alone keeps every tool of a small clinic", () => {
  const m = menu("Dentist", "", { multi: false });
  assert.deepEqual(flat(m).toSorted(), [
    "Appointments",
    "Availability",
    "Catalogue",
    "History",
    "Inbox",
    "KPIs",
    "Ledger",
    "Overview",
    "Patients",
    "Queue",
    "Registration",
    "Team & services",
  ]);
  assert.equal(m.report, false);
  assert.deepEqual(flat(menu("Doctor", "", { multi: false })), [
    "Team & services",
  ]);
});

test("every role has somewhere to go, once, and wards follow the clinic", () => {
  for (const role of roles)
    for (const scope of ["", "*"])
      for (const wards of [true, false]) {
        const names = flat(menu(role, scope, { wards }));
        assert.ok(names.length, role);
        assert.equal(new Set(names).size, names.length, role);
        if (!wards) assert.ok(!names.includes("Ward census"), role);
      }
  assert.ok(menu("Nurse", "", { wards: true }).work.includes("Ward census"));
  const all = new Set(
    roles.flatMap((r) => flat(menu(r, "*", { wards: true }))),
  );
  for (const name of Object.keys(places)) assert.ok(all.has(name), name);
});

test("switched-off features leave the menu", () => {
  const off = {
    "facility.housekeeping": false,
    "facility.roster": false,
    "analytics.kpi": false,
    "patient.booking": false,
  };
  const names = flat(menu("Dentist", "*", { capabilities: off }));
  for (const name of ["Housekeeping", "KPIs", "Availability", "Roster & leave"])
    assert.ok(!names.includes(name), name);
  // Cleaning staff can still finish work that has started.
  assert.deepEqual(flat(menu("Housekeeping", "", { capabilities: off })), [
    "Housekeeping",
  ]);
  assert.deepEqual(flat(staffMenu(undefined)), []);
  assert.deepEqual(flat(menu("Owner")), []);
});
