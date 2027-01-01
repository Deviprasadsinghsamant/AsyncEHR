import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  diseasesFor,
  mentionedDiseases,
  parseCodes,
  searchDiagnoses,
} from "../src/clinical/diagnosis.js";

// The server test writes and reads the same examples, so both sides must agree.
const read = (name) =>
  JSON.parse(readFileSync(new URL("../../tests/" + name, import.meta.url)));
const { cases, notes, rules } = read("disease_rules.json");

test("the visit screen names the same diseases as the server", () => {
  for (const { expected, ...item } of cases)
    assert.deepEqual(diseasesFor(rules, item), expected, item.name);
});

test("notes that mention a listed disease prompt the doctor", () => {
  for (const { text, items, expected } of notes)
    assert.deepEqual(mentionedDiseases(rules, text, items), expected, text);
});

test("pasted code lists keep commas inside names", () => {
  assert.deepEqual(
    parseCodes(
      'E11.9, Type 2 diabetes mellitus, without complications\n\n"I10"\tEssential hypertension\r\n5A11;"Type 2, diabetes";http://id.who.int/icd/release/11/mms/1\nOnly text',
    ),
    [
      {
        code: "E11.9",
        name: "Type 2 diabetes mellitus, without complications",
      },
      { code: "I10", name: "Essential hypertension" },
      {
        code: "5A11",
        name: "Type 2, diabetes",
        link: "http://id.who.int/icd/release/11/mms/1",
      },
      { code: "Only text", name: "" },
    ],
  );
});

test("a code match comes before a name match", () => {
  const list = [
    { code: "I10", name: "Essential hypertension" },
    { code: "I15", name: "Secondary hypertension" },
    { code: "O13", name: "Gestational hypertension" },
  ];
  const found = (q) => searchDiagnoses(list, q).map((x) => x.code);
  assert.deepEqual(found("i1"), ["I10", "I15"]);
  assert.deepEqual(found("hypertension second"), ["I15"]);
  assert.deepEqual(found("  "), []);
});
