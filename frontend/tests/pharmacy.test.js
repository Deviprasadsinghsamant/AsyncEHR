import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  allot,
  count,
  csv,
  expiring,
  findItems,
  lineAmounts,
  matches,
  OPEN,
  parseMedicines,
  parseScan,
  payable,
  quantity,
  toOrder,
  latestBatch,
} from "../src/pharmacy/bill.js";

const examples = JSON.parse(
  readFileSync(new URL("../../tests/pharmacy_bills.json", import.meta.url)),
);
const today = "2027-01-01";
const batch = (id, expiry, units, more) => ({
  id,
  lot: id,
  expiry,
  units,
  aside: 0,
  size: 10,
  mrp: 1000,
  ...more,
});
const item = (name, batches = [], more = {}) => ({
  id: name,
  name,
  maker: "Example Labs",
  ingredient: "",
  medicine: "",
  barcode: "",
  active: true,
  loose: true,
  size: 10,
  reorder: 20,
  target: 100,
  ordered: 0,
  batches: Object.fromEntries(batches.map((b) => [b.id, b])),
  ...more,
});

test("bill amounts match the server's worked examples", () => {
  for (const x of examples.lines) {
    const found = lineAmounts(
      x.mrp,
      x.size,
      x.units,
      x.percent,
      x.rate,
      x.registered,
    );
    for (const k of Object.keys(found)) assert.equal(found[k], x[k], k);
  }
  for (const x of examples.totals) assert.equal(payable(x.total), x.amount);
});

test("the earliest expiry is sold first and expired stock never is", () => {
  const x = item("A", [
    batch("late", "2028-01-31", 20),
    batch("gone", "2026-12-31", 50),
    batch("soon", "2027-02-28", 7),
  ]);
  const got = allot(x, 12, today);
  assert.deepEqual(
    got.lines.map((l) => [l.batch.id, l.units]),
    [
      ["soon", 7],
      ["late", 5],
    ],
  );
  assert.equal(got.short, 0);
  assert.equal(allot(x, 40, today).short, 13);
  assert.equal(allot(x, 12, today, "late").lines.length, 1);
  const whole = allot({ ...x, loose: false }, 10, today);
  assert.deepEqual(
    whole.lines.map((l) => [l.batch.id, l.units]),
    [["late", 10]],
  );
  assert.deepEqual(
    expiring([x], today).map((r) => [r.batch.id, r.expired]),
    [
      ["gone", true],
      ["soon", false],
    ],
  );
});

test("medicines are found by name, ingredient and barcode", () => {
  const items = [
    item("Zed Example", [], { ingredient: "Paracetamol" }),
    item("Example 500", [], { barcode: "8901234567890" }),
    item("Old Example", [], { active: false }),
  ];
  const names = (q) => findItems(items, q).map((x) => x.name);
  assert.deepEqual(names("example"), ["Example 500", "Zed Example"]);
  assert.deepEqual(names("paracet"), ["Zed Example"]);
  assert.deepEqual(names("8901234567890"), ["Example 500"]);
  assert.deepEqual(names("(01)08901234567890(17)280331(10)AB-1"), [
    "Example 500",
  ]);
  assert.deepEqual(names(" "), []);
});

test("square codes give the lot and expiry", () => {
  const full = { code: "08901234567890", lot: "AB-1", expiry: "2028-03" };
  assert.deepEqual(parseScan("(01)08901234567890(17)280300(10)AB-1"), full);
  assert.deepEqual(parseScan("]d2010890123456789010AB-1\x1d17280331"), full);
  assert.deepEqual(parseScan("8901234567890"), { code: "8901234567890" });
  for (const text of ["Example 500", "0189", "(99)123", ""])
    assert.deepEqual(parseScan(text), {});
});

test("stock is suggested for a prescribed medicine", () => {
  const medicine = { id: "m1", name: "Example 500", ingredient: "" };
  const linked = item("Brand one", [], { medicine: "m1" }),
    stocked = item("Brand two", [batch("b", "2028-01-31", 5)], {
      medicine: "m1",
    }),
    same = item("EXAMPLE-500", [batch("b", "2028-01-31", 5)]);
  assert.deepEqual(
    matches([same, linked, stocked, item("Other")], medicine, today).map(
      (x) => x.name,
    ),
    ["Brand two", "Brand one", "EXAMPLE-500"],
  );
  assert.equal(quantity("10 tablets"), 10);
  assert.equal(quantity("as needed"), "");
});

test("orders fill the shelf and count what is on the way", () => {
  const low = item("Low", [batch("b", "2028-01-31", 15)]);
  assert.deepEqual(
    toOrder([low], today).map((r) => r.packs),
    [9],
  );
  assert.equal(toOrder([{ ...low, ordered: 50 }], today).length, 0);
  const expired = item("Old", [batch("b", "2026-01-31", 90)]);
  assert.equal(toOrder([expired], today)[0].packs, 10);
});

test("units read naturally", () => {
  const found = [
    [1, "tablet"],
    [0, "tablet"],
    [2, "box"],
    [3, "delivery"],
    [4, "tray"],
  ].map((x) => count(...x));
  assert.deepEqual(found, [
    "1 tablet",
    "0 tablets",
    "2 boxes",
    "3 deliveries",
    "4 trays",
  ]);
});

test("pasted lists and exported rows are safe", () => {
  const [a, b, c] = parseMedicines(
    "Example 500\tExample Labs\tTablet\t10\tH1\t5%\t20\n\nBalm, Maker, tube, 1, no, 5, 2\nBad,Maker,tablet,10,X,five,1",
  );
  assert.deepEqual(
    [a.name, a.size, a.schedule, a.rate, a.reorder, a.target],
    ["Example 500", 10, "Schedule H1", 5, 20, 60],
  );
  assert.equal(b.schedule, OPEN);
  assert.deepEqual([c.schedule, c.rate], ["X", -1]);
  assert.notEqual(
    parseMedicines("Example,Labs,tablet,10,,5,1")[0].schedule,
    OPEN,
  );
  assert.equal(csv([['a "b"', "=1+1", -5]]), '"a ""b""","\'=1+1","-5"');
});

test("a new delivery starts from the newest batch's MRP, in any order", () => {
  const old = { id: "a", expiry: "2027-02-28", mrp: 2200 },
    fresh = { id: "b", expiry: "2028-02-29", mrp: 2400 };
  assert.equal(latestBatch({ batches: { a: old, b: fresh } }).mrp, 2400);
  assert.equal(latestBatch({ batches: { b: fresh, a: old } }).mrp, 2400);
  assert.equal(latestBatch({ batches: {} }), undefined);
});
