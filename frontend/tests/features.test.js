import test from "node:test";
import assert from "node:assert/strict";
import {
  reason,
  changes,
  editable,
  ist,
  instant,
} from "../src/admin/features/model.js";
const info = {
  plans: { "clinic@1": ["parent", "child"] },
  reasons: {},
  registry: [
    { key: "parent", title: "Orders", requires: [], roles: ["Doctor"] },
    {
      key: "child",
      title: "Imaging",
      requires: ["parent"],
      roles: ["Doctor", "Imaging operator"],
    },
  ],
  config: { plan: "clinic@1", limits: {}, overrides: {}, facilities: {} },
  sites: { branch: "North" },
};

test("clinic and branch rules combine independently of role checks", () => {
  const cfg = { ...info.config, facilities: { branch: ["parent"] } };
  assert.equal(
    reason(info, cfg, "child", "branch", "Imaging operator"),
    "Requires Orders",
  );
  assert.equal(reason(info, cfg, "child", "", "Imaging operator"), "");
  assert.equal(
    reason(info, cfg, "child", "", "Reception"),
    "Outside this role",
  );
  assert.deepEqual(
    changes(info, cfg).map((r) => r.name),
    ["North · Orders"],
  );
});
test("expired overrides revert to plan and dates use India time", () => {
  const until = instant("2027-06-01T00:00");
  assert.equal(until, "2027-05-31T18:30:00.000Z");
  assert.equal(ist(until), "2027-06-01T00:00");
  const cfg = {
    ...info.config,
    overrides: { parent: { mode: "deny", until } },
  };
  assert.equal(
    reason(info, editable(cfg, "2027-05-31T18:29:59Z"), "child"),
    "Requires Orders",
  );
  assert.equal(reason(info, editable(cfg, until), "child"), "");
});
test("a zero cap is distinct from unlimited and changes appear in preview", () => {
  const rows = changes(info, { ...info.config, limits: { doctors: 0 } });
  assert.equal(rows.length, 1);
  assert.equal(rows[0].after, 0);
});
