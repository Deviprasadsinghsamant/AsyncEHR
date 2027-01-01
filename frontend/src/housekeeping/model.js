/** Small rules for the housekeeping screens, kept apart so they can be tested. */

export const colours = ["Yellow", "Red", "White", "Blue", "General"];

export const contents = {
  Yellow:
    "Body parts, soiled dressings, expired medicines, chemical and laboratory waste",
  Red: "Used plastics: tubing, IV sets, catheters, gloves, syringes without needles",
  White: "Needles, blades and other sharps, in a puncture-proof box",
  Blue: "Glass bottles, vials and metal implants",
  General: "Ordinary waste that touched no patient",
};

/** Kilograms as typed, to whole grams. */
export function grams(text) {
  if (!/^\d{1,4}(\.\d{1,3})?$/.test(text.trim()))
    throw Error("Enter the weight in kg, such as 1.25.");
  const [whole, part = ""] = text.trim().split(".");
  const found = Number(whole) * 1000 + Number(part.padEnd(3, "0"));
  if (!found) throw Error("Enter the weight in kg, such as 1.25.");
  return found;
}

export const kg = (n) =>
  (n / 1000).toLocaleString("en-IN", { maximumFractionDigits: 3 }) + " kg";

/** The numbers typed for each linen type, without the empty ones. */
export const pieces = (form, group, zero = false) =>
  Object.fromEntries(
    [...form.entries()]
      .filter(
        ([k, v]) =>
          k.startsWith(group + ":") && v !== "" && (zero || Number(v)),
      )
      .map(([k, v]) => [k.slice(group.length + 1), Number(v)]),
  );

const flat = (rows) =>
  rows.flatMap((area) =>
    area.slots.map((s) => ({ ...s, area, key: area.id + "|" + s.slot })),
  );
const inOrder = (a, b) => a.slot.localeCompare(b.slot);

/** Rounds that somebody should record now, earliest first. */
export const toRecord = (rows) =>
  flat(rows)
    .filter((s) => ["Due", "Overdue", "Missed"].includes(s.state))
    .sort(inOrder);

/** Finished rounds that this person may check. Nobody checks their own work. */
export const toCheck = (rows) =>
  flat(rows)
    .filter((s) => s.entry && !s.entry.check && !s.entry.mine)
    .sort(inOrder);

export const lines = (text) =>
  text
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);

export function minutes(n) {
  if (n < 1) return "under a minute";
  if (n < 60) return `${n} min`;
  const hours = Math.floor(n / 60);
  if (hours >= 48) return `${Math.floor(hours / 24)} days`;
  return `${hours} h${n % 60 ? ` ${n % 60} min` : ""}`;
}

export const percent = (part, whole) =>
  whole ? Math.round((100 * part) / whole) + "%" : "–";

/** Starting points from the Kayakalp guidelines. The clinic sets its own times. */
export const suggested = {
  High: ["07:00", "13:00", "19:00"],
  Moderate: ["07:30", "16:00"],
  Low: ["08:00"],
};
