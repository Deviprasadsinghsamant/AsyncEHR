import assert from "node:assert/strict";
import { test } from "node:test";
import {
  addDays,
  calendar,
  decimal,
  hours,
  mondayOf,
  OFF,
  staffed,
  takeable,
  tap,
  toMinutes,
  words,
} from "../src/roster/model.js";

const shifts = [
  { id: "s1", name: "Morning", starts: "07:00", ends: "15:00" },
  { id: "s3", name: "Night", starts: "23:00", ends: "07:00" },
];

test("a week starts on Monday, also across a year", () => {
  assert.equal(mondayOf("2027-01-02"), "2026-12-28");
  assert.equal(mondayOf("2027-01-04"), "2027-01-04");
  assert.equal(mondayOf("2027-01-10"), "2027-01-04");
  assert.equal(addDays("2026-12-28", 7), "2027-01-04");
  assert.equal(addDays("2028-03-01", -1), "2028-02-29");
});

test("one tap sets a day, and the same tap clears it", () => {
  assert.equal(tap("", "s1"), "s1");
  assert.equal(tap("s1", "s1"), "");
  assert.equal(tap("s1", "s3"), "s3");
  assert.equal(tap("s1", "s3", true), "s1+s3");
  assert.equal(tap("s1+s3", "s1", true), "s3");
  assert.equal(tap("s1+s3", OFF), OFF);
  assert.equal(tap(OFF, OFF), "");
  assert.equal(tap(OFF, "s1", true), "s1");
});

test("someone on leave does not count as staff, half a day does", () => {
  const person = (cell, leave = "") => ({ cells: [cell], leave: [leave] });
  const rows = [
    person("s1"),
    person("s1+s3"),
    person("s1", "Casual leave"),
    person("s1", "Casual leave (first half)"),
    person(OFF),
    person("s3~1"),
  ];
  assert.equal(staffed(rows, 0, "s1"), 3);
  assert.equal(staffed(rows, 0, "s3"), 2);
});

test("hours are shown in words and sent as minutes", () => {
  assert.equal(hours(450), "7 h 30 min");
  assert.equal(hours(480), "8 h");
  assert.equal(decimal(450), 7.5);
  assert.equal(toMinutes("7.5"), 450);
  assert.throws(() => toMinutes("eight"), /Enter hours/);
  assert.throws(() => toMinutes("-1"), /Enter hours/);
  assert.equal(words("s1+s3", shifts), "Morning and Night");
  assert.equal(words("", shifts), "nothing planned");
});

test("the calendar file ends a night shift on the next day", () => {
  const day = (date, list, whole = false) => ({ date, shifts: list, whole });
  const file = calendar(
    [
      day("2026-12-31", [shifts[1]]),
      day("2027-01-01", [shifts[0]], true),
      day("2027-01-02", []),
    ],
    "Clinic; East, Floor 1",
    new Date("2026-12-28T04:00:00.000Z"),
  );
  assert.equal(file.match(/BEGIN:VEVENT/g).length, 1);
  assert.match(file, /DTSTART;TZID=Asia\/Kolkata:20261231T230000\r\n/);
  assert.match(file, /DTEND;TZID=Asia\/Kolkata:20270101T070000\r\n/);
  assert.match(file, /DTSTAMP:20261228T040000Z/);
  assert.ok(file.includes("LOCATION:Clinic\\; East\\, Floor 1"));
  // Two shifts on one day stay two entries after the file is opened again.
  const two = calendar([day("2027-01-04", shifts)], "Clinic");
  assert.equal(new Set(two.match(/UID:.*/g)).size, 2);
});

test("only shifts that are still to come can be taken in exchange", () => {
  const person = {
    days: { "2027-01-05": [shifts[0]], "2027-01-01": [shifts[1]] },
  };
  assert.deepEqual(
    takeable(person, "2027-01-02").map((x) => x.value),
    ["2027-01-05|s1"],
  );
  assert.deepEqual(takeable(undefined, "2027-01-02"), []);
});
