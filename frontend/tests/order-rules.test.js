import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { orderAlerts, unanswered } from "../src/operations/order-rules.js";

// The server tests read the same file, so the screen and the server cannot drift apart.
const shared = JSON.parse(
  readFileSync(new URL("../../tests/order_rules.json", import.meta.url)),
);
const context = { ...shared, risks: {}, recent: [], reasons: [] };

test("the screen warns about the same scans as the server", () => {
  for (const { name, category, draft, expected } of shared.cases)
    assert.deepEqual(
      orderAlerts(context, name, category, draft).risks.map(([label]) => label),
      expected.map((k) => shared.labels[k]),
      name,
    );
});

test("a repeat or unsafe test needs an answer", () => {
  const seen = { ...context, recent: [{ name: "Chest X-ray" }] };
  const item = { name: "chest x-ray ", category: "Imaging" };
  assert.ok(unanswered(seen, item, {}));
  assert.ok(!unanswered(seen, { ...item, repeat: "Condition changed" }, {}));
  const scan = { name: "MRI brain", category: "Imaging" };
  const draft = { history: "Pacemaker" };
  assert.ok(unanswered(context, { ...scan, precaution: " " }, draft));
  assert.ok(!unanswered(context, { ...scan, precaution: "Checked" }, draft));
  assert.ok(!unanswered(undefined, scan, draft));
});
