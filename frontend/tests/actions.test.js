import test from "node:test";
import assert from "node:assert/strict";
import {
  arrange,
  filterActions,
  patientActions,
  ownerActions,
  localDay,
} from "../src/actions/model.js";

test("shift filters separate ownership and escalation", () => {
  const rows = arrange(
    [
      { key: "a", kind: "case", unassigned: true, escalated: true },
      { key: "b", kind: "order", handover: true },
      { key: "c", kind: "delivery", escalated: true },
    ],
    Date.now(),
  );
  assert.equal(filterActions(rows, { status: "escalated" }).length, 2);
  assert.equal(
    filterActions(rows, { status: "handover" })[0].group,
    "Diagnostics",
  );
  assert.equal(
    filterActions(rows, { status: "unassigned" })[0].group,
    "Requests",
  );
});

test("clinical priority and local calendar deadlines", () => {
  const now = Date.parse("2026-12-22T19:00:00Z");
  assert.equal(localDay(now), "2026-12-23");
  const rows = arrange(
    [
      { key: "f", kind: "order", due: "2026-12-23" },
      { key: "p", kind: "account", due: "2026-12-22" },
      { key: "u", kind: "order", urgent: true, title: "Verify report" },
    ],
    now,
  );
  assert.deepEqual(
    rows.map((x) => x.key),
    ["u", "p", "f"],
  );
  assert.deepEqual(
    filterActions(rows, { status: "late" }).map((x) => x.key),
    ["p"],
  );
  assert.deepEqual(
    filterActions(rows, { status: "today" }).map((x) => x.key),
    ["f"],
  );
  assert.equal(
    filterActions(rows, { text: "REPORT", group: "Diagnostics" })[0].key,
    "u",
  );
});
test("only actionable shared steps within the current portal scope", () => {
  const step = {
    id: "1",
    kind: "Result",
    released: true,
    nextStep: "Call clinic",
  };
  const p = {
    timeline: [
      step,
      { ...step, id: "2", released: false },
      { ...step, id: "3", stepComplete: true },
      { ...step, id: "4", status: "Superseded" },
    ],
    reports: [{ status: "Requested", id: "5" }],
    progress: [{ id: "6", completed: 0, sessions: [{}] }],
  };
  assert.deepEqual(
    patientActions(p, ["My records"], "2026-12-23").map((x) => x.key),
    ["result-1"],
  );
  assert.deepEqual(
    patientActions(p, ["Reports", "Progress"], "2026-12-23").map((x) => x.key),
    ["report-5", "progress-6"],
  );
});
test("administrator sees subscription issues across sites and invitations in the selected clinic", () => {
  const data = {
    selected: "a",
    team: [{ enabled: true }, { id: "i", expires: 1800000000 }],
    clinics: [
      { id: "a", state: "active", through: "2027-01-31" },
      { id: "b", state: "restricted" },
      { id: "c", state: "closed", through: "2025-01-01" },
    ],
  };
  assert.deepEqual(
    ownerActions(data, "2026-12-23").map((x) => x.clinic),
    ["b", "a"],
  );
});
