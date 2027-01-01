import assert from "node:assert/strict";
import { test } from "node:test";
import {
  grams,
  kg,
  lines,
  minutes,
  percent,
  pieces,
  toCheck,
  toRecord,
} from "../src/housekeeping/model.js";

test("weights are kept in whole grams", () => {
  assert.equal(grams("1.25"), 1250);
  assert.equal(grams(" 0.005 "), 5);
  assert.equal(grams("12"), 12000);
  for (const bad of ["", "0", "0.000", "-1", "1.2345", "1,5", "abc", "1e3"])
    assert.throws(() => grams(bad), /Enter the weight/, bad);
  assert.equal(kg(1250), "1.25 kg");
});

test("only the linen types that were filled in are sent", () => {
  const form = new FormData();
  for (const [k, v] of [
    ["used:a", "3"],
    ["used:b", ""],
    ["used:c", "0"],
    ["clean:a", "2"],
    ["note", "4"],
  ])
    form.append(k, v);
  assert.deepEqual(pieces(form, "used"), { a: 3 });
  // At a count, zero means that none were found.
  assert.deepEqual(pieces(form, "used", true), { a: 3, c: 0 });
});

test("rounds are listed by time, and nobody checks their own", () => {
  const entry = (mine, check) => ({ mine, check });
  const rows = [
    {
      id: "a",
      slots: [
        { slot: "15:00", state: "Due" },
        { slot: "09:00", state: "Done", entry: entry(false) },
        { slot: "19:00", state: "Later" },
      ],
    },
    {
      id: "b",
      slots: [
        { slot: "08:00", state: "Overdue" },
        { slot: "07:00", state: "Done", entry: entry(true) },
        { slot: "06:00", state: "Done", entry: entry(false, { ok: true }) },
      ],
    },
  ];
  assert.deepEqual(
    toRecord(rows).map((s) => s.key),
    ["b|08:00", "a|15:00"],
  );
  assert.deepEqual(
    toCheck(rows).map((s) => s.key),
    ["a|09:00"],
  );
});

test("plain words for times, shares and lists", () => {
  assert.deepEqual([0, 14, 60, 134, 3000].map(minutes), [
    "under a minute",
    "14 min",
    "1 h",
    "2 h 14 min",
    "2 days",
  ]);
  assert.equal(percent(1, 3), "33%");
  assert.equal(percent(0, 0), "–");
  assert.deepEqual(lines(" One \n\n Two"), ["One", "Two"]);
});
